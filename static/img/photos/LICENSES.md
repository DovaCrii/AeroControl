# Fotos: origen y licencia

Fotos de internet con **licencia libre clara** (dominio público o CC0), aprobadas por el usuario el 2026-11-03
(`LV-397`). Se sirven desde la propia aplicación: el CSP no admite imágenes de otro dominio, y así tampoco se filtra la
IP de cada persona a terceros ni se depende de salida a internet en la intranet.

**Reglas**
- Toda imagen de esta carpeta tiene su fila aquí y pesa como máximo 150 KB (lo vigila
  `apps/core/test_lv397_aviation_imagery.py`).
- Sin marcas visibles, sin personas reconocibles y sin matrículas reales.
- Sin banderas, patentes ni lugares reconocibles en las imágenes generadas con IA. Las generadas con IA no retratan
  personas, faenas ni operaciones reales.
- Personas generadas por IA: solo de espaldas o a menos de ~10 % de la altura de la imagen, con la aprobación del
  usuario registrada en el PR.
- Derechos de las imágenes generadas con IA: «generada con IA sin autor humano, uso interno en AeroControl según los
  términos del proveedor, escena ilustrativa».
- Antes de sumar una foto nueva se presenta al usuario (archivo, fuente, autor, licencia y tamaño) y sólo se descarga
  lo que apruebe.

| Archivo | Título original | Origen | Autor | Licencia | Obtenida | Cambios |
|---|---|---|---|---|---|---|
| `aerial-orthophoto.webp` | Orthophoto may 2023 | https://commons.wikimedia.org/wiki/File:Orthophoto_may_2023.jpg | DrMCf | CC0 1.0 | 2026-11-03 | Redimensionada a 1280×750, convertida a WebP, metadatos quitados |

## Imágenes generadas con IA

Flujo: el original vive fuera del repositorio; aquí solo queda su SHA-256, y el derivado se reproduce con
`tools/imagery/derive_photos.py` a partir de la receta de `tools/imagery/recipes.json` (ver `static/img/README.md`).
Cada imagen de esta tabla tiene también su receta (lo vigila `apps/core/test_ai_imagery.py`).

| Archivo | Descripción | Generada con | Encargo (id catálogo) | SHA-256 del original | Derechos | Generada | Aprobada | Cambios |
|---|---|---|---|---|---|---|---|---|
| `cordillera-lidar.webp` | Dron con sensor LiDAR ante cordillera nevada y valle desértico (escena ilustrativa) | no informada por el generador | 02 | f44f5d0f745be9770f5b9046a1e0be3abc23fb66a4768dab6a400ca5d56e3265 | Generada con IA sin autor humano, uso interno en AeroControl según los términos del proveedor, escena ilustrativa | 2026-12-21 | 2026-12-21 | Recorte 1112×941 (x 560–1672), WebP calidad 70, metadatos quitados |
