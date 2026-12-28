# Ilustraciones

Dibujos técnicos de línea. **Desde `LV-603` (2026-12-28) ninguna pantalla los carga:** fichas, estados vacíos
y portada usan la placa con glifo (`templates/generic/_glyph_plate.html`). Los archivos se conservan; la columna
«Se usaba en» es el registro de dónde estaban.

**Procedencia (`LV-505`, 2026-12-22):** los 16 archivos de la tabla se redibujaron a mano en SVG **dentro de este
repositorio** (misma licencia), tomando como referencia de composición láminas conceptuales generadas con IA; las
láminas no se calcan, no se incrustan ni se versionan. Reemplazan, con el mismo nombre, a los dibujos de estilo
«doodle» copiados de `AeroAcademy` (2026-10-13) y a los propios del 2026-11-03 (`LV-397`).

**Estilo:** trazo uniforme pizarra (`#33465f`, en `color` de la raíz y `stroke="currentColor"`), acento turquesa de la
app (`#087f78`), rellenos planos (`#e3eaf2`, `#cfe9e5`, `#ffffff`), cotas y retícula discretas. Sin volumen,
degradados, destellos, caras, texto, logos, modelos comerciales ni animación. Lo vigila
`apps/core/test_lv505_technical_illustrations.py`.

| Archivo | Muestra | Se usaba en |
|---|---|---|
| `drone-scan.svg` | dron capturando una nube de puntos | listas vacías de vuelos y aeronaves, inicio de sesión |
| `permit-clipboard.svg` | portapapeles de permiso verificado | permisos, «Cómo funciona» |
| `route-map.svg` | ruta con puntos de paso sobre un mapa | registros de operación vacíos |
| `survey.svg` | estación total, prisma y curvas de nivel | planes geoespaciales y faenas |
| `documents.svg` | carpeta con documentos | documentos y entregables |
| `certificates.svg` | certificado con sello | alertas vacías |
| `team.svg` | dos operadores con casco, sin rostro | ficha del operador, asignaciones |
| `maintenance.svg` | hélice, motor de rotor, batería y llaves de un dron | mantenciones y baterías |
| `data.svg` | panel de gráficos | bitácora de movimientos |
| `hero-planning.svg` | dron, barrido sobre el mapa, estación total y lista | sin uso en plantillas hoy |
| `fixed-wing-drone.svg` | dron de ala fija escaneando un terreno | «Cómo funciona» |
| `light-aircraft.svg` | avión liviano de ala alta | «Cómo funciona» |
| `helicopter.svg` | helicóptero en vista lateral | «Cómo funciona» |
| `control-tower.svg` | torre de control, edificios y pista | «Cómo funciona» |
| `kmz-area.svg` | área de vuelo KMZ sobre un mapa | solicitudes de vuelo vacías, «Cómo funciona» |
| `compliance-shield.svg` | escudo de cumplimiento y lista verificada | no conformidades, panel, «Cómo funciona» |

**Técnicas `tk-*`** (dibujos propios, 2026-11-16, `LV-451`; misma licencia del repo, sin logos ni texto de marca). A diferencia de las de arriba, son
**trazo de línea heredado**: no llevan colores propios, se dibujan en línea con
`<svg class="tk-art"><use href="…svg#art"></use></svg>` sobre `.tk-plate` (`static/css/tech.css`) y toman línea y acento del tema.
Las vigila `apps/core/test_tk_illustrations.py`.

| Archivo | Muestra | Se usaba en |
|---|---|---|
| `tk-operator.svg` (96×96) | radiocontrol con antenas y señal sobre retícula circular | listas vacías de operadores, asignaciones y habilitaciones |
| `tk-quad-top.svg` (240×160) | cuadricóptero en planta con cotas y rumbo | lista genérica vacía |

Las siluetas de equipos de `static/img/aircraft/` (`matrice-4`, `matrice-400`, `dock`, `gnss-base`) también son
propias, dibujadas de la forma del equipo y **sin logos ni texto de marca**. Las fotos de internet viven aparte, en
`static/img/photos/`, cada una con su licencia en `LICENSES.md`.

**Reglas**
- Sólo SVG propios o con licencia clara. **No se incorporan logos de terceros** (por ejemplo, de DJI) ni fotos sin
  licencia libre registrada en `static/img/photos/LICENSES.md` o aportadas por el usuario con derecho de uso.
- El trazo de las 16 es fijo y oscuro (una `<img>` no hereda el tema): van sobre una **lámina clara** (`.illus-tile`).
- Se cargan con `<img>`, nunca en línea, y no deben contener scripts ni enlaces externos (lo vigila
  `apps/core/test_lv302_illustrations.py`).
