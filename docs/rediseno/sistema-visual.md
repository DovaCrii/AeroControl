# Sistema visual — auditoría, especificación y etapas

Diseño: Opus 5.6 (2026-12-22). Implementación: Sonnet 5.6. El **estado** de cada acción vive sólo en
`seguimiento.csv`; el registro por bloque, en `MASTER_PLAN.md`. Este documento dice *qué* y *por qué*.
Reemplaza a `docs/ux-ui-plan.md` §3.2 (tipografía y densidad); el resto de ese plan sigue vigente.

## 1 · Auditoría

Método: copia local con todas las ramas visuales integradas (LV-494 a LV-509), datos ficticios, Edge,
17 pantallas en claro y oscuro a 1366×768 y 5 a 390×844. El tamaño, la posición y el contraste se midieron.

**No cambió con lo hecho hasta hoy:** marca, acceso, cabecera del panel, iconos e ilustraciones son
nuevos; la tipografía de trabajo, las tablas, las fichas y los formularios son casi los mismos.

### Defectos comprobados

| ID | Defecto | Evidencia |
|---|---|---|
| D1 | Volver de una ficha a la lista pierde el filtro | `?status=approved&show=all` → ficha → miga «Permisos» → lista sin parámetros |
| D2 | Encabezados de tabla y estados se dibujan a ~9 px | 5 reglas `font-variant-caps: all-small-caps` en `identity.css`; `test_typography_scale.py` mide `font-size` y no lo ve |
| D3 | «- Select an option -» en inglés en formularios en español | etiqueta vacía de Django 6.1 (`BLANK_CHOICE_LABEL`) |
| D4 | El botón de la bandeja dice «Abierta» (estado) y no «Abrir» (acción) | `msgid "Open"` compartido por dos sentidos |
| D5 | La tabla de datos de la ficha mezcla filas con y sin marco, con líneas casi blancas en oscuro | ficha de permiso |
| D6 | El dibujo de cabecera cruza el título | Permisos, Aeronaves y Bandeja |
| D7 | Los glifos de orden miden 9,75 px | todas las listas |
| D8 | El menú corta un rótulo contra el pie fijo a 768 px de alto | «Cumplimiento», «Mantenciones» |
| D9 | En móvil la casilla de selección queda cortada en la esquina de la tarjeta | Permisos, 390 px |

### Problemas de diseño

| ID | Problema | Medida |
|---|---|---|
| P1 | Las listas muestran pocas filas | Permisos: la tabla empieza en y=358 y las filas miden 58–89 px: **4 filas visibles**; Aeronaves empieza en 422 |
| P2 | Las capas del tema oscuro casi no se distinguen | tarjeta/fondo **1,12:1**; control/tarjeta **1,10:1** |
| P3 | Demasiados tamaños y demasiada negrita | hasta 14 tamaños en una pantalla; en el formulario, 59 de 78 textos en 700 |
| P4 | El título cambia de tamaño y de lugar | 24, 31 y 35,5 px; x entre 304 y 337; y entre 109 y 273 |
| P5 | La ficha entrega los datos tarde | primer dato en y=641; el paso del trámite va antes del título |
| P6 | El turquesa también marca cifras | «Vencidos 4» en turquesa en el reporte de vigencias |
| P7 | El rótulo de sección no coincide con el menú | Aeronaves dice «Padrón»; Bandeja y Vigencias dicen «Cumplimiento» |
| P8 | La barra superior gasta el lugar más visible en acciones raras | «Cambiar contraseña» y «Cerrar sesión» siempre a la vista; en móvil, tres filas |

### Panel principal

Hoy la primera pantalla (1366×768) muestra saludo, selector de ancho completo, dos enlaces externos, un
aviso de vencidos sin decir cuáles y la bienvenida; los indicadores quedan fuera de la vista. Los enlaces
SIGO y SIPA ya están en el menú («Enlaces oficiales»).

### Informes y reportes

Impresos con datos ficticios: mensual (caso de 12 faenas, 8 hojas), Dato Ejecutivo, estado documental y
catastro, en PDF, impresión del navegador, Excel, Word y CSV. No se revisaron la bitácora de vuelo, la
ficha de mantención ni las hojas del Manual.

| ID | Defecto comprobado | Causa |
|---|---|---|
| R1 | **PDF de estado documental: la tabla por faena se corta a ambos lados** y pierde el código de faena y la última columna | `Table(data)` sin `colWidths` en `apps/compliance/report_views.py` |
| R2 | «Por vencer en 30 días» vale 5 en el resumen y 0 en la comparación de la misma hoja | la comparación usa `due_30`, que cuenta sólo los días 16 a 30 |
| R3 | Columnas «Vence <=7d / <=15d / <=30d» son tramos excluyentes con nombre acumulado | rótulos |
| R4 | La variación se imprime `'+0`, con apóstrofo | `neutralize`, que protege Excel, aplicado al PDF |
| R5 | Imprimir desde el navegador en modo oscuro: marcos negros, texto casi invisible, filas en formato móvil y texto cortado; el catastro sale en 10 hojas | el papel hereda tema oscuro y diseño angosto |
| R6 | En Excel los números y las fechas van como texto: no se pueden sumar ni ordenar | `neutralize` convierte todo a texto |
| R7 | El catastro en PDF gasta la primera hoja en dos líneas | salto antes de la tabla |
| R8 | El Word sale sin membrete, corte ni número de página | `to_docx` |
| R9 | Mensual: «por vencer» y «renovar ya» tocan la columna de drones; «Pendiente» se sale de la tabla; etiquetas de la línea de tiempo encimadas | `report-a4-v3.css` y su plantilla |
| R10 | Mensual: se imprime el código interno «(LV-227)» | etiqueta `pending` |

Problemas de presentación: fechas AAAA-MM-DD en los PDF y DD-MM-AAAA en pantalla; «puede volar **hoy**» en
un informe con corte pasado; un cero en verde cuando no hay permisos que medir; media hoja vacía en casi
todo el mensual, mientras el resumen remite 5 de 10 acciones a otra hoja; Dato Ejecutivo sin logo, con
letra mínima y sin conclusión.

## 2 · Referencias

- **Carbon** (leído): filas de 24/32/40/48/64 px; encabezado y celda de 14 px; cada capa oscura es un
  paso más clara que la anterior; la barra de lote aparece al seleccionar.
  [Tabla](https://carbondesignsystem.com/components/data-table/style/) ·
  [Color](https://carbondesignsystem.com/elements/color/overview/)
- **WCAG 2.2** (leído): 3:1 en lo necesario para reconocer un control y su foco (1.4.11); objetivo mínimo
  de 24×24 px (2.5.8); contenido utilizable a 320 px, con excepción para tablas de datos (1.4.10).
- **Competidores**: sólo páginas públicas, así que **no se conoce su interfaz real**. AirData describe
  tarjetas de «listo / necesita atención»; DroneLogbook, un tablero de vigencias y un calendario;
  Dronedesk, registros auditables; Aloft, espacio aéreo. AirHub no se pudo leer. De ahí se toma un
  criterio, no un aspecto: *qué está listo y qué requiere atención* va primero.

## 3 · Especificación

### Tipografía

Prueba con los mismos datos en Permisos, 1366×768: Segoe UI (actual), Inter, IBM Plex Sans, Atkinson
Hyperlegible Next y Source Sans 3. **Propuesta: IBM Plex Sans.** Con Inter las fechas invaden la columna
de estado; Plex cabe y conserva formas claras en códigos y números. Es un juicio visual sobre capturas,
no un ensayo de legibilidad con personas. Licencia OFL 1.1.

- Reemplaza a Archivo y a JetBrains Mono **en pantalla**. Informes, PDF y la marca no cambian.
- Archivo local, subconjunto latino ES/EN, respaldo `system-ui`. Presupuesto: no superar los 189 KB que
  pesa hoy `Archivo.woff2`. Antes de adoptarla se comprueban en el archivo `tnum`, `zero`, tildes y ñ.

| Uso | Tamaño / línea | Peso |
|---|---|---|
| Título de página | 22 / 28 | 600 |
| Título de sección | 16 / 24 | 600 |
| Texto, celda, control, botón | 14 / 20 | 400 (botón 500) |
| Etiqueta de campo | 13 / 18 | 600 |
| Encabezado de tabla, estado, texto auxiliar | 12 / 16 | 600 / 400 |
| Cifra de indicador | 28 / 32 | 600 |

Sin versalitas, sin mayúsculas forzadas en tablas y estados, sin 700 salvo énfasis. Cifras tabulares en
tablas y fechas; cero con barra en folios y series si la fuente lo trae.

### Capas del tema oscuro

> Desde `LV-593` (2026-12-28) el objetivo es un tema único: ver [DESIGN.md](DESIGN.md), que manda sobre esta
> sección y sobre los colores del claro. El oscuro se retira por bloques.

| Capa | Hoy | Propuesta | Contraste |
|---|---|---|---|
| Fondo | `#0d131d` | `#0a0f17` | — |
| Tarjeta y tabla | `#161f2d` | `#172231` | 1,20:1 con el fondo |
| Control y encabezado de tabla | `#1b2737` | `#223147` | 1,22:1 con la tarjeta |
| Línea divisoria | `#33435b` | `#3b4d68` | 1,87:1 (decorativa) |
| Borde de control | `#6c81a3` | `#7389ab` | 3,69:1 sobre control |
| Texto secundario | `#b5c1d1` | `#b9c5d6` | 7,52:1 sobre control |

La capa se reconoce por tono **y** línea. Claro: sólo fondo `#eef2f7` y línea `#ccd6e3`. Turquesa: acción
principal, selección, foco y enlaces; nunca una cifra ni un estado. Los `--sev-*` no cambian; se vuelven
a medir sobre las capas nuevas.

### Tabla de trabajo (patrón: Permisos)

1. Encabezado de una línea: miga, título, total y pendientes; una acción principal. Sin dibujo detrás.
2. Filtros en una fila: búsqueda, los dos más usados, «Más filtros» con contador de activos, vistas y
   columnas. Todo filtro activo queda visible y se quita con un clic.
3. Fila cómoda de 48 px y compacta de 40. Listas largas: primero más «+N», con la lista completa
   accesible por teclado y en la ficha.
4. Encabezado con una capa propia; números y fechas alineados; estado con texto y símbolo.
5. Acciones de fila discretas; la barra de lote aparece al seleccionar.
6. Móvil: tarjeta con folio, estado, vigencia y centro; el resto en «Ver más». Nada desaparece.
7. **Volver conserva filtro, orden y página**: la lista guarda su consulta y la miga la restituye. Sin
   `HTTP_REFERER` ni redirecciones abiertas: sólo parámetros propios de esa lista.

No cambian el orden de columnas (hay vistas guardadas), permisos, rutas ni reglas.

### Panel principal

Prototipo: `prototipos/panel.css` y `panel.js`. Orden: **estado → qué hacer → contexto → futuro**.

1. Encabezado: título, fecha, operaciones y permisos; selector de centro y «Nuevo permiso» en la misma
   línea. La cabecera topográfica se conserva como fondo, sin cruzar texto ni controles.
2. Cuatro indicadores (flota, seguro, credenciales, permisos) con fracción, barra por estado y lo que falta.
   Los tramos de la barra son excluyentes y suman el total.
3. «Requiere atención»: una lista única con estado, qué, dónde, cuánto y acción. Reúne lo que hoy está en
   avisos, vencimientos, espera de la DGAC y mantenciones por definir. Primero lo vencido.
4. «Entorno hoy» compacto al costado, con su advertencia referencial.
5. «Próximos 90 días»: línea por tipo (seguros, permisos, credenciales, mantenciones) con cantidad y
   color; cada marca abre su lista. Tiene alternativa en tabla para lector de pantalla.
6. Debajo: cumplimiento por faena y vuelos por mes. La bienvenida va al final y se puede ocultar.

Mismos datos, permisos (`LV-191`) y filtro por faena; sin consultas por fila y dentro del presupuesto de
`test_lv237`. En el prototipo, las cifras son de muestra.

### Informes: una hoja para entregar

Prototipo: `prototipos/hoja.html`. Orden: identidad y corte → **conclusión en una frase** → cifras → tabla
por faena → qué hay que resolver → fuente y página.

- Fechas DD-MM-AAAA, coma decimal, texto de 9,5 pt o más, números a la derecha, estado con texto y símbolo.
- El papel es siempre claro y con diseño de papel, sin importar el tema ni el ancho de pantalla.
- Excel con números y fechas de verdad; se siguen neutralizando los textos. Word con membrete y página.
- Un cero sin nada que medir se escribe «sin datos», no en verde.
- **Los informes ya emitidos no cambian.** Lo estructural del mensual va en un diseño nuevo (4); en el 3
  sólo se corrigen choques de texto, y el HTML congelado sigue igual byte a byte.

### Ficha y formulario

- **Ficha:** miga, título con estado y faena, acciones; a la izquierda los datos en dos columnas; a la
  derecha «Qué falta» y el trámite. En móvil, «Qué falta» va primero.
- **Formulario:** ancho de lectura limitado, campos cortos en pares, secciones numeradas, errores junto
  al campo y resumen arriba, acciones siempre alcanzables.
- **Estados** comunes a todas: cargando, vacío (nada aún / filtro sin resultados), error con reintento y
  sin acceso, siempre con la siguiente acción.

### Navegación y barra superior

El usuario dio libertad de rediseño completo (2026-12-22); queda decidido:

- **Menú:** Panel, Bandeja y Alertas arriba; luego Vuelo, Cumplimiento, Flota y personal, Faenas y
  movimientos, Informes; al final Ayuda y administración, con «Cómo funciona». Sólo se abre el grupo en
  uso. Un solo color de acento en vez de uno por sección. El pie fijo ya no tapa entradas (D8).
- **Barra superior:** búsqueda, tema y un menú con el nombre de la persona que reúne idioma, contraseña
  y cierre de sesión. En móvil, una sola fila.

Límite de esa libertad: permisos, rutas, reglas operativas, informes emitidos y PDF no cambian.

## 4 · Etapas

| Etapa | Bloque | Contenido | Depende de | Cierre |
|---|---|---|---|---|
| 0 | — | Fusionar LV-500, 495, 494, 502/506, 503/507, 504, 505, 508, 509 | CI | `main` con todo; demo revisada |
| 1 | LV-510 | Tipografía (D2, D7, P3) | archivo de la fuente | ningún texto por debajo de 12 px **dibujado**; ≤ 6 tamaños en Permisos |
| 1 | LV-511 | Capas oscuras (P2, P6) | — | contrastes de §3 vigilados por prueba |
| 1 | LV-512 | Tabla de Permisos (D6, D9, P1) | 510, 511 | tabla en y ≤ 220 y ≥ 9 filas a 1366×768; sin pérdida de datos en 390 px |
| 1 | LV-513 | Volver con filtro (D1) — *corrección funcional* | — | prueba que falla antes y pasa después |
| 1 | LV-514 | Textos (D3, D4) — *corrección funcional* | — | prueba en español de ambos casos |
| 1 | LV-522 | **Panel principal** | 510, 511 | a 1366×768 se ven los 4 indicadores y al menos 5 tareas; en 390 px sin desborde |
| 1 | LV-523 | Informes: defectos R1 a R8 — *corrección funcional* | — | ninguna tabla fuera del margen con nombres largos; cifras iguales entre secciones; Excel suma |
| | | **Alto: mostrar antes/después en local** | | |
| 2 | LV-524 | Hoja nueva para estado documental, catastro y Dato Ejecutivo | 523 | conclusión, cifras y acciones en la primera hoja |
| 2 | LV-525 | Informe mensual: R9 y R10 en el diseño 3; diseño 4 sin hojas medio vacías | 523 | congelados idénticos; sin choques con 12 y 20 faenas |
| 2 | LV-526 | Revisar bitácora de vuelo, ficha de mantención y hojas del Manual | 524 | hallazgos con evidencia |
| 2 | LV-515 | Extender la tabla a Flota, Operadores, Vuelos, Alertas, Mantenciones e Informes | 512 aprobado | mismas medidas por lista |
| 2 | LV-516 | Encabezado, orientación, menú y barra superior (D8, P4, P7, P8) | 512 | título en la misma posición en las 17 pantallas |
| 3 | LV-517 | Fichas (D5, P5) | 516 | primer dato en y ≤ 260 |
| 3 | LV-518 | Formularios | 516 | recorrido completo por teclado |
| 3 | LV-519 | Estados de carga, vacío, error y sin acceso | 516 | uno de cada uno comprobado |
| 4 | LV-520 | Accesibilidad: dos temas, 375/820/1024/1440, zoom 200 %, teclado | 1–3 | cierra AC-14 |
| 4 | LV-521 | Consolidar CSS: retirar reglas sustituidas | 1–3 | menos peso que hoy (app 154 KB + identity 103 KB) |

**Reutilizar:** tokens `--ac-*`/`--sev-*`, `worktable.js` (orden, columnas, vistas, densidad), HTMX, chips.
**Consolidar:** encabezados y tablas en los parciales genéricos; dos hojas grandes de CSS.
**Postergar:** favoritos, mapa de sitios, fotos por equipo, indicadores nuevos: son funciones, no estilo.

## 5 · Límites

No se probaron acceso denegado, errores del servidor, teclado, zoom real ni otros navegadores. Alertas,
Vuelos y Mantenciones se vieron vacías. El prototipo inyecta estilos en el navegador: no es código, y sus
textos («22 en total») son de muestra.
