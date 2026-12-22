# Imágenes de `static/img/`

## Logo de J.E.J. Ingeniería

| Archivo | Uso | Origen |
|---|---|---|
| `jej-logo-blue.webp` | Sobre fondos claros (tema claro): cabecera de «Cómo funciona» | Logo propio de J.E.J. Ingeniería S.A., entregado por la empresa (fondo transparente, 2000×1280) |
| `jej-logo-white.webp` | Sobre fondos oscuros (tema oscuro de «Cómo funciona») | Ídem, versión blanca |
| `jej-logo-blue.png` | Membrete de los informes PDF (`apps/core/branding.py`, `LV-144`) | Ídem; no se toca desde la pantalla |

- Es la marca de la empresa, no material de terceros: no lleva licencia libre y no se reutiliza fuera de AeroControl.
- `LV-398`: los dos `.webp` salen de los originales recortando el margen transparente (por el canal alfa) y
  reduciendo a 640×276, que alcanza para dibujarlos nítidos a 2x hasta 320 px de ancho; WebP calidad 90. Pesan
  menos de 40 KB cada uno (lo vigila `apps/core/test_lv398_start_page.py`).
- En pantalla van en par, uno por tema, con las clases `brand-logo--on-light` / `brand-logo--on-dark`
  (`static/css/imagery.css`), que siguen el `data-theme` de `theme-init.js`. Los dos llevan el mismo `alt`.
- Los logos de los informes HTML/PDF de `reporting/` son otros archivos y no dependen de estos.

## Firma de Levantamiento Digital (`brand-ld/`, `LV-502`)

- `LD_movil_claro.svg` y `LD_movil_oscuro.svg`: pie de la tarjeta de acceso, una por tema. Copias de la identidad v2
  del área (material propio, no se reutiliza fuera de AeroControl) a las que sólo se quitó el rectángulo de fondo.
- El texto usa Segoe UI con Arial de respaldo (no viaja fuente). Vigila `apps/core/test_lv502_ld_brand.py`.

## Fotos generadas con IA (`LV-495`)

Las fotos de `photos/` son de dos clases: libres (CC0 / dominio público, con enlace de origen) y generadas con IA.
Las segundas siguen este flujo, que vigila `apps/core/test_ai_imagery.py`:

1. **Originales fuera del repo.** El archivo generado se guarda en una carpeta local; su ruta no se versiona.
2. **Receta.** Se agrega a `tools/imagery/recipes.json` (`id`, `source`, `sha256` del original, `crop` en píxeles del
   original, `width`, `quality`, `output`).
3. **Script.** `uv run python tools/imagery/derive_photos.py --source-dir <carpeta> [--only <id>]` verifica el SHA-256,
   recorta, reduce con LANCZOS (nunca amplía), guarda WebP sin metadatos EXIF/XMP e imprime el peso en KB y la
   luminancia del percentil 99,5 del recorte.
4. **Tabla.** Fila en «Imágenes generadas con IA» de `photos/LICENSES.md`, con las nueve celdas llenas.
5. **Aprobación.** La aprobada la registra el usuario (fecha en la tabla); sin banderas, patentes ni lugares
   reconocibles, y sin personas salvo de espaldas o a menos de ~10 % de la altura.

Reglas de uso: toda `<img>` de una foto declara `alt`, `width`, `height` y `loading` (o `fetchpriority`); las fotos no van en
informes, correos, mapas ni evidencia.

Las ilustraciones (`illustrations/`) y las fotos (`photos/`) tienen su propio registro de origen y licencia.
