# Catálogo de coches YAMOVIL · Feeds para Meta Ads, TikTok Ads y WhatsApp

Cada 4 horas GitHub descarga los feeds de la agencia (580 y 582), los limpia y publica tres feeds propios en la rama `feeds`.

| Feed | Dónde se usa | URL |
|---|---|---|
| Meta Automotive (Vehículos) | Meta Ads · anuncios dinámicos de coches | https://raw.githubusercontent.com/YAMOVIL/CATALOGO-FEEDS/feeds/meta_automotive_yamovil.xml |
| TikTok Automotive (Auto - Inventory) | TikTok Ads | https://raw.githubusercontent.com/YAMOVIL/CATALOGO-FEEDS/feeds/tiktok_automotive_yamovil.csv |
| E-commerce | Meta Collection / Advantage+ catálogo y WhatsApp Business / API | https://raw.githubusercontent.com/YAMOVIL/CATALOGO-FEEDS/feeds/ecommerce_whatsapp_yamovil.xml |

Resumen de cada actualización: https://raw.githubusercontent.com/YAMOVIL/CATALOGO-FEEDS/feeds/informe_calidad.json

## Qué corrige
- Bloque de precios repetido en la descripción → aparece una sola vez.
- Títulos repetidos entre coches distintos → título único: modelo · año · km.
- Descripciones de más de 5.000 caracteres (límite Meta Automotive y TikTok) → recortadas.
- `&quot;` en el texto, teléfono sin +34, mismo dealer_id para las 3 sedes, trim de más de 50 caracteres.
- Hasta 20 fotos por coche en automoción y 10 en WhatsApp.
- Si la agencia manda un feed vacío o roto (menos de 50 coches), no se publica y se mantiene el anterior.

## Lanzarlo a mano
Pestaña **Actions** → **Feeds catalogo YAMOVIL** → **Run workflow**.
