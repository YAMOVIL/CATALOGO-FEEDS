#!/usr/bin/env python3
"""
YAMOVIL · Generador de feeds de catálogo para Meta Ads, TikTok Ads y WhatsApp.

Fuentes (las que genera la agencia):
  - 580 (Facebook Automotive)          -> base para Meta Automotive Inventory Ads y TikTok Automotive Ads
  - 582 (Facebook Collection Vehicle)  -> base para el catálogo e-commerce (Meta Collection / Advantage+ catálogo y WhatsApp)

Salidas (carpeta ./output):
  - meta_automotive_yamovil.xml   Catálogo "Vehículos" de Meta (Automotive Inventory Ads)
  - tiktok_automotive_yamovil.csv Catálogo "Auto - Inventory" de TikTok
  - ecommerce_whatsapp_yamovil.xml Catálogo "E-commerce" de Meta, el único tipo que se puede conectar a WhatsApp Business / API
  - informe_calidad.json          Resumen de lo corregido

Uso:  python3 build_feeds.py            (descarga los feeds de la agencia)
      python3 build_feeds.py 580.xml 582.xml   (usa ficheros locales)
"""
import csv, html, json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

URL_580 = "https://d3i0icivnjz6vt.cloudfront.net/exports/facebook-automotive/feed_580.xml"
URL_582 = "https://d3i0icivnjz6vt.cloudfront.net/exports/facebook-collection-vehicle/feed_582.xml"
G = "{http://base.google.com/ns/1.0}"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")

MAX_DESC_AUTO = 5000      # Meta Automotive y TikTok Automotive
MAX_DESC_ECOM = 9999      # Meta e-commerce
MAX_IMG_AUTO = 20         # Meta Automotive (TikTok: image_link + adicionales)
MAX_IMG_WA = 10           # WhatsApp muestra hasta 10 imágenes por artículo
MAX_TRIM = 50

SEDES = {  # dealer_id único por concesionario (Meta/TikTok lo usan para la ubicación)
    "Yamovil Embajadores 139": "yamovil-embajadores",
    "Yamovil Alcalá de Henares": "yamovil-alcala",
    "Yamovil Pinto": "yamovil-pinto",
}

report = {"avisos": []}


def load(src):
    if src.startswith("http"):
        with urllib.request.urlopen(src, timeout=120) as r:
            return ET.fromstring(r.read())
    return ET.parse(src).getroot()


def txt(el, tag):
    return (el.findtext(tag) or "").strip()


def fmt_km(n):
    return f"{int(n):,}".replace(",", ".")


def phone_e164(p):
    d = re.sub(r"\D", "", p)
    if d.startswith("34") and len(d) == 11:
        d = d[2:]
    return f"+34 {d[0:3]} {d[3:5]} {d[5:7]} {d[7:9]}" if len(d) == 9 else p


# Bloque de precios: 1-4 líneas seguidas tipo "Precio financiado/Plan Renove/contado: 12345 EUR"
PRICE_PAIR = re.compile(r"(?:Precio [^:\n]{1,30}:\s*\d+\s*EUR[ \t]*\n?)+")


def clean_description(d, maxlen):
    d = html.unescape(html.unescape(d))           # 580 trae &quot; escapado dentro de CDATA
    d = d.replace("\r", "")
    # Duplicado: el bloque de precios aparece dos veces en muchas fichas -> se deja uno
    pairs = PRICE_PAIR.findall(d)
    if len(pairs) > 1:
        first = PRICE_PAIR.search(d)
        head, tail = d[:first.end()], d[first.end():]
        tail = PRICE_PAIR.sub("", tail)
        d = head + tail
        report["desc_precio_duplicado"] = report.get("desc_precio_duplicado", 0) + 1
    d = re.sub(r"[ \t]+\n", "\n", d)
    d = re.sub(r"\n{3,}", "\n\n", d)
    d = re.sub(r"[ \t]{2,}", " ", d).strip()
    if len(d) > maxlen:
        cut = d[: maxlen - 1]
        # cortar en el último separador razonable
        pos = max(cut.rfind(". "), cut.rfind("\n"), cut.rfind(", "))
        d = (cut[:pos + 1] if pos > maxlen * 0.8 else cut).rstrip() + "…"
        report["desc_recortadas_%d" % maxlen] = report.get("desc_recortadas_%d" % maxlen, 0) + 1
    return d


def unique_title(base, year, km):
    return f"{base} · {year} · {fmt_km(km)} km"


# ---------------------------------------------------------------- 580 -> modelo común
def parse_580(root):
    cars = []
    for l in root.iter("listing"):
        addr = {c.get("name"): (c.text or "").strip() for c in l.find("address")}
        imgs = []
        for im in l.findall("image"):
            u = txt(im, "url")
            if u and u not in imgs:
                imgs.append(u)
        dealer = txt(l, "dealer_name")
        cars.append({
            "vehicle_id": txt(l, "vehicle_id"),
            "plate": txt(l, "vehicle_registration_plate"),
            "title_base": txt(l, "title"),
            "description": txt(l, "description"),
            "url": txt(l, "url"),
            "make": txt(l, "make"), "model": txt(l, "model"), "year": txt(l, "year"),
            "km": txt(l.find("mileage"), "value"), "km_unit": txt(l.find("mileage"), "unit") or "KM",
            "vin": txt(l, "vin"), "body_style": txt(l, "body_style").upper(),
            "fuel_type": txt(l, "fuel_type").upper(), "transmission": txt(l, "transmission"),
            "price": txt(l, "price"), "sale_price": txt(l, "sale_price"),
            "exterior_color": txt(l, "exterior_color"), "state": txt(l, "state_of_vehicle") or "Used",
            "vehicle_type": txt(l, "vehicle_type") or "car_truck", "trim": txt(l, "trim"),
            "date_first_on_lot": txt(l, "date_first_on_lot"),
            "addr1": addr.get("addr1", ""), "city": addr.get("city", ""), "region": addr.get("region", ""),
            "country": addr.get("country", ""), "postal_code": addr.get("postal_code", ""),
            "lat": txt(l, "latitude"), "lon": txt(l, "longitude"),
            "dealer_name": dealer, "dealer_id": SEDES.get(dealer, re.sub(r"\W+", "-", dealer.lower())),
            "dealer_phone": phone_e164(txt(l, "dealer_phone")),
            "images": imgs,
        })
    return cars


def dedupe(cars, key):
    seen, out = set(), []
    for c in cars:
        k = c[key]
        if k in seen:
            report["eliminados_por_" + key] = report.get("eliminados_por_" + key, 0) + 1
            continue
        seen.add(k)
        out.append(c)
    return out


# ---------------------------------------------------------------- Meta Automotive XML
def build_meta_auto(cars, path):
    w = ['<?xml version="1.0" encoding="UTF-8"?>', "<listings>",
         "  <title>YAMOVIL - Meta Automotive Inventory</title>",
         '  <link rel="self" href="https://www.yamovil.es/coches-segunda-mano"/>']
    for c in cars:
        e = lambda t, v: f"    <{t}>{escape(str(v))}</{t}>" if str(v) != "" else None
        lines = [
            e("vehicle_id", c["vehicle_id"]), e("vehicle_registration_plate", c["plate"]),
            e("stock_number", c["plate"]),
            e("title", c["title"]),
            f"    <description><![CDATA[{c['desc_auto'].replace(']]>', ']] >')}]]></description>",
            e("url", c["url"]), e("make", c["make"]), e("model", c["model"]), e("year", c["year"]),
            f"    <mileage><value>{c['km']}</value><unit>{c['km_unit']}</unit></mileage>",
        ]
        for im in c["images"][:MAX_IMG_AUTO]:
            lines.append(f"    <image><url>{escape(im)}</url></image>")
        lines += [
            e("vin", c["vin"]), e("body_style", c["body_style"]), e("fuel_type", c["fuel_type"]),
            e("transmission", c["transmission"]), e("price", c["price"]),
            e("sale_price", c["sale_price"]) if c["sale_price"] != c["price"] else None,
            e("exterior_color", c["exterior_color"]), e("state_of_vehicle", c["state"]),
            e("vehicle_type", c["vehicle_type"]), e("trim", c["trim"][:MAX_TRIM]),
            e("date_first_on_lot", c["date_first_on_lot"]), e("availability", "available"),
            "    <address format=\"simple\">",
            f'      <component name="addr1">{escape(c["addr1"])}</component>',
            f'      <component name="city">{escape(c["city"])}</component>',
            f'      <component name="region">{escape(c["region"])}</component>',
            f'      <component name="country">{escape(c["country"])}</component>',
            f'      <component name="postal_code">{escape(c["postal_code"])}</component>',
            "    </address>",
            e("latitude", c["lat"]), e("longitude", c["lon"]),
            e("dealer_id", c["dealer_id"]), e("dealer_name", c["dealer_name"]),
            e("dealer_phone", c["dealer_phone"]),
            e("custom_label_0", c["dealer_name"]),          # sede -> conjuntos de productos por concesionario
            e("custom_label_1", c["price_band"]),           # tramo de precio
            e("custom_label_2", c["km_band"]),              # tramo de km
        ]
        w.append("  <listing>")
        w += [x for x in lines if x]
        w.append("  </listing>")
    w.append("</listings>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(w) + "\n")


# ---------------------------------------------------------------- TikTok Automotive CSV
TT_COLS = ["vehicle_id", "title", "description", "url", "make", "model", "year",
           "mileage.value", "mileage.unit", "image_link", "additional_image_link",
           "transmission", "body_style", "vin", "price", "sale_price", "exterior_color",
           "state_of_vehicle", "fuel_type", "availability", "vehicle_type", "trim",
           "date_first_on_lot", "address.addr1", "address.city", "address.region",
           "address.country", "address.postal_code", "latitude", "longitude",
           "dealer_id", "dealer_name", "dealer_phone", "stock_number"]


def build_tiktok(cars, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=TT_COLS, quoting=csv.QUOTE_ALL)
        wr.writeheader()
        for c in cars:
            wr.writerow({
                "vehicle_id": c["vehicle_id"], "title": c["title"], "description": c["desc_auto"],
                "url": c["url"], "make": c["make"], "model": c["model"], "year": c["year"],
                "mileage.value": c["km"], "mileage.unit": c["km_unit"],
                "image_link": c["images"][0] if c["images"] else "",
                "additional_image_link": ",".join(c["images"][1:MAX_IMG_AUTO]),
                "transmission": c["transmission"], "body_style": c["body_style"], "vin": c["vin"],
                "price": c["price"], "sale_price": c["sale_price"] if c["sale_price"] != c["price"] else "",
                "exterior_color": c["exterior_color"], "state_of_vehicle": c["state"],
                "fuel_type": c["fuel_type"], "availability": "available",
                "vehicle_type": c["vehicle_type"], "trim": c["trim"][:MAX_TRIM],
                "date_first_on_lot": c["date_first_on_lot"],
                "address.addr1": c["addr1"], "address.city": c["city"], "address.region": c["region"],
                "address.country": c["country"], "address.postal_code": c["postal_code"],
                "latitude": c["lat"], "longitude": c["lon"],
                "dealer_id": c["dealer_id"], "dealer_name": c["dealer_name"],
                "dealer_phone": c["dealer_phone"], "stock_number": c["plate"],
            })


# ---------------------------------------------------------------- E-commerce (582) para Meta + WhatsApp
def build_ecommerce(root582, by_plate, path):
    ET.register_namespace("g", G[1:-1])
    channel = root582.find("channel")
    seen = set()
    for it in list(channel.findall("item")):
        gid = txt(it, G + "id")
        if gid in seen:
            channel.remove(it)
            report["eliminados_582_por_id"] = report.get("eliminados_582_por_id", 0) + 1
            continue
        seen.add(gid)
        c = by_plate.get(gid)
        if c is None:   # vendido / no está en el 580 -> fuera, evita anunciar coches que ya no existen
            channel.remove(it)
            report["eliminados_582_sin_stock_en_580"] = report.get("eliminados_582_sin_stock_en_580", 0) + 1
            continue
        it.find(G + "title").text = c["title"]
        d = it.find(G + "description")
        d.text = clean_description(d.text or "", MAX_DESC_ECOM)
        add = it.find(G + "additional_image_link")
        main = txt(it, G + "image_link")
        if add is not None:
            urls = []
            for u in (add.text or "").split(","):
                u = u.strip()
                if u and u != main and u not in urls:
                    urls.append(u)
            add.text = ",".join(urls[:MAX_IMG_WA - 1])
    ET.ElementTree(root582).write(path, encoding="utf-8", xml_declaration=True)
    return len(channel.findall("item"))


def band(v, cuts, unit):
    for lo, hi in zip(cuts[:-1], cuts[1:]):
        if lo <= v < hi:
            return f"{fmt_km(lo)}-{fmt_km(hi)} {unit}" if hi < 10**9 else f"+{fmt_km(lo)} {unit}"
    return ""


def main():
    src580 = sys.argv[1] if len(sys.argv) > 1 else URL_580
    src582 = sys.argv[2] if len(sys.argv) > 2 else URL_582
    os.makedirs(OUT, exist_ok=True)
    cars = parse_580(load(src580))
    report["coches_580"] = len(cars)
    if len(cars) < 50:   # seguridad: si la agencia manda un feed vacío o roto, no se publica nada y se mantiene el anterior
        sys.exit(f"ERROR: el feed 580 solo trae {len(cars)} coches; no se actualiza")
    for k in ("vehicle_id", "vin", "plate", "url"):
        cars = dedupe(cars, k)
    titles = {}
    for c in cars:
        c["title"] = unique_title(c["title_base"], c["year"], c["km"])
        titles.setdefault(c["title"], 0)
        titles[c["title"]] += 1
        c["desc_auto"] = clean_description(c["description"], MAX_DESC_AUTO)
        p = int(c["sale_price"].split()[0]) if c["sale_price"] else int(c["price"].split()[0])
        c["price_band"] = band(p, [0, 10000, 15000, 20000, 25000, 30000, 10**9], "EUR")
        c["km_band"] = band(int(c["km"]), [0, 25000, 50000, 75000, 100000, 10**9], "km")
        if len(c["images"]) < 2:
            report["avisos"].append(f"{c['plate']}: menos de 2 imágenes")
    report["titulos_aun_repetidos"] = sum(v - 1 for v in titles.values() if v > 1)
    report["coches_finales_auto"] = len(cars)

    build_meta_auto(cars, os.path.join(OUT, "meta_automotive_yamovil.xml"))
    build_tiktok(cars, os.path.join(OUT, "tiktok_automotive_yamovil.csv"))
    n = build_ecommerce(load(src582), {c["plate"]: c for c in cars},
                        os.path.join(OUT, "ecommerce_whatsapp_yamovil.xml"))
    report["coches_finales_ecommerce"] = n
    with open(os.path.join(OUT, "informe_calidad.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
