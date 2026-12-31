# Changelog

Todos los cambios notables de este proyecto se documentan en este archivo.

El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/),
y este proyecto usa versionado `alpha`/`beta`/semántico informal mientras
está en fase de estabilización (ver [MASTER_PLAN.md](MASTER_PLAN.md)).

## [Unreleased]

### LV-678 (2026-12-30) — Los avisos del permiso al momento

- Aprobar, denegar, completar, corregir, archivar o restaurar un permiso actualiza sus alertas sin esperar al trabajo nocturno.
- Si una renovación se deniega o se archiva, vuelven los avisos del permiso anterior.
- Sin migraciones ni `.mo`.

### LV-677 (2026-12-30) — Archivar cierra sus avisos

- Archivar un registro cierra sus alertas y las de sus documentos; restaurarlo las reabre.
- Lo archivado ya no genera alertas nuevas ni aparece en los vencimientos.
- Sin migraciones; con `.mo`.

### LV-676 (2026-12-30) — Las alertas avisan solo de lo vigente

- Ya no alertan las versiones reemplazadas ni el documento de una serie (resolución JAC, inscripción, inspección) que otro ya renovó: bandeja, panel, correo y lista del asistente.
- Cargar la inscripción o inspección nueva cierra de inmediato el aviso de la anterior. La resolución JAC anterior no se cierra antes de vencer si sigue vigente junto a la nueva.
- Al cambiar una fecha dentro de la ventana queda una sola alerta abierta; reprogramar una mantención cierra la suya.
- Sin migraciones; con `.mo`. La primera corrida de `generate_alerts` tras desplegar puede cerrar varias alertas de una vez.

### LV-675 (2026-12-30) — Cada alerta cerrada dice por qué

- La alerta guarda cómo se cerró, quién y con qué registro; los cierres automáticos ya no quedan sin motivo.
- La bandeja de resueltas muestra «Resuelta por»; el nombre y el enlace solo para quien puede ver ese registro.
- **Con migración** (`compliance/0035_alert_resolution_source`) y `.mo`. Las alertas cerradas antes quedan como estaban.
### LV-682 (2026-12-31) — Los formularios dicen por qué no guardaron

- Asignaciones, «Asignar a una aeronave» y la revisión de la resolución JAC muestran los errores que no pertenecen a un campo.
- Sin migraciones, estáticos ni `.mo`.

### LV-681 (2026-12-31) — Símbolo «Frecuencia de torre»

- La marca es ahora una torre de control con ondas de radio, en el encabezado, el acceso, el bloqueo, la pestaña y el ícono de la aplicación.
- Sin migraciones ni `.mo`; con estáticos.

### LV-680 (2026-12-31) — El símbolo nuevo se ve al desplegar

- Las imágenes SVG de las hojas de estilo llevan la versión de su contenido: el navegador ya no conserva hasta un día el dibujo anterior.
- Sin migraciones ni `.mo`; con estáticos.

### LV-679 (2026-12-30) — Acceso y bloqueo rediseñados

- La tarjeta del acceso tiene una banda con el saludo «Acceso a operaciones», una franja que dice en qué entorno se está, el formulario y el pie. El bloqueo sigue la misma forma.
- El botón «Mostrar» ya no se desplaza cuando aparece el aviso de Bloq Mayús.
- Sin migraciones; con estáticos y `.mo` (`collectstatic` y reinicio).

### LV-671 (2026-12-30) — Fondo con curvas de nivel

- El área de trabajo, la barra superior y el menú llevan curvas de nivel tenues en pantallas anchas. No aparecen al imprimir, en teléfonos ni con contraste alto.
- Sin migraciones; con estáticos (`collectstatic` y reinicio).

### LV-670 (2026-12-30) — Nuevo símbolo de AeroControl

- El símbolo pasa a un ala de despegue vertical dentro del anillo de su espacio aéreo. En la pestaña, la barra, las páginas de error y el ícono instalable va reducido; en el acceso y el bloqueo, completo.
- El emblema del acceso y del bloqueo se ve más grande, para que se distingan el anillo, las hélices y las marcas.
- El ícono instalable recortable (`maskable`) tiene su propio archivo, para que el recorte no corte el dibujo.
- Sin migraciones; con estáticos (`collectstatic` y reinicio).

### LV-673 (2026-12-30) — Tokens de API con vencimiento y revocación

- `API_TOKEN_MAX_AGE_DAYS` (0 = sin vencimiento) y `API_TOKEN_ENDPOINT_ENABLED`.
- Cambiar la contraseña (web, `/admin/` o consola) revoca el token de la persona.
- Comando `api_tokens` para listar (sin claves) y revocar.
- Sin migraciones; con `.mo` (reinicio).

### LV-672 (2026-12-30) — Limitar /admin/ al tailnet

- Variable nueva `ADMIN_ACCESS`: `all` (por omisión), `tailnet` (solo con la identidad que agrega `tailscale serve`; Funnel recibe 404) u `off`.
- Sin migraciones ni estáticos; con reinicio.

### LV-669 (2026-12-30) — «Todos los documentos» vuelve al menú

- El menú lateral tiene un grupo «Documentos» con «Todos los documentos» y «Documentos de la empresa» (antes en Cumplimiento). Ambos piden `view_document`.
- Sin migraciones; con `.mo` y estáticos (`collectstatic` y reinicio).

### LV-668 (2026-12-30) — Un solo vigente por serie de la aeronave

- En la resolución de la JAC, el certificado de inscripción y la inspección del dron, un documento vencido ya no deja la aeronave «no operativa» si otro de la misma serie sigue en vigor. Los demás tipos no cambian.
- «¿Puedo volar?» y la revisión de una aeronave del asistente aplican la misma regla.
- El informe mensual, al armarse, elige en esas series el de vencimiento más lejano entre los cargados hasta el corte; los informes ya congelados no se recalculan.
- La ficha de un documento lista como versiones anteriores sólo las del mismo tipo y sin archivar.
- Comando nuevo `reconcile_document_series` (simulación por defecto; `--apply` pasa a historial los anteriores, cierra sus alertas y lo audita). Las resoluciones JAC con más de una vigente sólo se listan.
- Sin migraciones, `.mo` ni estáticos.
### LV-667 (2026-12-30) — La ficha del centro de costo dice la verdad

- La pestaña Flota muestra la condición propia de cada aeronave: un dron dañado figura «Mal estado» y ya no «Retirada».
- Flota y Operadores listan sólo asignaciones vigentes y futuras. El respaldo por vínculo directo (LV-33) es por recurso: no entra quien tenga asignación vigente ni revive una terminada en la faena.
- «Credenciales» marca vencida si la credencial DGAC venció y ya no cuenta habilitaciones archivadas.
- Sin migraciones, `.mo` ni estáticos; requiere reinicio.
### LV-666 (2026-12-30) — Asignar un documento a una aeronave

- La ficha del documento ofrece «Asignar a una aeronave»: mueve el mismo documento y deja registro de origen y destino. No aplica a versiones antiguas, registros operacionales, revisiones de misión ni documentos que usan mantenimiento, un plan o un análisis de vuelo.
- Si es una resolución de la JAC, se relee y se confirma antes de moverla.
- Al reemplazar una resolución de la JAC ya no aparecen las fechas de la anterior: se leen del PDF nuevo.
- Sin migraciones; con `.mo` (reinicio).

### LV-665 (2026-12-30) — La resolución JAC se reconoce desde cualquier carga

- Cargar la resolución desde un centro de costo, sin elegir tipo, con otro tipo, desde el cuadro emergente o como único archivo de «Subir varios» lleva a la revisión, con fechas y aeronave propuestas.
- Las aeronaves del centro de costo van primero; se avisa si la elegida es de otro, o si el papel nombra varios registros. Se puede conservar lo elegido sin leer el documento.
- Sin migraciones ni dependencias; con `.mo` (reinicio).

### LV-664 (2026-12-30) — Selector de aeronaves y operadores

- En el permiso de vuelo, las aeronaves van en filas con matrícula, modelo, número de serie y seguro; los operadores siguen en rejilla. Lo elegido aparece en etiquetas que permiten quitarlo, con lo vencido destacado (avisa, no bloquea).
- Cada selector es un grupo con nombre accesible y `id` propio, así que el enlace del resumen de errores llega. En angosto cada fila se apila.
- El resumen lateral cuenta en vivo las aeronaves y operadores elegidos y los que tienen seguro o credencial vencidos.
- Estado, número, altitud y tipo de área ocupan todo el ancho.
- Al recuperar un borrador, las casillas que se desmarcan actualizan las etiquetas y los contadores.
- Sin migraciones ni consultas nuevas; con `.mo` y estáticos (`collectstatic` y reinicio).
### LV-663 (2026-12-30) — Permiso de vuelo a todo el ancho

- El formulario del permiso (alta y edición) usa todo el ancho: rejilla de 12 columnas (`css/forms.css`, reutilizable), secciones numeradas con filete y un resumen lateral fijo con «Falta completar» / «Con errores», y Guardar, Guardar borrador y Cancelar (enlace).
- En angosto el resumen queda tras los campos y las acciones quedan fijas abajo. Sin JS el formulario funciona igual.
- Sin migraciones; con `.mo` y estáticos (`collectstatic` y reinicio).
### LV-661 (2026-12-29) — Entorno hoy: un panel con línea de 24 horas

- En el panel, «Entorno hoy» es una sola superficie: temperatura, condición y viento de la hora elegida, carriles de 24 h desde la hora actual (temperatura, viento, avisos, noche, ventana de centelleo), selector de hora, tabla por hora y espacio aéreo.
- Se retiran las tres tarjetas teñidas, las chapas e iconos, y el anemómetro, el reloj y la regla.
- Noche y ventana típica comparten carril, el centelleo se dice junto a él y cada zona ocupa una línea (el nombre completo queda en el título).
- Al volver a la pestaña pasados 30 minutos se pide de nuevo; no hay sondeo.
- Sin migraciones; con `.mo` y estáticos (`collectstatic` y reinicio).
### LV-659 (2026-12-29) — Panel: contraste y textos

- Barras de indicadores y bordes de pestañas y marcas más visibles; «meta 90 %» escrita en vez de la muesca; sin fondo rosado en la columna «Vencido».
- El estado dice el tramo («Hasta 15 días»); «1 no operativa»; acciones cortas; «Se muestran N de M» con enlace a la bandeja; «Foto desactualizada» en Espacio aéreo.
- Los títulos de documento generados usan dd-mm-aaaa; los guardados no cambian y el panel los muestra así.
- Sin migraciones; con `.mo` y estáticos (`collectstatic` y reinicio).
### LV-662 (2026-12-30) — El Anexo B no da fases por cumplidas

- Informe mensual, diseño 5: las fases cuyo mes ya pasó no llevan estado (se retiran «Cumplida» y el borde verde). La fase en curso dice «En curso» y, en el cierre del año, «En curso: ver sección N».
- Sin migraciones, `.mo` ni estáticos; no cambia el payload ni los datos congelados.
### LV-660 (2026-12-29) — Centro de costo con una sola forma

- Las etiquetas de centro de costo son siempre una píldora con relleno pálido y borde del mismo color; se retiran la variante hueca y el cuadrado.
- Hay diez colores; a partir del undécimo centro activo se repiten y los distingue el código. Ninguno se parece al ámbar de «Vence» ni al rojo de «Vencido».
- Sólo cambia la pantalla, no lo impreso. Sin migraciones; con estáticos (`collectstatic` y reinicio).

### LV-658 (2026-12-29) — Avisos operativos

- El vigilante mide el borrador del informe mensual por mes calendario: desde el día 2 avisa si no hay una corrida correcta y real; las `--dry-run` no cuentan.
- Dirección recibe un correo cuando el borrador queda listo y, el día 4, un recordatorio si sigue sin aprobar (dentro del resumen diario; sin timer nuevo).
- Los vencimientos de aeronaves y operadores sin centro de costo van en un correo aparte a Dirección.
- Sin migraciones ni estáticos; con `.mo`.

### LV-657 (2026-12-29) — Brechas de cierre

- Cierre mensual: bajo 1680 px la nota va en su renglón y «Cumple» / «No cumple» quedan a la vista.
- Operadores: un nombre largo salta de línea en vez de montarse sobre la credencial.
- Los estados vacíos ya no repiten el título de la página ni cortan la frase.
- Nuevo permiso: seguro en dd-mm-aaaa y marcas «Vencido» / «Credencial vencida»; no cambia lo que se puede elegir. La ficha dice «Comienza el 31-12-2026».
- «¿Puedo volar?»: el botón dice «Comprobar». En Permisos, «Mostrar» dice «No archivados», que es lo que filtra.
- Textos en español unificados en trato de usted.
- Sin migraciones; con `.mo` y estáticos (`collectstatic` y reinicio).
### LV-656 (2026-12-29) — Pendientes visuales

- En el panel, los permisos de vuelo por centro de costo muestran estado y próximo vencimiento al centro; lo mismo el estado en el historial de revisión y el número del día en el calendario mensual. Sólo en pantalla.
- En Aeronaves a 1366 px, «Presentado en SIGO, esperando la JAC» ya no se parte en dos líneas.
- Habilitación vencida, resultado de evaluación y respuesta correcta del banco usan la misma etiqueta que el resto, con símbolo además del color.

### LV-655 (2026-12-29) — Ajustes de tablas

- En Documentos, la columna Tipo es más ancha y deja de partirse en tres líneas.
- Solicitudes SIGO ya no muestra un encabezado «Acciones» sin columna debajo.

### LV-654 (2026-12-29) — Tablas alineadas

- Encabezado y celda llevan la misma alineación en listas, fichas, reporte, catastro, auditoría y administración: nombres y texto a la izquierda; estados, centro de costo, fechas, conteos y acciones al centro; medidas y totales a la derecha.
- Nueva hoja `static/css/tables.css`, sólo en pantalla: fondo de tabla, encabezado y centrado desde 768 px; las tarjetas móviles y lo impreso no cambian.
- En Aeronaves, «Sin asignar» ya no se corta y el trámite del seguro va como texto bajo la insignia de fecha.
- En Documentos y Mantenciones las acciones de fila son «Ver» más un menú; «Eliminar» sigue exigiendo su permiso.
- Sin migraciones ni `.mo`; con estáticos (`collectstatic` y reinicio).

### LV-653 (2026-12-29) — Etiquetas únicas

- Nueva hoja `static/css/labels.css`, sólo en pantalla: un tamaño (12/16, 24 px), caja sólo para estados de excepción y vencimiento, y tonos medidos a 4,5:1 o más. Lo impreso conserva sus colores.
- Correcto, archivado y neutro pasan a símbolo y texto; los tipos, a icono y texto de color; matrícula, permiso y documento, sin caja; el Centro de Costo es la única píldora.
- Una habilitación ya no usa el verde de «correcto» ni los tonos de estado.
- Símbolos: ⚠ vencido y reloj por vencer (antes ✕ y ◆ en el panel).

### LV-652 (2026-12-29) — Contraste de los correos

- En el informe ejecutivo, el gris, el naranja de «por vencer» y el verde de mejora son más oscuros y llegan a 4,5:1; el resumen de alertas usa el mismo gris.
- En el resumen de alertas, los tramos de 7 y 15 días usan tonos más oscuros en el título y la fecha.
- Sin migraciones, `.mo` ni estáticos.

### LV-651 (2026-12-29) — Superficies planas y tipografía

- Las cabeceras de sección son planas (tinte de la sección al 7 % y borde): se retiran los dibujos, `section-heads.js`, los fondos de módulo y sus máscaras, y el título no se parte en dos líneas.
- Se quitan la cuadrícula de fondo (aplicación, portada y acceso), las rayas y el degradado de la ficha de aeronave, las rayas de la línea de orientación, la retícula y el halo de los estados vacíos, la entrada escalonada y la elevación de las tarjetas que no son enlace.
- «.btn-link» y la cifra de advertencia usan los colores de la aplicación.
- Los títulos de página y de tarjeta van en Archivo 700 (sin cambios en el papel ni en las hojas de informe).
- Sin migraciones ni `.mo`; con estáticos (`collectstatic` y reinicio).

### LV-644 a LV-648 (2026-12-29) — Estados veraces

- Un documento vencido dice «Vencido»; su versión se lee «Actual» o «Anterior», sin verde. Una versión reemplazada ya no muestra «Vigente» en la ficha ni en la sección de documentos.
- Los vencidos dicen «Vencido» (seguro, documento) o «Vencida» (credencial, habilitación, evaluación) en vez de «Atrasada».
- La bandeja de alertas avisa cuántas informativas quedan sin mostrar y enlaza a todos los niveles; sin críticas, ya no dice que no hay alertas abiertas.
- Una mantención pendiente o en curso con fecha pasada muestra «Atrasada N días».
- La tarjeta de tareas escribe la fecha como día-mes-año.
- Sin migraciones; con `.mo`.
### LV-650 (2026-12-29) — Panel sobrio

- La cabecera del panel es plana: se retiran el dibujo con el dron (LV-552), el degradado, la caja y el saludo.
- Las tarjetas son blancas; cada indicador muestra su estado en la placa del icono (rojo por vencidos; ámbar por vencer o bajo la meta; verde; neutra sin registros).
- «Requiere atención» queda en columnas fijas y rotuladas, con el detalle bajo el nombre.
- SIGO y SIPA y «Entorno hoy» pierden los filetes laterales; los títulos y cifras del panel usan Archivo.
- Sin migraciones ni `.mo`; con estáticos (`collectstatic` y reinicio).

### LV-643 (2026-12-29) — Color y barra

- El menú lateral y la barra superior usan un azul más vivo, con acentos de sección más saturados; sólo el grupo de la página actual lleva fondo y filo del color de su sección (los demás, color en el icono; uno abierto a mano, una franja azul neutra).
- La letra del menú es de 14 px (títulos y fila actual en negrita media), «Navegación» deja las mayúsculas espaciadas y «Ayuda y administración» ya no se ve atenuada.
- La acción (botones y enlaces) pasa a un petróleo más claro, también en el acceso y en los gráficos del panel; la sección informes del área de trabajo pasa a verde.
- Sin migraciones ni `.mo`; con estáticos (`collectstatic` y reinicio).

### LV-642 (2026-12-28) — Filtros de asignaciones

- «Todos los centros de costo» y el resto de los filtros se leen completos en las asignaciones de aeronave y de operador.
- Sin migraciones ni `.mo`; con estáticos.

### LV-640 (2026-12-28) — Panel del informe mensual

- El estado, la acción principal y los avisos quedan en un panel junto a la hoja, que se ve desde el primer pantallazo en pantallas de 1440 px o más.
- Las revisiones anteriores y las etapas quedan plegadas; la emisión vigente se enlaza fuera del historial cuando se mira otra.
- El título de la pantalla es el mes; el código del informe va debajo.
- En el teléfono la hoja se desplaza completa de lado (antes se cortaba el borde izquierdo).
- Lo impreso no cambia. Sin migraciones ni `.mo`; con estáticos (`collectstatic` y reinicio).

### LV-631 (2026-12-28)

- Las asignaciones de aeronave y de operador muestran qué equipo o persona es, en qué faena
  (con su color), si está vigente, futura o terminada, y dónde está físicamente la aeronave.
  Se filtra por faena, situación y ubicación, y arriba se resume cuántos hay por faena y quién
  no tiene ninguna.
- Acciones nuevas: «Mover» (destino, fecha y motivo; una o varias filas, o desde la ficha),
  «Liberar» y «Actualizar ubicación» (sin cambiar de faena). El alta y la edición de una
  asignación también preguntan «¿Dónde está el equipo?».
- El formulario pasa a dos columnas con la situación actual al lado. Los formularios ya no
  dibujan la ilustración del módulo detrás del título.
- En las filas queda «Mover» a la vista y el resto («Liberar», «Ubicación», «Editar») en un menú;
  «Buscar» va en la línea de los filtros.
- Con una orden de mantención abierta, la aeronave no puede salir de «mantención» desde ningún
  formulario; el mensaje lo explica y enlaza la orden. Cerrarla o anularla la libera como antes.

### LV-630 (2026-12-28)

- El centro de costo de una aeronave u operador ya no se cambia al editar la ficha: sólo al moverlo. Al registrar o importar se crea la asignación inicial.
- Una asignación con inicio futuro no rige hasta esa fecha; al vencer o empezar, `sync_current_assignments` (con `--dry-run`) pone al día la ficha.
- Asignación en lote: rechaza contratos cerrados, sólo ofrece planificada o activa y dice cuántos movió.
### LV-628 (2026-12-28) — La resolución JAC pendiente se confirma desde la ficha

- Una resolución guardada por quien no puede editar aeronaves ya no se aplica sola.
- La ficha muestra la vigencia actual y la nueva, con un botón para aplicarla (permiso de editar aeronaves).
- Lleva migración (`registry.0050`); sin estáticos.

### LV-641 (2026-12-28) — Jerarquía de la bandeja de alertas

- El vencimiento es la primera columna; el tipo de entidad va al lado del nombre (ya no se ordena desde un encabezado; filtro, color y `?sort=entity_type` siguen).
- «Resolución» sólo aparece al ver resueltas o todas.
- «Resolver» y «Preparar aviso» van en una línea; en pantallas anchas la tabla queda centrada.
- Sin migraciones ni `.mo`; con estáticos (`collectstatic` y reinicio).

### LV-625 a LV-627 (2026-12-28) — Base de la carga de documentos

- El documento queda en la empresa del registro al que se adjunta.
- «Subir varios» guarda la huella de cada archivo, reutiliza el archivo idéntico y, si el lote falla, no deja archivos sueltos.
- El aviso de archivo repetido ya no nombra ni reutiliza documentos de otra empresa.
- Sin migraciones, estáticos ni `.mo`.

### LV-620 a LV-624 (2026-12-28) — Resolución de seguro de la JAC

- Al cargar en PDF la Resolución Exenta de la JAC, la aplicación lee sus datos y vigencias y los muestra para confirmar antes de guardar. La fecha de la resolución se toma de la firma digital y así se indica.
- Si el registro DGAC (o la serie o matrícula) del papel no coincide con la aeronave, se pide confirmación. Sin aeronave, se propone por el registro.
- La ficha de la aeronave muestra la actividad y las zonas autorizadas de vuelo.
- Quien no puede editar aeronaves guarda el documento, pero el seguro de la ficha queda pendiente y se avisa.
- Con migración (`registry/0049`) y traducciones (`.mo`). Sin estáticos.

### LV-604 (2026-12-28)

- Barra lateral ordenada: mismos márgenes y alto en todas las filas, textos alineados, «Ayuda y administración» al pie y el fondo de la columna hasta el final de la página.

### LV-603 (2026-12-28)

- Las ilustraciones de fichas, listas vacías, «Cómo funciona», panel y aeronave sin foto se reemplazan por una placa con el icono de su sección, igual en todas partes. Las fotos y los logos no cambian.

### LV-602 (2026-12-28)

- Documentación y verificador de contraste puestos al día con el tema único.

### LV-601 (2026-12-28)

- Retirado el resto del tema oscuro en las hojas y scripts de cada módulo y del acceso. La aplicación se ve igual.

### LV-600 (2026-12-28)

- Limpieza del tema oscuro en las hojas globales: unos 17 KB menos de CSS. La aplicación y lo impreso se ven igual.

### LV-599 (2026-12-28)

- Barra lateral colapsada: ya no lista todas las entradas; cada icono de sección abre un menú flotante (clic o teclado, `Escape` lo cierra), con la sección de la página actual marcada. Panel, Bandeja y Alertas quedan fijos arriba aunque la ventana sea baja, y «Enlaces oficiales» tiene icono propio.

### LV-598 (2026-12-28)

- Un solo tema claro: se retira el botón de tema; la aplicación se ve clara aunque el equipo use modo oscuro, y la preferencia guardada se borra.
- Páginas de error (403, 404, 500): mismo aspecto que el acceso, con la marca.
- Alertas sin filas: la columna «Regla» ya no desaparece. Administración en teléfono: la fecha de los trabajos programados ya no se parte en cuatro líneas.

### LV-597 (2026-12-28)

- Gráficos: colores del tema claro visibles (≥3:1) sin cambiar el oscuro.
- Fichas: las etiquetas largas ya no se montan sobre el valor.
- Teléfono: los títulos y las casillas de datos SIGO ya no parten palabras.

### LV-596 (2026-12-28)

- Acceso y bloqueo: apariencia del tema claro «Pizarra & Niebla», panel de la foto con más presencia y bordes de los campos visibles (≥3:1) en ambos temas.

### LV-595 (2026-12-28)

- Barra lateral: ya no salta al cargar cuando está en modo icono o con ancho propio; el botón de colapsar anuncia su estado; la página actual siempre queda a la vista en el menú; el contador de alertas ya no tapa la campana.
- Barra superior: el buscador se encoge en vez de partirla en dos filas en ventanas de 768-769 px.

### LV-613 (2026-12-28)
- **LV-613:** las páginas viajan comprimidas; fuentes e imágenes de fondo ya no se revalidan cada minuto (una imagen reemplazada con el mismo nombre puede tardar hasta un día en verse).

### LV-612 (2026-12-28)
- **LV-612:** la bandeja de trabajo carga más rápido: ya no hace una consulta por cada alerta.

### LV-611 (2026-12-28)
- **LV-611:** el calendario pesa mucho menos: la tabla de respaldo se pide con el enlace «Ver el mes como tabla».

### LV-610 (2026-12-28)
- **LV-610:** el correlativo de permisos y planos geográficos se compara como número: después del folio 1000 ya no fallan las altas.
### LV-594 (2026-12-28)
- El tema claro pasa a «Pizarra & Niebla»: barra superior y menú lateral en azul pizarra, fondo gris frío, acciones en azul petróleo y aviso informativo en azul. Mejora el contraste de «Archivar», «Sistema interno», los campos y los textos en rojo y verde. El tema oscuro no cambia. Sin migraciones; lleva estáticos.

### LV-593 (2026-12-28)
- Documento de diseño del tema único «Pizarra & Niebla» (`docs/rediseno/DESIGN.md`): tokens, contrastes calculados y reglas de uso. Sólo documentación.

### LV-560 (2026-12-24)
- - **LV-560:** la importación CSV de centros de costo, aeronaves y operadores señala la línea con problemas y no crea nada del lote.

### LV-559 (2026-12-24)
- - **LV-559:** se rechazan datos que no pudieron ocurrir (vuelos sin permiso aprobado, fechas futuras, cifras negativas, habilitaciones repetidas, contratos cerrados) y se bloquea la edición de entregables firmados y solicitudes ya presentadas. Los registros antiguos siguen editables mientras no se toque el valor observado.

### LV-558 (2026-12-24)
- - **LV-558:** el panel, los listados y las fichas ya no muestran botones, enlaces ni cifras que el usuario no puede abrir (terminaban en 403).

### LV-557 (2026-12-24)
- Corregidos errores 500 (editar tarea del Kanban, parámetros mal formados, API de tareas, reemplazo de documento sin sesión, borrar registro por GET) y las columnas de varios valores del CSV ahora se neutralizan contra fórmulas. Un filtro de fecha inválido o fuera de 1900-2999 se ignora. Sin migraciones ni estáticos.
### LV-592 (2026-12-24)
- Baterías: fecha de la última sincronización y aviso si falló o si AeroLink devolvió una lista vacía; el resumen del trabajo incluye «feed: N». Lleva `.mo`.

### LV-591 (2026-12-24)
- Logs de vuelo: filtro por veredicto en la lista y conteo de vuelos con desviación en la tarjeta del panel, sólo con `geo.view_geoplan`. Una duración o distancia nula ya no rompe el panel. Lleva `.mo`.

### LV-548 (2026-12-24)
- Logs de vuelo: el veredicto de área y altura se guarda con el análisis. Lleva migración; después de desplegar, `analyze_flight_logs --recheck-compliance` completa los anteriores.
### LV-590 (2026-12-24)
- Logs de vuelo: el día del vuelo es el de la hora local del log, no el UTC (tarjeta del panel y filtro de fechas de la lista). Sin migración.
### LV-570 a LV-581 (2026-12-24)
Hallazgos 2 a 13 de la auditoría en navegador. Sin migración; lleva estáticos y `.mo`.
- LV-570: «Atrás» tras filtrar o paginar vuelve a pedir la página (sin caché de historial de htmx): se acababan duplicando listeners y menús.
- LV-571: «Asignar responsable» desde el cuadro cierra el modal (204) en vez de meter la lista dentro; formulario inválido responde 422.
- LV-572: «Requiere atención»: apilada hasta 52rem de tarjeta (a 1366 el nombre medía 61 px; ahora 637).
- LV-573: «Seleccionar todo» se desmarca al paginar o filtrar.
- LV-574: Cierre mensual en el teléfono: las acciones envuelven y «Cargar» ya no queda fuera.
- LV-575: Detalle de solicitud: los selectores «Área de trabajo» y «Objetivo» llevan `form-select`.
- LV-576: Sin desborde a 390 px: barra del calendario, Dato Ejecutivo (la hoja A4 se desplaza en su caja), importación y «Guardar vista».
- LV-577: Contraste del calendario: tinta del evento según su fondo (mínimo 4,5:1; mantenimiento pasa a `#7c3aed`) y botón activo legible en oscuro.
- LV-578: Los iconos del calendario se dibujan con texto: el paquete traía una fuente `data:` que la CSP bloqueaba en cada visita. La CSP no cambia.
- LV-579: El «⇵» de ordenar ya no aparece en las tarjetas del teléfono ni en el selector de columnas.
- LV-580: «Resolver» y «Asignar responsable» abiertos en otra pestaña (y «Corregir estado») se sirven como página completa, no como fragmento sin estilo; tras guardar ahí se vuelve a la lista.
- LV-581: Textos en inglés: títulos del tablero («Tableros», «Nuevo tablero», «Nueva etiqueta»), «Reemplazar …», «Propósito (texto anterior)», «Tipo de estado» y «+N más», «Todo el día» y «sin eventos» del calendario. Sin `verbose_name` nuevo para no crear migración.

### LV-553 (2026-12-24)
- Cabeceras de sección (pendiente de visto bueno): las pantallas de Vuelo, Cumplimiento, Flota y personal, Faenas y movimientos, Informes, Bandeja/Alertas y Administración llevan la superficie del panel con el color de la sección y un dibujo propio, animado una sola vez al cambiar de sección y quieto con movimiento reducido. No van en fichas, formularios ni «Cómo funciona». Solo pantalla; se ocultan sin hueco libre y en el teléfono queda la superficie. Sin migración ni `.mo`; con estáticos.

### LV-554 (2026-12-24)
- Despliegue: `deploy.sh` respalda la base también cuando cambian `pyproject.toml` o `uv.lock` (una dependencia puede traer migraciones). Sin migraciones ni estáticos.
### LV-552 (2026-12-24)
- Panel, cabecera (aprobada por el usuario): superficie topográfica en claro y oscuro (solo pantalla; sin dibujo bajo 1280 px), ruta con tres puntos y retícula, y al entrar un cuadricóptero con estela que enciende cada punto al llegar y se posa en el blanco. Una sola vez, no al filtrar, y quieto con movimiento reducido. Sin migración ni `.mo`; con estáticos.

### LV-551 (2026-12-24)
- Panel, «Próximos 90 días»: fila de totales, icono por tipo y vencidos destacados solo cuando los hay. Sin migración ni `.mo`; lleva estáticos.

### LV-550 (2026-12-24)
- «Entorno hoy» y la sección Entorno: cada fuente (Clima, Centelleo GNSS, Espacio aéreo) tiene su matiz en pantalla; el nivel se sigue leyendo en el borde izquierdo y la etiqueta. Sin migración ni `.mo`; lleva estáticos.

### LV-546 django-axes (2026-12-24)
- django-axes 8.3.1 a 9.1.1. Sin migraciones nuevas; los usuarios más largos que el campo se truncan igual para el bloqueo.
### LV-546 pytest (2026-12-24)
- pytest 9.1.1 a 9.2.0 (solo desarrollo).
### LV-546 ruff (2026-12-24)
- Dependencias de desarrollo: ruff 0.17.0 a 0.17.5, sin reformateo.

### LV-546 (2026-12-24)
- Dependabot: ecosistema `uv` en vez de `pip`, para que actualice `uv.lock`. Sin cambios en la aplicación.

### LV-545 (2026-12-24)
- Despliegue: el rollback sugerido tras una migración trae los comandos completos y en orden (con la ruta del respaldo); el paso 7 despliega el hash planificado aunque `origin/main` haya avanzado. Sin migración ni estáticos.
### LV-547 (2026-12-24)
- Panel: tarjeta nueva «Tiempo de vuelo según logs subidos» (mes en curso; vuelos, horas y km por aeronave y Centro de Costo), solo con permiso de lectura de logs. No cambia informes. Sin migración; lleva estáticos y `.mo`.

### LV-544 (2026-12-24)
- Informe mensual: con la sección del Manual apagada, el alcance de la portada dice «Vigencia de permisos de vuelo» (se respeta el texto editado a mano). Sin migración ni estáticos.

### LV-543 (2026-12-23)
- Pruebas: la impresión a PDF y las sondas de maquetación relanzan una vez un Edge que no termina y lo avisan en el resumen. Sin cambios en la aplicación.

### LV-542 (2026-12-23)
- En español cuatro textos que salían en inglés (adjuntar un documento ya cargado, hora de consulta del clima y borrar una vista guardada). Las pruebas vigilan ahora también `blocktranslate`. Sin migración ni estáticos; lleva `.mo`.

### LV-541 (2026-12-23)
- Documentación: `docs/imagenes-oficiales.md` indica cómo cargar las imágenes de SIGO y SIPA en la VM; corregido un comentario de la navegación.

### LV-540 (2026-12-23)
- Pruebas: la impresión a PDF con Edge espera a que el archivo esté completo y falla de forma explícita si no llega. Sin cambios en la aplicación.

### LV-539 (2026-12-23)
- Despliegue: los `manage.py` de `deploy.sh` corren con `uv run --no-dev`; el paso final compara con el hash planificado, muestra el commit y el resumen trae el hash completo. Sin migración ni estáticos.

### LV-538 (2026-12-23)
- Dato Ejecutivo congelado: el aviso de pantalla sale en español («Informe congelado · Revisión N»). Sin migración ni estáticos; lleva `.mo`. No cambia lo impreso.

### LV-537 ajuste (2026-12-23)
- Panel: el recuadro de centelleo GNSS ya no repite la franja de 24 horas bajo el reloj; la ventana típica sigue escrita. Sin migración; solo plantillas y código.

### LV-537 (2026-12-23)
- «Entorno hoy»: Clima, Centelleo GNSS y Espacio aéreo llevan su símbolo en una chapa (también las pestañas de Entorno) y un instrumento: anemómetro con viento y ráfagas, reloj de 24 horas con la noche y la ventana típica, y regla de distancia a las zonas cercanas. Son hechos, sin veredicto de vuelo. Sin migraciones; con estáticos y traducciones.
### LV-536 (2026-12-23)
- La línea sobre el título muestra el icono y el color de la sección, con una marca fina hasta el borde; los subtítulos de tarjetas llevan un cuadrado y una línea. Requiere JavaScript para la marca de sección y no cambia lo impreso.

### LV-534 (2026-12-23)
- Cada Centro de Costo tiene un color propio y guardado (hasta 20 activos, sin repetir): su píldora se reconoce en listas, fichas, panel y bandeja. Archivar no lo cambia; al reactivar se conserva si sigue libre. Sin casilla libre la píldora es neutra. Sólo pantalla. **Lleva migración** (`registry.0047` y `0048`) y **estáticos** (`tech.css`).
### LV-535 (2026-12-23)
- Menú lateral en modo icono: el rótulo que aparece al apuntar o enfocar ya no queda tapado por el contenido de la página. Sin migración; lleva estáticos.

### LV-533 (2026-12-23)
- Menú lateral: cada grupo es un bloque con fondo y línea propios; el color de su sección aparece en el borde izquierdo y en el icono del título (las filas siguen con un solo color), y el título va en mayúscula inicial.
- Los rótulos largos («Evaluación de conocimientos») pasan a dos líneas en vez de cortarse.
### LV-532 (2026-12-23)
- Panel: «Próximos 90 días» queda justo debajo de «Requiere atención», sin el hueco que abría el alto de «Entorno hoy». «Entorno hoy» usa una sola escala de texto, enlaces sin subrayado fijo, la unidad junto al número de zonas de espacio aéreo y cada zona con su permiso en bloque propio. Sin migración; lleva estáticos y `.mo`.

### LV-531 (2026-12-23)
- Informe mensual aprobado: botón «Emitir revisión N+1» para corregirlo. Pide el motivo (visible en pantalla y en la auditoría, no se imprime), recalcula las cifras hoy con corte al cierre del período y deja un borrador que sigue el flujo normal; la revisión aprobada no cambia hasta que se aprueba la nueva. Las revisiones anteriores siguen visibles e imprimibles (lista de revisiones en el informe, sólo lectura, sin recalcular) y todo informe congelado sin aprobar (también el primero) imprime «BORRADOR · NO EMITIDO»; los aprobados no cambian. El aviso del panel muestra la revisión aprobada aunque haya una corrección abierta, y la paleta de comandos ya no sale al imprimir. Sin migración; **lleva estáticos** (`report-draft.css`, nueva) y `.mo`.

### LV-530 (2026-12-23)
- Etiquetas e identificadores: el número de permiso, el folio DGAC, el centro de costo, la aeronave, la persona y el documento se distinguen por icono y forma (hay nombre para lector de pantalla). Sólo el centro de costo y los estados llevan relleno; permiso, matrícula y documento van con borde e icono; folio DGAC y persona, con icono y texto. Todos los chips y los botones secundarios centran su texto y su borde llega a 3:1 en claro y oscuro. Los códigos no se cortan (se ensancharon columnas). Los estados de las listas llevan icono además de la palabra. Sólo pantalla.
- Listas con filtros: campos, «Filtrar»/«Limpiar» y vistas van en una sola barra (bajan de línea sólo si no caben) y los dos botones quedan lado a lado. El conteo de Movimientos de recursos pasa arriba de la barra.

### LV-529 (2026-12-23)
- Informe mensual, diseño 5 (el de los informes nuevos): la hoja 2 es «Estado al cierre del mes» (veredicto, cifras, barra de centros de costo por estado, qué resolver, recomendaciones de reglas fijas y hallazgos); la sección 2 suma los drones vinculados, a qué matrícula se le pidió cada permiso (y cuáles quedan sin permiso solicitado) y los compromisos del informe anterior; la sección 3 trae una carta Gantt de vigencias; diciembre agrega «Cierre del año 2026»; portada sin fotografía de personas y con el sello de Levantamiento Digital. Los informes ya emitidos no cambian.

### LV-528 (2026-12-23)
- Informe mensual, borradores: un solo panel «Estado del informe» con etapas, acciones, lista de verificación compacta y qué rol sigue, en lugar de las cajas de aviso apiladas; mensajes de vista previa, congelar, aprobar y corregir reescritos; con el mes abierto «Congelar» aparece deshabilitado con la fecha; la pantalla de redacción dice dónde se imprime cada bloque. El documento impreso no cambia. Sin migración; **lleva estáticos** (`report-stages.css`, nueva) y `.mo`.

### LV-527 (2026-12-23)
- Panel: «Requiere atención» en columnas alineadas (la acción ya no se sale de la tarjeta); «Vence hoy»; las faenas sin permiso tienen pestaña propia y se nombran; la tarjeta de permisos dice cuántos vencieron este mes fuera del total. Vuelven los accesos SIGO y SIPA, sobre «Entorno hoy» (una consulta más). Sin migración; **lleva estáticos** (`dashboard.css`) y `.mo`.

### LV-526 (2026-12-23)
- Hojas impresas: la tabla del Manual por centro de costo ya no pierde filas con nombres de faena largos; la ficha de mantención no se corta con textos sin espacios; el reporte de vuelo ordena sus datos en dos columnas, no repite rótulos en el eje, usa la coma decimal y dice «Aeronave» para una sola; la hoja del Manual (diseño 3 y 4) concuerda en número y no escribe «Pendiente de Pendiente». No cambian las plantillas congeladas del diseño 2.

### LV-525 (2026-12-22)
- Informe mensual, diseño 3: «por vencer» y «renovar ya» ya no tocan los drones, «Pendiente» queda dentro de la tabla, los rótulos de la tira de vencimientos no quedan atravesados por las guías y no se imprime «(LV-227)». Sólo CSS (`report-a4-v3.css`): el HTML de lo congelado no cambia, pero **al volver a imprimir un informe de diseño 3 se ve con estas correcciones**.
- Informe mensual, diseño 4 (el de los informes nuevos): las secciones siguen una a otra cuando eso ahorra una hoja (con 20 centros de costo, 10 en vez de 11) y el resumen lista hasta 10 acciones si caben. Los diseños anteriores se dibujan como se emitieron. Sin migración; **lleva estáticos** (`report-a4-v3.css`, `report-a4-v4.css`).

### LV-521 (2026-12-23)
- Hojas de estilo más livianas: se retiraron reglas que otra posterior ya reemplazaba y estilos de ilustraciones que ninguna pantalla usa. Sin cambios visuales. Sin migración; lleva estáticos.
### LV-520 (2026-12-23)
- Accesibilidad: en el teléfono, el menú abierto recibe el foco (también con movimiento reducido) y el encabezado de las listas aparece al recorrerlas con teclado; las casillas de selección dicen qué fila marcan y están en español; en tema oscuro se leen los pasos cumplidos y rechazados del trámite. Sin cambios de rutas, permisos ni informes. Sin migración; lleva estáticos.
### LV-519 (2026-12-23)
- Páginas propias para «sin acceso» (403), «no encontrada» (404) y error del servidor (500), cada una con una salida. Si una lista o un cuadro emergente no carga, el aviso ofrece «Reintentar»; sin permiso se dice tal cual. Sin cambios de rutas ni permisos. Sin migración; lleva estáticos.
### LV-518 (2026-12-23)
- Formularios: al guardar con errores, el resumen de arriba recibe el foco y cada enlace lleva a su campo, también en las casillas de operadores y aeronaves; el cuadro emergente abre con el foco en el primer campo. Ancho de lectura limitado. Sin cambios de rutas ni permisos. Sin migración; lleva estáticos.
### LV-517 (2026-12-23)
- Fichas: los datos aparecen arriba; «Qué falta» y el trámite van a la derecha (en el teléfono, primero). Una sola forma de tabla de datos, sin filas con y sin marco. Sin cambios de rutas, permisos ni informes. Sin migración; lleva estáticos.
### LV-516 (2026-12-22)
- El título de cada pantalla cae en el mismo lugar y con el mismo tamaño (22 px). Sobre él hay una sola línea de orientación con la sección del menú (en las fichas, las migas).
- Menú: Panel, Bandeja y Alertas arriba; luego Vuelo, Cumplimiento, Flota y personal, Faenas y movimientos e Informes; al final «Ayuda y administración», con «Cómo funciona». Sólo se abre el grupo en uso (ya no se recuerda cuáles se abrieron) y los iconos usan un solo color.
- Las cabeceras de fichas, formularios y panel ya no sobresalen de las tarjetas (van sin marco; la de «Cómo funciona» conserva su foto) y el total de registros de las listas queda en la línea del título.
- Barra superior: búsqueda, tema y un menú con el nombre de la persona (idioma, filas compactas, contraseña y salida). En el teléfono, una sola fila.
- Sin cambios de rutas, permisos ni informes emitidos (sus hojas no cambian; las pruebas de informes congelados comparan ahora sólo lo que se imprime). Sin migración; lleva estáticos.

### LV-515 (2026-12-22)
- Aeronaves, operadores, vuelos, logs de vuelo, alertas y mantenciones usan la tabla compacta de `LV-512`: total y filtros quitables en la línea del título, los filtros menos usados en «Más filtros», y en móvil «Ver más». Los informes no cambian. Sin migración; lleva estáticos.
### LV-524 (2026-12-22)
- Informes, hoja para entregar: el estado documental, el catastro y el Dato Ejecutivo abren con la conclusión, las cifras y «qué hay que resolver», y cada centro de costo muestra sus **drones vinculados** (aeronaves activas, no dadas de baja, con ese centro de costo). Excel y CSV del catastro suman la hoja «Por faena». El Dato Ejecutivo congelado antes se dibuja como se emitió. Sin migración; **lleva estáticos** (`report-brief.css`) y `.mo`.

### LV-512 (2026-12-22)
- Permisos de vuelo: encabezado de una línea con total, pendientes y filtros quitables; filtros, vistas y columnas en una fila; filas de 48 px con «+N» para operadores y aeronaves; en móvil, tarjeta con «Ver más». Sin migración; lleva estáticos.
- Corrección: la paginación de las listas conserva los filtros (antes los enlaces salían sin ellos).
### LV-522 (2026-12-22)
- Panel principal nuevo: indicadores con barra por estado, «Requiere atención» en una sola lista con filtro, «Entorno hoy» compacto, línea de «Próximos 90 días» (tabla accesible) y bienvenida al final; SIGO y SIPA salen del panel (están en el menú). Sin migración; lleva estáticos.
- Ajustes: el tramo «al día» y las marcas de 31 a 90 días van en verde; lo vencido se rotula «Vencido» (filtro «Vencidos»); las mantenciones con fecha a 30 días o atrasadas son filas propias (no las corta el tope); el aviso «y N más» cuenta también los vencimientos que no caben; la columna de nombres de la tabla de 90 días ya no parte palabras a 390 px.
### LV-510 (2026-12-22)
- Tipografía de pantalla: IBM Plex Sans (400/500/600, latino, OFL 1.1) en lugar de Archivo y JetBrains Mono; sin versalitas ni mayúsculas forzadas en tablas y estados; glifo de orden a 12 px. No cambian los informes, los PDF ni la marca. Sin migración; lleva estáticos.
### LV-511 (2026-12-22)
- Capas del tema oscuro más separadas (tarjeta/fondo 1,20:1, control/tarjeta 1,22:1) y claro con fondo y línea nuevos; `--ac-primary` claro `#077a73`. Prueba de contrastes en `test_lv511_dark_layers.py`. Sin migración; lleva estáticos.
### LV-514 (2026-12-22)
- Textos: la opción vacía de los desplegables dice «- Seleccione una opción -» en español (antes salía en inglés) y el botón de la bandeja y de las zonas del espacio aéreo dice «Abrir» en vez de «Abierta». `django.po` vuelve a pasar `msgfmt` (una línea `#~` suelta). Sin migración ni estáticos.
### LV-513 (2026-12-22)
- Volver de una ficha a su lista conserva filtro, orden y página: la miga y los botones «Volver a la lista» de las fichas llevan a la lista con la consulta que tenía en esa pestaña (`static/js/list-return.js`, `sessionStorage`). El menú lateral sigue llevando a la lista limpia; sin JS o con el almacenamiento bloqueado, también. Sin migración; lleva estáticos.
### LV-523 (2026-12-22)
- Informes (correcciones R1 a R8): tablas del PDF que no se salen de la hoja; «por vencer en 30 días» con una sola definición (suma de los tres tramos) y tramos rotulados 0–7, 8–15 y 16–30 d; el PDF sin apóstrofo de fórmula; impresión del navegador siempre clara y como tabla; Excel con números y fechas reales (textos siempre neutralizados); catastro en PDF sin hoja casi vacía; Word con membrete y número de página; fechas DD-MM-AAAA y coma decimal en PDF y Word. Cambia la frase de resumen («documentos están al día»). Sin migración ni estáticos nuevos (sí cambian `app.css` e `identity.css`: `collectstatic`).
### LV-498 (2026-12-22)
- Configuración de IA: `.claude/settings.json` fija los alias `opus` y `sonnet` a 5.6. Sin migración ni estáticos.
### LV-505 (2026-12-22)
- Las 16 ilustraciones de estilo caricatura se redibujan como dibujos técnicos de línea (mismos nombres y viewBox, sin animaciones); `maintenance` muestra mantenimiento de un dron y `team` siluetas sin rostro. Sin migración; lleva estáticos.

### LV-501 (2026-12-22)
- CI y gate local: `pip-audit` ignora temporalmente solo CVE-2026-137940 (`pillow` 13.0.0, sin corrección publicada). Autorizado por el usuario; se retira al haber versión nueva.
### Changed

### LV-509 (2026-12-22)
- Alertas: botón «Preparar aviso» por fila y para las marcadas. Arma un aviso formal (asunto, saludo, situación, acción requerida y firma) para copiar y pegar en Outlook, con formato o sólo texto; la aplicación no envía correo ni genera PDF. Sin migración; **lleva estáticos** (`collectstatic`) y `.mo`.
### Security

- `pypdf` 6.21.4 → 7.4.2 (CVE-2026-150312) y `sqlparse` 0.6.0 → 0.6.1 (CVE-2026-112307). Requiere `uv sync` al desplegar.

### LV-505 (2026-12-22)
- Las 16 ilustraciones de estilo caricatura se redibujan como dibujos técnicos de línea (mismos nombres y viewBox, sin animaciones); `maintenance` muestra mantenimiento de un dron y `team` siluetas sin rostro. Sin migración; lleva estáticos.

### Changed

- **Listas de Flota y Permisos más legibles (LV-504).** Matrícula, serie y folio en placa monoespaciada, cabecera de la tabla fija en pantallas desde 1366 px y la insignia del seguro parte dentro de su celda en vez de invadir la vecina. Sólo estilo (`static/css/lists.css`): sin cambios de datos, filtros ni permisos. Sin migración, lleva estáticos.

- **Panel: cabecera topográfica (LV-507).** El dibujo de la cabecera pasa del plano técnico a curvas de nivel y una ruta corta, que se traza una sola vez al entrar (no al cambiar el filtro ni con movimiento reducido) y no invade el título ni el botón; bajo 768 px sigue oculto. Solo el panel. Sin migración, **lleva estáticos**.
- **Panel: lo que pide atención queda arriba (LV-503, AC-02 y AC-03).** Solo estilo y orden, sin funciones, consultas ni permisos nuevos. Orden: cabecera compacta, fila con el filtro de centro de costo y los enlaces SIGO/SIPA (sin banner; el propósito se sigue anunciando al lector de pantalla), «Requiere atención», ayuda «¿Recién llega?» en una línea, «Entorno hoy» y el resto. El centro elegido se escribe entero bajo el selector, que recorta los nombres largos. Hoja propia `static/css/dashboard.css`. En el demo a 1366x768 la primera excepción pasa de y=790 px a y=323 px. Sin migración, **lleva estáticos**.
- **Iconos del menú lateral (LV-508).** Ocho iconos redibujados (evaluación, documentos de la empresa, documentos, logs de vuelo, informe mensual, registros, catastro y movimientos) y un icono por grupo en su cabecera, visible también con el menú contraído; algunos usan un segundo tono del color de su sección y la página actual lleva un relieve suave. No cambia el orden, los destinos ni los permisos.

- **Pantalla de acceso con foto del dron (LV-502).** El panel de escritorio (desde 992 px) muestra la marca y una foto generada con IA (ilustrativa), sin el titular ni los tres puntos, con el pie «Levantamiento aéreo · Operaciones en terreno» sobre una franja oscura; se retiran la ilustración del dron, el dibujo animado de la ruta y la foto `atacama-andes`. En la tarjeta, la firma de Levantamiento Digital (identidad v2) reemplaza al logo J.E.J. sólo en esta pantalla. El botón de ingreso pasa a turquesa con texto azul marino. El formulario no cambia. Sin migración; lleva estáticos.
- **La montaña va sin recuadro en pantalla (LV-506).** Barra superior, acceso y bloqueo usan sólo el trazo (turquesa sobre fondo oscuro, verde azulado sobre claro); el ícono de pestaña y la aplicación instalable conservan el recuadro. En el acceso, desde 992 px la tarjeta ya no repite la marca del panel. Sin migración; lleva estáticos.
- **Nueva marca de producto «Cordillera» (LV-497).** El ícono de AeroControl (barra superior, acceso, bloqueo, pestaña, aplicación instalable, instantáneas de informes y README) pasa a una línea de montaña turquesa sobre fondo azul noche, cuadrada. Sin migración; lleva estáticos (`collectstatic` al desplegar). No se verificó la similitud con marcas de terceros.

### Added

- **Gobernanza de imágenes generadas con IA (LV-495).** `tools/imagery/derive_photos.py` y `recipes.json` derivan las fotos web desde originales guardados fuera del repo (verifica SHA-256, recorta, reduce sin ampliar, WebP sin metadatos, imprime peso y luminancia p99,5); `static/img/photos/LICENSES.md` suma la tabla «Imágenes generadas con IA» y sus reglas; `apps/core/test_ai_imagery.py` vigila fila completa, receta, atributos de `<img>` y que ninguna foto llegue a informes, correos, mapas ni evidencia. Aún no se agrega ninguna imagen. Sin migración; sin estáticos nuevos.
### Added

- **Gobernanza de imágenes generadas con IA (LV-495).** `tools/imagery/derive_photos.py` y `recipes.json` derivan las fotos web desde originales guardados fuera del repo (verifica SHA-256, recorta, reduce sin ampliar, WebP sin metadatos, imprime peso y luminancia p99,5); `static/img/photos/LICENSES.md` suma la tabla «Imágenes generadas con IA» y sus reglas; `apps/core/test_ai_imagery.py` vigila fila completa, receta, atributos de `<img>` y que ninguna foto llegue a informes, correos, mapas ni evidencia. Aún no se agrega ninguna imagen. Sin migración; sin estáticos nuevos.
### LV-498 (2026-12-22)
- Configuración de IA: `.claude/settings.json` fija los alias `opus` y `sonnet` a 5.6. Sin migración ni estáticos.
### LV-501 (2026-12-22)
- CI y gate local: `pip-audit` ignora temporalmente solo CVE-2026-137940 (`pillow` 13.0.0, sin corrección publicada). Autorizado por el usuario; se retira al haber versión nueva.

### Changed

- **Panel: cabecera topográfica (LV-507).** El dibujo de la cabecera pasa del plano técnico a curvas de nivel y una ruta corta, que se traza una sola vez al entrar (no al cambiar el filtro ni con movimiento reducido) y no invade el título ni el botón; bajo 768 px sigue oculto. Solo el panel. Sin migración, **lleva estáticos**.
- **Panel: lo que pide atención queda arriba (LV-503, AC-02 y AC-03).** Solo estilo y orden, sin funciones, consultas ni permisos nuevos. Orden: cabecera compacta, fila con el filtro de centro de costo y los enlaces SIGO/SIPA (sin banner; el propósito se sigue anunciando al lector de pantalla), «Requiere atención», ayuda «¿Recién llega?» en una línea, «Entorno hoy» y el resto. El centro elegido se escribe entero bajo el selector, que recorta los nombres largos. Hoja propia `static/css/dashboard.css`. En el demo a 1366x768 la primera excepción pasa de y=790 px a y=323 px. Sin migración, **lleva estáticos**.
- **Listas de Flota y Permisos más legibles (LV-504).** Matrícula, serie y folio en placa monoespaciada, cabecera de la tabla fija en pantallas desde 1366 px y la insignia del seguro parte dentro de su celda en vez de invadir la vecina. Sólo estilo (`static/css/lists.css`): sin cambios de datos, filtros ni permisos. Sin migración, lleva estáticos.

- **Vigencia del espacio aéreo: «sin cambios» ya no se ve como «vencida» (LV-494).** `import_airspace_zones` deja un `JobRun` por corrida y el panel de Entorno mide la antigüedad desde la última comprobación de la fuente, no desde el último cambio: dice «sin cambios desde DD-MM · comprobada DD-MM», y «no se pudo comprobar la fuente» si la última corrida falló. El comando entra a los trabajos vigilados (36 h provisorias, por confirmar). Sin migración ni estáticos; lleva `.mo`. El timer diario en `p340` (`import_airspace_zones --url …`) lo crea el usuario.
- **Tipografía con tamaño mínimo en pantalla (LV-500).** Nuevo token `--id-fs-xs` (0,75 rem = 12 px): suben a él todos los `font-size` tecleados en `rem`/`px` por debajo de ese mínimo en `app.css` e `identity.css` (fuera de impresión), incluido el texto decorativo de las ilustraciones SVG; `--fs-xs` pasa de 0,72 a 0,75 rem. Cajas ajustadas: subtítulo de marca (menos espaciado entre letras), insignia del menú plegado (18 px) y columnas por hora del Tiempo (38 px). Las tablas usan cifras tabulares y las pilas monoespaciadas sueltas usan `--id-mono` (JetBrains Mono, solo peso 400: las etiquetas `.id-chip` y el código de `.air-row-code` dejan la negrita). Sin fuentes nuevas ni migración; **lleva estáticos**.
- **Seguimiento único del rediseño y su control (LV-499).** `docs/rediseno/seguimiento.csv` pasa a ser la fuente de verdad de las acciones AC-01 a AC-20, con `docs/rediseno/LEEME.md` y `python tools/kit/tracking_check.py` para detectar filas incoherentes con `MASTER_PLAN.md` o con `origin/main`. Sin migración ni estáticos.
- **Nueva marca de producto «Cordillera» (LV-497).** El ícono de AeroControl (barra superior, acceso, bloqueo, pestaña, aplicación instalable, instantáneas de informes y README) pasa a una línea de montaña turquesa sobre fondo azul noche, cuadrada. Sin migración; lleva estáticos (`collectstatic` al desplegar). No se verificó la similitud con marcas de terceros.
- **Configuración de IA: política de modelos a Opus 5.6 y Sonnet 5.6 (LV-496).** `CLAUDE.md` y `AGENTS.md` actualizan los modelos y aclaran que se usan alias (`opus`/`sonnet`/`opusplan`) que resuelven a la versión vigente del entorno, de modo que un cambio de versión solo toca ese texto. Sin migración ni estáticos; no requiere despliegue.
- **Configuración de IA: un solo vocabulario de agentes (LV-492).** Los agentes del repo pasan a los nombres de la política global: `planner`→`architect`, `developer`→`implementer`; `reviewer` se conserva (revisa sin modificar archivos) y `explorer` (Haiku, solo lectura) es global, no se duplica. Haiku se autoriza solo como `explorer`, nunca para implementar, revisar ni decidir. Se actualizan `CLAUDE.md`, `AGENTS.md`, `orquestar`, `pendientes-github` y `auditor-remediacion`; las entradas LV-484…LV-491 conservan los nombres viejos como registro.
- **Vigencia del espacio aéreo: «sin cambios» ya no se ve como «vencida» (LV-494).** `import_airspace_zones` deja un `JobRun` por corrida y el panel de Entorno mide la antigüedad desde la última comprobación de la fuente, no desde el último cambio: dice «sin cambios desde DD-MM · comprobada DD-MM», y «no se pudo comprobar la fuente» si la última corrida falló. El comando entra a los trabajos vigilados (36 h provisorias, por confirmar). Sin migración ni estáticos; lleva `.mo`. El timer diario en `p340` (`import_airspace_zones --url …`) lo crea el usuario.
- **Configuración de IA: `AGENTS.md` y `CLAUDE.md` compactos (LV-491).** `AGENTS.md` pasa de 215 a 111 líneas (≈ 14 970 caracteres): el gate se corrige para coincidir con `scripts/verify.ps1` (privacy scan, shellcheck y *staging preflight*) y recoge la decisión de correr en local solo las pruebas del área más `ruff`, dejando el gate completo al CI; Git, privacidad, stack y comandos se fusionan sin repetirse; se corrige la cita rota a `test_lv200_step2_the_file_is_reused` y la nota del `deny` de `Read` (no impide leer `.env` desde la shell). `CLAUDE.md` queda en 23 líneas, con la política de modelos vigente (Opus planifica, Sonnet ejecuta y revisa, Haiku sin rol), comandos, arquitectura clave y la tabla de skills y agentes. Se conservan todas las reglas no negociables y el índice de las 39 lecciones. Sin cambios de código de aplicación.
- **Configuración de IA: reglas por ruta (LV-490).** Las 39 «Lecciones operativas» de `AGENTS.md` se reubican sin cambios: 24 en `.claude/rules/{i18n,tests,modelos-migraciones,vistas-formularios,frontend}.md` (con `paths:`, cargan al tocar archivos del área) y 15 de despliegue y proceso en `.claude/skills/aerocontrol/lecciones.md`. `AGENTS.md` conserva un índice de una línea por lección y una regla corta por cada lección de proceso; `.gitignore` suma `!.claude/rules/`; `aerocontrol/SKILL.md` apunta a las nuevas ubicaciones. Sin migración ni estáticos.
- **Herramientas de integración de ramas más seguras (LV-488).** Los scripts de `terminar-bloques` ya no fusionan un PR si la puesta al día de la rama se detuvo por una guardia (reversión o fila fantasma), no fallan al reabrir una rama con PR existente, verifican que lo empujado coincide con `HEAD`, muestran qué pruebas fallaron en el CI, detienen el proceso si el catálogo de traducciones queda con entradas duplicadas y permiten esperar a que otra rama llegue a `main` (con tope de tiempo). Las skills de flujo unifican la regla del gate local. Solo afecta al trabajo de desarrollo; no cambia la aplicación.
- **Skills de diseño vendorizadas sin disparo automático (LV-487).** `bencium-controlled-ux-designer` y `ui-ux-pro-max` pasan a `disable-model-invocation: true` con una `description` acotada al diseño visual/UX explícito de una pantalla (vía `diseno-ui`), para que no se activen en cada cambio de plantilla ni pidan decisiones de diseño a mitad de `/terminar-bloques`. Solo frontmatter y una nota «Adaptación local»; la adaptación queda registrada en `.claude/skills/VENDOR.md`. Sin migración.
- **El gate y el CI verifican el `.mo` versionado (LV-486).** Antes recompilaban `django.mo` antes de las pruebas y nunca miraban el que llega a producción; el nuevo paso `scripts/check_mo_fresh.py` falla si el `.mo` de git no corresponde a su `.po`, con el mismo paso en `scripts/verify.ps1` y `.github/workflows/ci.yml`. Sin migración.
- **Política de modelos en las skills (LV-485).** `orquestar`, `pendientes-github`, `diseno-ui` y `AGENTS.md` dicen que Opus solo planifica (solo lectura, `planner`), Sonnet implementa, prueba, revisa, publica y fusiona, y que Haiku deja de ser un rol asignado. Sin migración.

- **Configuración de IA: modelos y agentes (LV-484).** `.claude/settings.json` fija el modelo `opusplan` y el esfuerzo `medium` (permisos sin cambios). Nuevos agentes `planner` (Opus, sólo lectura), `developer` (Sonnet, sin subagentes) y `reviewer` (Sonnet); `auditor-remediacion` queda en solo lectura y deja la revisión de PR a `reviewer`. Sin cambios de código de aplicación.
- **Configuración de IA: permisos del proyecto (LV-489).** `.claude/settings.json` añade `deny` para `git push` destructivo (`--force`, `-f`, `+refspec`, `-q`, `--no-verify`, a `main`) y para leer `.env` en cualquier carpeta, `media/`, `backups/` y `logs/`; `ask` para borrar ramas remotas, `ssh`, `scp` y editar los archivos de despliegue; y `allow` para lecturas y comprobaciones de rutina. Cada regla de `Bash(...)` va también como `PowerShell(...)`. Los permisos previos, `model` y `effortLevel` no cambian. Sin hooks (van aparte).
- **Búsqueda global de documentos (LV-483).** Cada resultado de documento abre su ficha en vez de la lista sin filtrar, y la búsqueda encuentra documentos también por el nombre y el código de referencia de su tipo y por su sujeto (matrícula, faena, operador), con los mismos permisos y aislamiento por empresa. Sin migración.
- **Ficha de la faena: sección de documentos compartida y tipos sugeridos (LV-481).** La pestaña «Documentos» usa la misma sección que las demás fichas (menú «Subir…» por tipo, «Subir varios», emisión, vencimiento y «Ver»), y el menú de una faena ofrece «Informe de incidente», «Investigación de incidente», «Registro único de misión», «Carta del mandante», «Solicitud de vuelo presentada» y «Archivo de registro de vuelo». Subir un informe de incidente llega al formulario con el tipo y la faena puestos en tres clics. Sin migración.
- **Carga de documentos: formulario más claro (LV-482).** La ayuda de «Fecha de emisión» ya no habla de permisos de vuelo fuera de ellos: dice que es la fecha escrita en el documento, no la del hecho; el error de fecha faltante nombra el tipo que la exige; el tipo de entidad se ordena por su rótulo y los registros por código. Se agrega, sin conectarla aún, la función `suggest_document_type` (tipo sugerido por nombre de archivo).
- **Informe mensual (diseño 3): el plan de normalización pasa al «Anexo B» y se retira desde enero de 2027 (LV-478).** El plan deja de ser la sección 4 y se imprime como último anexo, después del registro permiso a permiso (Anexo A); las secciones se renumeran (los incidentes son la 4, o la 5 con la sección del Manual, que pasa a ser la 4) y el «Página N de M» se recalcula. Desde los períodos posteriores a `REPORT_PLAN_ANNEX_UNTIL` (`2026-12`) el anexo no se imprime, así que en enero de 2027 no sale una hoja de «plan concluido»; subir esa fecha lo repone. Sólo el diseño 3 y sólo desde el período 2026-12 (`REPORT_PLAN_ANNEX_FROM`): el informe de noviembre, ya emitido, y los de diseños anteriores se dibujan como se emitieron. Sin migración.
- **Informe mensual (diseño 3): arreglos de la auditoría independiente (LV-477).** El equipo y el piloto de un incidente se juzgan contra los permisos vigentes el día del hecho; la tarjeta de incidentes separa los abiertos del período de los de meses anteriores; una faena con permiso y sin drones tiene su acción en «Qué hay que resolver»; las sumas de «pueden operar» se comparan contra las faenas que la hoja dibuja; el aviso de privacidad cubre título y lugar del incidente y la tarjeta ya no imprime el texto libre del equipo externo; la comparación entre dos informes del diseño 3 ve faenas, drones, fechas y notas; el mes anterior es el aprobado, no un borrador; y varios detalles de redacción (seguro vencido, año en fechas de otro año, «…» al recortar un hallazgo). Sin migración.
- **Informe mensual (diseño 3): letra mínima de 11,3 px, fechas que no se parten y «continúa en la página siguiente» (LV-475).** Ninguna letra impresa del diseño 3 baja de 11,3 px: la portada, el encabezado, el pie y la hoja del plan, que venían del CSS de los informes congelados con 8 a 10,5 px, suben sólo para el diseño 3 (portada propia en `v3/`; v1, v2 y sus snapshots no cambian y no hay que regenerar informes). Las fechas no se parten entre renglones; una tabla que se parte entre hojas lo dice al pie («Continúa en la página siguiente»); en el anexo la nota del ○ sólo sale si la hoja trae una faena sin operación y cada permiso lleva su estado (símbolo y palabra); y la acción de cada fila del resumen cabe en dos renglones (de 34 a 68 caracteres) en vez de cortarse en «En proceso DAN 151…». Guardián en Edge sin cabeza que mide el tamaño calculado de cada texto, las fechas partidas y el desborde de cada hoja.
- **Alertas críticas e informativas (LV-479).** Las alertas llevan un nivel: sólo cuentan en el rojo de la barra lateral, en la bandeja, en la tarjeta del panel y en la métrica del centro de administración las **críticas** (permiso de vuelo vencido o por vencer en 30 días sin otro permiso vigente que cubra la faena; seguro JAC vencido o por vencer de una aeronave operativa o nombrada en un permiso). Todo lo demás (cartas del mandante y demás documentos, habilitaciones, credenciales, mantenciones, el aviso de 45 días cuando ya existe el de 30) pasa a **informativo**: se sigue generando y se ve con «Informativas (N)» en la lista de alertas, que ahora abre en «Críticas». El nivel se recalcula cada noche. **Con migración** (`compliance.0034_lv479_alert_level`): al desplegar, `migrate` y luego `generate_alerts` para afinar el nivel de las abiertas; sin estáticos nuevos.
- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Informe mensual (diseño 3): resumen ejecutivo en pirámide invertida y nota de la faena (LV-474).** La hoja 2 se lee de arriba abajo: veredicto en una línea, cuatro cifras (con el mes anterior sólo si ese informe también las trae), «Qué hay que resolver», «Qué cambió», hallazgos y «Cómo leer este informe» (las definiciones, una sola vez). Los hallazgos van recortados (título ≤ 80, texto ≤ 180, máximo 5) para que la hoja no desborde nunca; el formulario de narrativa lo dice con un contador «N/180» y un tope de cinco. La nota del Centro de Costo se imprime en el informe (sección 2 y «Qué hay que resolver»), con un aviso previo a emitir para revisar que no nombre personas.
- **Informe: «Habilitación por Centro de Costo» ya se dibuja (LV-473, PR3 a PR5).** Los informes nuevos (`meta.layout = 3`) traen la sección 2 con el veredicto «¿puede volar hoy?» por faena, hasta cuándo está habilitada (mini barra de 0 a 90 días), el estado final de cada dron, la lista «Qué hay que resolver · responsable» (por rol, nunca por nombre) y la matriz dron × folio de las faenas con más de un permiso; la hoja 2 suma «Faenas que pueden volar hoy k de n» y quita «Lo próximo que vence» y la fila repetida de Dotación; la sección 3 queda con los vencimientos y trámites, y «Incidentes» sin la flota. Hojas medidas en Edge (caso real: tabla en una hoja y acciones con matriz en la siguiente). Los informes ya emitidos no cambian ni un byte (plantillas v2, CSS v2 y snapshots vigilados por huella). Al desplegar: `collectstatic` (CSS nuevo `report-a4-v3.css`).
- **Informe: datos y lógica del rediseño «Habilitación por Centro de Costo» (LV-472, PR1 y PR2).** `meta.layout` pasa a 3 en los informes nuevos, con llaves nuevas por dron (`named_in`, `named_until`, `named_elsewhere`) y por faena (`enabled_until`, `permit_matrix`), invariantes I14 e I15 y las funciones puras `habilitation_rows` y `action_rows` (veredicto por faena y lista «Qué hay que resolver · responsable» con roles, no personas). Todavía no se dibuja: los informes nuevos siguen con el diseño 2 hasta las plantillas del diseño 3; los congelados no cambian.
- **Informe v2: la tarjeta del incidente no afirma plazos del Manual que no existen (LV-471).** Revisión de concordancia: el Manual sólo pide aviso inmediato y registro en REG-016; los rótulos pasan a «Informe escrito (plazo interno 24 h)», «Análisis (plazo interno 5 días)», «fuera del plazo interno», «Aviso inmediato: sin registro en la aplicación» y «Descripción». Sólo presentación: los informes congelados se dibujan igual.
- **Informe v2: «puede operar» se dice igual en la sección 3, la 5.1 y el resumen (LV-470).** Pedido de jefatura: «debe ser más claro los CC que están con los permisos y los equipos: la cantidad que tienen y con cuáles están operando». Una sola definición: *operativo* = seguro al día, fuera de servicio técnico y sin daño; *puede operar* = operativo y nombrado en un permiso vigente de su Centro de Costo. La columna de la 3 pasa a «Pueden operar» («1 de 3 drones», «Sin drones»); la cabecera de cada faena en la 5.1 dice «M drones · K pueden operar» y cada pastilla muestra su estado final (puede operar / operativo sin permiso vigente que lo nombre / no operativo con su motivo), con la definición fija bajo el título; el resumen de la página 2 dice «Drones que pueden operar K de N». Nuevo invariante I13 que cruza las tres cuentas. Los informes ya emitidos no cambian.
- **El certificado de inscripción ya no bloquea y el informe solo cuenta seguro, servicio técnico y daño (LV-468).** Tras desplegar LV-462, 9 de 13 drones salían «no operativos» en el informe de noviembre y «¿Puedo volar?» los bloqueaba solo por la falta del certificado ircraft-registration, que casi ninguna aeronave tiene cargado. Nuevo interruptor ENFORCE_AIRCRAFT_REGISTRATION (apagado por defecto; ver docs/compliance-setup.md): apagado, la falta pasa a aviso en «¿Puedo volar?» y en el asistente. Además, por decisión del usuario, en el informe un dron es «no operativo» solo por seguro vencido o sin fecha, servicio técnico o daño; ya no por inscripción, permiso, documentos vencidos, nivel de mantención ni falta de faena (la hoja 2 dice «N no operativos» y la leyenda de 5.1 se simplifica). «¿Puedo volar?» y la tarjeta «Drones × permisos» no cambian. Los informes ya emitidos no cambian. Sin migración.
- **Nuevo tipo de documento «Informe de incidente» (LV-469).** El reporte del hecho (preliminar, con antecedentes, secuencia, declaración y consecuencias) ya no se sube como «Investigación de incidente»: tiene su propio tipo (`incident-report`, operacional, sin vencimiento), que el selector ofrece justo antes de la investigación. La descripción de la investigación se aclara («Análisis formal de causas y acciones de un incidente (investigación posterior al informe)»); su código y nombre no cambian. Migración de datos `compliance/0033` (idempotente, reversible), sin estáticos.
- **Informe mensual: la sección 5 (Manual, Act. 19) queda fuera hasta que se carguen sus registros (LV-467).** Interruptor `REPORT_MANUAL_SECTION_ENABLED` (apagado por defecto; se enciende en `/etc/aerocontrol.env` y reiniciando). Apagado, el informe no dibuja la sección ni cuenta sus pendientes, la hoja de flota e incidentes pasa a ser la sección 5 (6 con el Manual) y la portada declara la sección «en preparación». Los informes ya emitidos no cambian.
- **Informe mensual de noviembre: tres ajustes de la revisión de Opus (LV-466).** Una póliza vencida ya no cuenta dos veces (un solo motivo «seguro vencido»); la columna de la cobertura se llama «Operativos con permiso», que es lo que cuenta; y el estado del incidente se reconstruye **al corte** con `closed_at` (uno cerrado en diciembre sigue abierto en el informe de noviembre, también en «incidentes abiertos»). Los informes ya emitidos no cambian.
- **Informe mensual v2: flota al corte e incidentes, dibujados (LV-464).** Sección 6 nueva «Flota al corte e incidentes» (después del Manual, antes del anexo): pastillas de cada dron por faena (símbolo + matrícula + palabra), tabla de equipos no operativos con «†» para lo que no guarda historial y tarjeta del incidente sin nombres de personas; la cobertura suma la columna «Drones con permiso» «a de n»; el resumen de la hoja 2 suma la línea de drones no operativos, la del incidente ampliada, dos filas en «Dotación al corte» y un semáforo; el pie dice «Corte · emitido» cuando el payload trae `meta.built_on`. Solo se dibuja si las llaves de LV-463 existen: los informes congelados salen idénticos. Alturas medidas en el navegador (`V2_FLEET_*`, `V2_GROUNDED_*`). Lleva `collectstatic` (`report-a4-v2.css`).
- **Informe mensual: flota al corte e incidentes en el payload (LV-463).** El informe de noviembre, armado el 01-12 con corte 30-11, recoge ahora el estado de cada aeronave **al corte** con la definición única de «no operativo» (LV-462): `fleet_status`, tres indicadores de flota, dos de incidentes (con daño y con lesiones), las columnas de drones por faena y el registro de incidentes por fecha del hecho (un incidente cargado en diciembre con fecha de noviembre entra en noviembre), con el estado de inscripción del equipo y del piloto, los plazos y los registrados tarde, sin nombres de personas. Lo que la aplicación no guarda con historial (estado de la aeronave, faena, seguro sin póliza al corte) se marca como estado a la fecha de emisión (`meta.built_on`). Los informes ya emitidos no cambian: las llaves nuevas sólo existen en los payloads nuevos. Nuevos controles I11 e I12 y avisos previos a emitir (datos pendientes; incidente registrado después de congelar la revisión).
- **LV-461.** La no conformidad de origen «Incidente o accidente» registra hora, lugar, lesiones, daños, aeronave y piloto (de la flota o externos, como texto) y fecha del informe escrito; ficha, alta y edición los muestran. Migración `compliance.0032`.
- **«¿Puedo volar?» bloquea también por mantención vencida y por falta de inscripción (LV-462).** Una sola lista de motivos de «no operativo» (`apps/operations/grounding.py`) que usan la pantalla y el asistente y usará el informe: además de lo de siempre, bloquea una aeronave con un nivel de mantención vencido (Anexo F) o sin el certificado de inscripción cargado (solo si ese tipo de documento existe). Cada motivo lleva desde cuándo y si se midió al corte o con el dato de hoy.
- **Ficha de la faena: tarjeta «Drones × permisos» (LV-465).** Muestra cuántos drones de la faena están operativos con un permiso vigente, cuántos solo tienen uno en trámite o por iniciar, y los que no pueden operar con su motivo (los mismos códigos y textos que «¿Puedo volar?» y el informe), cada matrícula enlazada a su ficha. Visible con permiso de lectura de permisos de vuelo y de asignaciones de aeronaves. Sin migración.
- **Cargar certificado de mantención (LV-460).** Desde la lista de mantenciones o la ficha de la aeronave se suben el certificado y/o el informe técnico del taller (Heliboss, DJI ASC); la app lee la serie, el NUI, la fecha de emisión, las horas y el intervalo, encuentra la aeronave por su serie, y al confirmar cierra la mantención abierta (la aeronave vuelve a base) o registra una ya completada, con los PDF como documentos de la aeronave. El mismo certificado dos veces no duplica nada; el nivel del programa sólo se propone y se pide confirmarlo.
- **Informe mensual: los trámites cuadran con la app (LV-459).** Una solicitud con fechas pedidas futuras, una aprobada después del corte, una rechazada o cerrada después y una solicitud SIGO presentada ya no desaparecen del informe; el aprobado que empieza después del corte tiene bloque propio («Aprobado, inicia dd-mm-aaaa») y no habilita; la cobertura distingue «Sin habilitación» de «En trámite» y dice «Renovación en trámite» cuando la renovación ya está pedida; el Total «En trámite» suma lo que se ve; las misiones son de la faena del permiso; «X de N revisados en 24 h» y mantenciones acotadas a la flota y al corte anticipado. Reglas en `apps/reporting/MAPPING.md`.
- **La regla de inactividad de 6 meses del Manual Act. 19 (B7, `LV-458`, `codex/act19-inactividad`) llega apagada.** Con `INACTIVITY_RULE_ENABLED=True`, «¿Puedo volar?» bloquea al operador que lleva más de 6 meses sin volar (según la bitácora digital) hasta que apruebe el cuestionario anual del modelo que va a operar, y a quien lleva más de 2 años hasta repetir el examen general y el de limitaciones; con el repaso por vencer (30 días) avisa, y sin vuelos en la bitácora sólo avisa. La ficha del operador muestra el último vuelo y la fecha límite del repaso. Apagada (por defecto) no cambia nada; encenderla requiere el banco REG-019 cargado y la bitácora usada por persona. Sin migración ni estáticos.
- **La ficha de la aeronave encuadra la foto oficial en un marco 4:3 fijo** (`contain`, sin recortar) igual para foto y silueta, con el crédito pegado bajo la imagen y el botón de cambiarla fuera de los datos; los datos quedan alineados arriba en rejilla. Al cargar la imagen se pueden reutilizar las de otros modelos de la empresa («Usar esta imagen», sin copiar el archivo), los rótulos de la ficha están traducidos y las horas sin vuelos muestran «0 h» (`LV-457`, `codex/aeronave-imagen-encuadre`). Con migración `registry.0046` (sólo rótulos) y estáticos.
- **El informe mensual cierra los dos huecos de la sección 5 del Manual (`LV-456`, `codex/informe-niveles-evaluaciones`).** Mantención por niveles: aeronaves con algún nivel vencido o próximo al corte, y el detalle por nivel (básica, media, avanzada), con «Pendiente» si ninguna aeronave tiene un nivel con dato; las horas son las registradas al construir el informe. Evaluaciones: con algún intento de un tipo de la Act. 19 en el padrón, la hoja pasa del formato previo a una línea por tipo (examen general, limitaciones y emergencias, cuestionario anual). Los informes anteriores no cambian. Sin migración ni estáticos.
- **Los operadores también se acotan por centro de costo en el permiso (`LV-455`).** Un operador es de una faena por su ficha, por ser su responsable o por figurar en un permiso de esa faena del último año. Sin migración ni estáticos.
- **«Volver a servicio» para una aeronave en mantenimiento (`LV-454`, `codex/aeronave-volver-servicio`).** Una aeronave que quedaba «En mantenimiento» tras quitar el ingreso a taller no tenía salida. Ahora el menú «⋯» de la lista y la ficha traen «Volver a servicio» (con confirmación, permiso `change_aircraft`): la deja activa en la sede. Si una mantención abierta en taller la retiene, se muestra «Ver mantención abierta» y el servidor la rechaza nombrando esa mantención. Sin migración.
- **El permiso de vuelo pide primero el centro de costo (`LV-453`, `codex/permiso-cc-primero`).** «Contrato y propósito» pasa arriba de «Quién vuela», y al elegir el centro de costo los rosters muestran sólo los drones y operadores de esa faena; «Ver otros centros de costo (N)» abre el resto, la búsqueda recorre todo y lo marcado se ve siempre. No se bloquea guardar un equipo de otra faena. Sin migración; lleva `collectstatic` y cambia el `.mo`.
- **Ficha del operador por tarjetas agrupadas (`LV-450`, `codex/detail-sheet`).** Identificación, contacto, credencial, habilitaciones, asignación y notas en tarjetas; los campos vacíos van al pie en un `<details>` (la credencial y su vencimiento se muestran como «Sin registrar»). Sin migración; lleva `collectstatic` y cambia el `.mo`.
### Added

- **Ilustraciones técnicas, lote 1 (`LV-451`, `codex/tk-illustrations-1`).** `tk-operator` y `tk-quad-top`: trazo de línea que toma el color del tema (claro y oscuro) en las listas vacías de operadores, asignaciones, habilitaciones y en la lista genérica. Sin migración; lleva `collectstatic`.
- **JetBrains Mono servida desde la app (LV-449, codex/tech-mono-font, PR2 de la dirección visual técnica).** Subconjunto latino de JetBrains Mono Regular 2.304 (12,7 KB, SIL OFL 1.1) en static/fonts/ con su licencia; --id-mono la usa primero y .tk-code ya la toma. Sin migración; lleva collectstatic.

### Fixed

- **El pie del informe ya no imprime datos de contacto de ejemplo (LV-480).** Sin configurar `REPORT_CONTACT_*` (ya no tienen valor por omisión) la portada del informe mensual (v1, v2 y v3), el pie de impresión del catastro y el pie del PDF no imprimen contacto; cada dato configurado sale solo, sin separadores colgando. Sin migración.

- **La credencial DGAC también completa la dirección y las habilitaciones (`LV-452`, `codex/credencial-habilitaciones`).** Al cargarla en «Nuevo: operador» ahora llegan la dirección (campo V) y las habilitaciones (texto de observaciones, copiado tal cual). Sin migración ni estáticos.

- **La credencial DGAC real se lee al dar de alta un operador (`LV-448`, `codex/credencial-formato-dgac`).** El lector reconoce el formato numerado de la DGAC (número, titular, RUT, emisión y vencimiento) y el aviso ya no dice que completó el formulario cuando no reconoció nada. Sin migración ni estáticos; cambia el `.mo`.

- **Una prueba de conocimientos reprobada ya no cuenta como vigente (`LV-439`, `codex/evaluacion-reprobada`).** «¿Puedo volar?» y la lista de vencimientos tomaban la fecha del último intento aunque estuviera reprobado; ahora la vigencia es la del último intento aprobado (un reprobado posterior no anula un aprobado vigente) y quien sólo tiene reprobados queda bloqueado. Sin migración ni estáticos.
- **Los permisos nuevos de los roles llegan solos a producción, y `deploy.sh --manage` corre comandos de `manage.py` con el entorno de la VM (`LV-438`, `codex/deploy-permisos`).** `deploy.sh` ahora corre `bootstrap_roles --add-only` tras `migrate` (sólo agrega permisos; nunca quita ni toca grupos propios como «Dirección»). Sin migración ni estáticos.
- **La serie cortada del log DJI ya no da aviso de «no coincide», y la cronología no repite filas (`LV-434`, `codex/log-serie-cronologia`).** `analyze_flight_logs --outdated` rehace los análisis guardados.
- **El mapa del análisis de vuelo y del reporte se dibuja (`LV-433`, `codex/mapa-log-vista`).** Con un log real mostraba «No se pudo dibujar el mapa»: las capas se agregaban antes de dar vista al mapa.

### Added

- **Revisión de cada REG-016 en 24 h, con alerta (`LV-447`, `codex/act19-revision-reg016`).** Cada Registro Único de Misión cargado abre su revisión (`MissionReview`) y debe revisarlo el Gerente de Operaciones, o quien designe por escrito, a más tardar el día siguiente a la misión (23:59 en plazo, 00:01 fuera). Bandeja «Revisiones de misión» con el muestreo del mes (se abre desde el cierre mensual y desde el documento), acción de marcar revisada / con observaciones con permiso propio `review_missionreview` (se asigna a mano; sólo Administrator lo trae), regla de alerta «Revisión REG-016 en 24 h» que se cierra al revisar, y comando `backfill_mission_reviews --since 2026-11-10 [--dry-run]` para lo ya cargado. El informe interno reemplaza el «Pendiente» de «revisados en 24 h» por el valor real al construir un informe nuevo; los ya emitidos no cambian. Lleva migración `compliance.0031` (tabla y regla de alerta); sin estáticos.
- **Informe interno según la Act. 19: sección 5 «Cumplimiento del Manual de Operaciones» (`LV-445`, `codex/act19-informe-interno`).** El informe mensual agrega, para cortes desde el 2026-11-10, una sección con REG-016 por centro de costo y en plazo, LVE-002 por aeronave, evaluaciones, mantenciones y REG-018/019/020; «sin dato» sale «Pendiente», nunca 0. Portada con marco regulatorio y nota de control interno editables, observación escrita `manual_note` (tope 1200), invariantes I9/I10 y avisos previos a emitir. Los informes ya emitidos no cambian. Lleva migraciones `reporting.0007`–`0008` y `collectstatic`.
- **Evaluaciones del Manual Act. 19 (REG-019) y banco de preguntas fuera del repositorio (`LV-444`, `codex/act19-evaluaciones`).** Tres tipos con umbral por parte: examen general (75 %), limitaciones y emergencias por modelo de RPA (100 %) y cuestionario anual (parte A 75 % + parte B 100 %, vigencia 12 meses); aprueba quien alcanza todas las partes. El banco pasa a la base (`AssessmentQuestion`) y se carga con `load_assessment_bank` desde un archivo fuera del repo; se retira `rpas_knowledge_bank.json` del árbol (sigue en la historia). Sin banco la pantalla dice «El banco de preguntas no está cargado». «¿Puedo volar?» exige general, limitaciones del modelo de la aeronave y anual vigente (o instrucción inicial de menos de 12 meses); los intentos anteriores se leen como `legacy` y cuentan como anual hasta su vencimiento. Lleva migraciones `registry.0044`–`0045`; no lleva estáticos. Orden en la VM: `deploy.sh` (migrate) → copiar el banco a `private/` → `bash scripts/deploy.sh --manage load_assessment_bank <ruta> --dry-run` → sin `--dry-run`; nunca `--replace` en la primera carga (`--replace` archiva sólo los pares tipo+modelo presentes en el archivo).
- **Mantención por niveles (básica / media / avanzada) y hoja de vida del RPA, REG-020 (`LV-443`, `codex/act19-mantencion-niveles`).** Programa por modelo del Anexo F (`MaintenanceProgram`, sembrado: DJI 200 h/6 m, 400 h/12 m, 600 h/18 m; Elios 3 y Wingtra sólo 12 meses), nivel/horas/N.º de certificado al cerrar una mantención, horas acumuladas por aeronave (`AircraftLogbook`: base + vuelos posteriores) y regla «lo que ocurra primero». Completar un nivel agenda el siguiente una sola vez y reinicia los inferiores; la alerta existente sobre la fecha programada lo avisa. Vista y PDF de la hoja de vida (`view_maintenancerecord` + `view_aircraft`, por empresa). Requiere `migrate` (`maintenance` 0013–0014) y sincronizar permisos de rol.
- **Lista prevuelo del REG-016 Rev. 2, sección 4 (`LV-441`, `codex/checklist-reg016`).** Comando `seed_reg016_checklist` (idempotente): siembra los 17 ítems de verificación en terreno con los ★ 1-13 obligatorios; los 14-16 (solo área poblada) quedan no obligatorios hasta que la Act. 20 habilite área poblada. Sin migración ni estáticos; correr el comando una vez en producción.
- **Archivar y restaurar un log de vuelo (`LV-437`, `codex/log-archivar`).** Botón «Archive log» en el detalle con motivo escrito obligatorio (validado en el modelo); el log sale de la lista y se ve con el filtro «Archived», su detalle y descargas siguen abriendo y se puede restaurar. Permiso `add_flightloganalysis`, acotado por tenant; auditoría `flight_log_archived`/`flight_log_restored`; el comando `analyze_flight_logs` no toca los archivados. Lleva migración; no lleva estáticos.
- **Área y altura autorizadas del permiso sobre el análisis del vuelo (`LV-432`, `codex/logs-area-permiso`).** El análisis compara la trayectoria con el área del permiso (plan KMZ o círculo) y su altura máxima: veredicto con chip, segundos y metros fuera, mapa con el área y los tramos resaltados, bloque en el reporte imprimible y bandas rojas en su línea de tiempo. Tolerancia de 10 m y salvedades de referencia de altura y precisión GPS siempre visibles. Se puede vincular un permiso desde el análisis.
- **«Logs de vuelo» como sección propia, por centro de costo y aeronave (`LV-431`, `codex/logs-vuelo-independientes`).** Ítem «Flight logs» en el menú (grupo Vuelo) con lista filtrable (centro de costo, aeronave, estado, fechas; búsqueda por matrícula, serie o archivo) y alta propia: centro de costo → aeronave → `.TXT` DJI → permiso DGAC opcional. El archivo queda como documento de la aeronave y se analiza al subirlo; si la serie del log no coincide con la aeronave elegida, el análisis lo avisa. `FlightLogAnalysis` admite no tener permiso (`cost_center`, `aircraft`, `uploaded_by`; migraciones `0035`–`0037` con relleno de las filas existentes). Permisos nuevos en roles: Operations sube y lee, Compliance y Viewer leen.
- Reporte de vuelo imprimible con formato J.E.J. (logo, sello Levantamiento Digital, KPI, mapa satelital, línea de tiempo de fases, gráficos con lectura, avisos y trazabilidad) más descargas KML y CSV del log analizado (LV-430).
- **Lector de logs DJI real, fase 2 (`LV-429`, `codex/lector-logs-dji`).** El adaptador DJI deja de ser un stub: invoca el envoltorio `tools/dji-log-json` (crate `dji-log-parser`, MIT) con `DJI_LOG_PARSER_BIN` y `DJI_API_KEY` (sólo entorno). Mapea puntos, resumen (km→m, hora de Santiago y UTC), eventos sin repetir por aparición, regreso automático y aeronave cruzada con el registro por número de serie dentro del tenant. La pantalla suma un resumen escrito con hechos del log, avisos de batería baja al aterrizar y un mapa con selector de capas, un solo marcador cuando despegue y aterrizaje coinciden y el regreso automático en línea discontinua. Las llaves de DJI se guardan por documento y la segunda lectura va sin red.
- **Lector de logs de vuelo, fase 1: estructura y pantalla con mapa (`LV-427`, `codex/lector-logs-vuelo`).** Al adjuntar el `.TXT` de log de vuelo a un permiso se crea un análisis (`FlightLogAnalysis`, migración `operations.0034`) y la pantalla «Análisis de vuelo» (`/operations/flight-analysis/<id>/`, permiso `view_flightrecord` y alcance por empresa) muestra los datos de la operación, el mapa de la trayectoria (Leaflet, polilínea coloreada por altura, despegue, aterrizaje y eventos), el resumen con zona horaria, gráficos de altura, velocidad y batería, la cronología de eventos y las limitaciones. Un fallo del lector nunca rompe la subida: queda en el análisis con su código. Comando `analyze_flight_logs [--record <pk>] [--retry-errors]`. **El lector DJI real todavía no está conectado** (el adaptador DJI es un stub que responde «lector no instalado»); sólo el adaptador sintético, marcado «Datos sintéticos de ejemplo», produce resultados.
- **Los cortes de urgencia en un solo lugar (`LV-428`, `codex/cortes-urgencia`).** Los tramos 7/15/30 días estaban escritos en cuatro sitios (digest, tablero, informe de cumplimiento y prioridad de la tarea de seguimiento); ahora viven en `apps/compliance/urgency.py` y los cuatro la usan, con el mismo comportamiento en los bordes. Un guardián falla si el literal vuelve a aparecer fuera de esa definición.
- **Los PDF provisionales abandonados del ingreso se borran (`LV-425`, `codex/purga-pendientes-taller`).** Si alguien subía una credencial o un documento de taller y cerraba la pestaña sin confirmar ni cancelar, el PDF (con RUT y credenciales) quedaba para siempre en `workshop-intake-pending/`. Ahora cada subida nueva borra los provisionales de más de 24 h, y el comando `purge_intake_pending [--hours N] [--dry-run]` hace lo mismo a mano o desde un timer.
- **Ficha de mantención al estándar visual (`LV-426`, `codex/mantencion-ficha`).** Usa la cabecera común de las fichas con título «matrícula · tipo de mantención» y chip de estado; el recorrido de estados sube bajo la cabecera y el historial queda abajo; la transición principal es el botón primario y las demás secundarias; «Anular» mantiene su confirmación. Sin cambios de reglas ni permisos.
- **Ficha y formulario de aeronave al estándar visual (`LV-423`, `codex/aeronaves-ficha`).** La ficha muestra la imagen una sola vez (en el héroe), con faena, ubicación y horas de vuelo y sin repetir el estado; una franja de disponibilidad dice qué impide volar con la aeronave según los registros (la misma regla de «¿Puedo volar?») y enlaza a esa pantalla; «Volver a la lista» conserva búsqueda y filtros en las fichas de aeronave y de operador. El formulario de aeronave va en secciones (Identificación, Datos técnicos, Seguro JAC, Asignación y estado), en página y en modal.
- **Auditoría al completar una mantención y `X-Request-ID` validado (`LV-424`, `codex/auditoria-mantencion-requestid`).** Cerrar una mantención deja su transición en `AuditEvent`, y el `X-Request-ID` del cliente sólo se acepta si es corto y de caracteres seguros (auditoría #13 y #14).
- **Lista de aeronaves al estándar visual (`LV-422`, `codex/aeronaves-lista`).** La lista de aeronaves se parece al padrón de operadores: estado y trámite del seguro como chips con glifo, faena en `cc-chip`, acciones con «Editar» y menú «⋯» (archivar, restaurar, «¿Puede volar?»), tres filtros combinables (seguro, estado, centro de costo), búsqueda por número de serie y faena, y cuatro atajos con conteo. Sin migración; sin cambios en app.css ni identity.css.
- **Guardar en el modal sin recargar (`LV-421`, `codex/guardar-sin-recargar`).** Tras guardar en el modal genérico, `app.js` refresca sólo la región `data-refresh-on-save` de la lista y el contenedor `#page-messages` (nuevo, siempre presente en `base.html`), en vez de recargar la página: se conserva la posición y el aviso de éxito se enfoca (y flota si quedó fuera de vista). Sin región o ante un error, recarga guardando y restaurando el scroll. Sin migración; lleva `collectstatic`.
- **Filtros mal escritos y CSV del cierre mensual (`LV-420`, `codex/csv-y-filtros`).** Un `?doc_type=abc` (o `entity_type`, `cost_center`, `board`, `operator`, la terna de «¿Puedo volar?») ya no devuelve un 500: un valor imposible no encuentra nada, con `filter_or_none` y `lookup_by_pk`. El CSV del cierre mensual pasa cada celda por `neutralize`, como el resto de las exportaciones (auditoría #10 y #12).
- **Estado de carga y de error de htmx (`LV-419`, `codex/htmx-carga-error`).** El destino de cada petición htmx lleva `aria-busy` y se atenúa mientras carga; un error HTTP o de red escribe un aviso traducido en la región viva `#htmx-status`, y el formulario htmx del modal desactiva su botón de envío para evitar el doble envío. `static/js/htmx-state.js` + `static/css/htmx-state.css`. Sin migración; lleva `collectstatic`.
- **Un fallo SMTP ya no corta el resumen de los demás centros (`LV-418`, `codex/digest-smtp-resiliente`).** `send_alert_digest` y `notify_expiring_credentials` registran el envío fallido, siguen con el resto y terminan en error (`JobRun`) al final. Sin registro de «enviado». Hallazgo #7, `verified`.
- **La cotización Geocom ya no propone el subtotal como total (`LV-417`, `codex/cotizacion-geocom-total`).** «Sub total» calzaba antes que «Total»; ahora se salta, y si neto + IVA no cuadra con el total (más de 1 peso) el total queda vacío para que lo escriba la persona. Hallazgo #6, `verified`.
- **Semáforo de vencimiento en el seguro de las aeronaves y en las habilitaciones (`LV-416`, `codex/semaforo-seguro-habilitaciones`).** Las dos listas pintaban en ámbar toda fecha futura; ahora usan la misma escala que la credencial del padrón (vencida en rojo, hasta 30 días en ámbar, 31–60 en azul, vigente en verde, «Sin fecha» neutro), con forma, palabra y color y con los días que quedan. Una sola insignia y una sola hoja de estilos para las tres listas. Sin migración; requiere `collectstatic`.
- **Fechas en la hora de Chile, no en UTC (`LV-415`, `codex/fechas-locales`).** Un movimiento de permiso entre las 21:00 y las 23:59 del día de corte ya no queda fuera del corte (el informe a la DGAC lo mostraba «en trámite»); el folio `JEJ-`/`PG-` del 31-12 por la noche sigue siendo del año local; el calendario, la antigüedad de las alertas y dos comandos usan el día local. Un guardián impide volver a escribir `timezone.now().date()`, `timezone.now().year` o `<campo>_at.date()`. Sin migración.
- **Padrón de operadores más fácil de filtrar y recorrer (`LV-413`, `codex/padron-operadores`).** La búsqueda encuentra por nombre, RUT (con o sin puntos y guion), credencial, centro de costo y habilitación; filtros rotulados y combinables (credencial por tramo, PDF cargado, centro de costo con «Sin asignar», modelo habilitado, estado) que se conservan al paginar y ordenar; atajos con conteo («Credencial vencida», «Por vencer», «Sin PDF», «Sin centro de costo»). La vigencia de la credencial usa el semáforo 30/60 (vencida en rojo, por vencer en ámbar, vigente en verde, sin fecha neutro) en vez de ámbar para todo; «PDF credencial» con «Ver»/«Cargar»; habilitaciones como fichas legibles; y la ficha vuelve a la lista con los mismos filtros.
- **Espacio aéreo: qué zona y qué permiso (`LV-411`, `codex/espacio-aereo-permisos`).** La tarjeta «Espacio aéreo» del panel nombra las 3 zonas más cercanas con la faena con permiso vigente, la distancia y enlaces al mapa centrado en el par y a la ficha del permiso («y N más» para el resto). En el mapa, la capa de permisos dibuja la geometría del plan geoespacial vinculado (si la persona puede ver planes), el círculo si sólo hay radio, y un punto rotulado «sin área declarada» si no hay ninguno; al encender una capa de permisos aparece su listado con «Ver en el mapa» y «Abrir permiso». Sin migración; lleva estáticos.
- **Paginar, buscar u ordenar Alertas ya no cambia el formato de la tabla (`LV-410`, `codex/paginacion-htmx-filas`).** Alertas, Entregables y No conformidades respondían por htmx con las filas genéricas en vez de las suyas; cada una declara ahora su parcial, y un guardián vigila que ninguna lista con plantilla propia vuelva a caer en las genéricas.
- **Fecha única en pantalla y icono de «Entorno» (`LV-408`, `codex/fechas-unicas`).** Todas las plantillas de pantalla muestran las fechas como `d-m-Y` (antes convivían `Y-m-d`, `d/m/Y` y `d-m-Y`); el ISO queda sólo en inputs `type="date"`, `datetime=` y exportaciones. Guardián nuevo. El símbolo `icon-environment` del sprite estaba mal formado (faltaba un espacio) y el ítem del menú se veía sin icono; el guardián del sprite ahora parsea el XML.

- **La imagen de SIGO y SIPA viene con la app (`LV-406`, `codex/banners-imagen-oficial`).** Se retiran del panel los enlaces «Cargar el banner de…» y la vista de carga: cada enlace oficial trae la URL de su imagen y el comando `load_official_link_images` (`--force`) la descarga con la lista `dgac.gob.cl` y la protección anti-SSRF, la guarda en el almacenamiento privado y la tarjeta la muestra arriba, a todo su ancho. Nada de la DGAC va al repositorio. Sin migración; lleva estáticos; correr el comando una vez tras desplegar (`docs/imagenes-oficiales.md`).
- **Alta de operador con credencial DGAC (`LV-405`, `codex/operador-con-credencial`).** «Nuevo: operador» permite cargar la credencial (PDF): se lee, el formulario sale prellenado para confirmar y al guardar quedan el operador y su documento de credencial en una sola transacción. Archivo provisional con token firmado (1 h), que se conserva ante errores del formulario y se borra al descartar.
- **LV-395 restaurado (`LV-409`, `codex/restaurar-lv395`).** El PR de los banners (#214) había borrado sin avisar la fecha de emisión opcional, la migración `compliance 0029` y el color de subida; vuelven tal cual. Sin migración nueva; lleva estáticos.

- **Agente `auditor-remediacion` versionado (`LV-407`, `codex/auditor-veredicto`).** `.gitignore` deja de ignorar `.claude/agents/` (el agente de LV-400 nunca había llegado al repo). Cada hallazgo de auditoría cierra con veredicto `verified`/`partial`/`failed`, y las decisiones del usuario se marcan `[NEEDS CLARIFICATION: …]`, también en `openspec/config.yaml`.
- **Reemplazar un documento deja una sola versión vigente (`LV-402`, `codex/reemplazo-documento-vigente`).** `DocumentReplace` da 404 si la versión ya no es vigente, la reclama con un `UPDATE` condicional (una pestaña vieja o un doble clic ya no dejan dos vigentes ni un archivo huérfano) y el documento nuevo hereda la empresa del reemplazado. Sin migración ni estáticos.
- **Escrituras concurrentes en SQLite (`LV-403`, `codex/sqlite-escrituras-concurrentes`).** SQLite abre ahora cada transacción con `BEGIN IMMEDIATE` (`transaction_mode`), así que leer-luego-escribir ya no da «database is locked» inmediato y los folios que dependían de `select_for_update()` quedan realmente serializados; y el «último + 1» de las ocho secuencias (`AuditEvent`, historiales, `ResourceMovementLog`) se lee e inserta dentro de `transaction.atomic()`. Guardián con `ast` para que no vuelva. Sin migración ni estáticos.

- **Respaldo de los documentos y retención por cantidad (`LV-401`, `codex/respaldo-documentos`).** Comando `backup_documents`: `tar.gz` completo de `DOCUMENTS_DIR` (sin `workshop-intake-pending/`) con manifiesto (archivos, bytes, `sha256`), registrado como `JobRun` y vigilado por `check_scheduled_jobs` (48 h). `backup` y `backup_documents` conservan los 14 últimos (`--keep N` / `BACKUP_KEEP`): por cantidad, nunca el más reciente, sólo con manifiesto válido. Sin migración; hay que crear el timer `aerocontrol-docbackup` en la VM (`docs/dev/ubuntu-vm-deploy.md` H.1b).
- **Guardián de tuteo con pronombre enclítico (`LV-404`, `codex/tuteo-dejalo`).** Detecta «Déjalo», «confírmalo», «corrígela»… y se corrigieron las 27 cadenas del catálogo a impersonal o de usted.
- **`restore_backup` ya no daña la base en WAL (`LV-400`, `codex/restore-seguro`).** Restaura con la API de respaldo de SQLite en vez de `shutil.copy2`, que dejaba el `-wal`/`-shm` anterior junto al archivo restaurado. Si el destino es la base configurada exige `--force` y avisa que hay que detener `aerocontrol` antes; el rollback de `scripts/deploy.sh` y de `docs/dev/ubuntu-vm-deploy.md` dice ahora `stop`, restaurar, `start`. Agente de proyecto `auditor-remediacion`. Sin migración ni estáticos.

- **Imagen oficial por modelo de aeronave y banner de SIGO/SIPA (`LV-399`, `codex/imagen-oficial-modelo`).** Quien administra carga la foto del fabricante de cada modelo (y el banner de cada sistema DGAC) subiendo el archivo o pegando una URL que el servidor descarga con protección anti-SSRF (https, hosts permitidos, sin IP privadas ni redirecciones, tope de tamaño y tiempo). Se guarda en el almacenamiento privado, re-codificada a WebP sin metadatos, y se sirve por una vista con permiso. La ficha muestra la foto con su crédito o la silueta; la tarjeta, el banner o el icono. Corrige el icono de las tarjetas SIGO/SIPA, que se dibujaba negro macizo. Lleva migración.
- **Página «Cómo funciona» y logos oficiales de J.E.J. (`LV-398`, `codex/pagina-inicio`).** `/inicio/` explica qué busca AeroControl, qué requiere un vuelo, el proceso (permiso SIGO, contrato nuevo, operador nuevo, mantención, incidente), el semáforo de vencimientos y quién hace qué, según la guía `JEJ-GRI-SS-INS-096`; interactiva sin JS (`<details>` y pestañas con radios), en los dos temas, con atajos sólo a las pantallas que la persona puede abrir. Entrada en el menú y tarjeta en el panel que se puede cerrar (`static/js/start-card.js`). Logos oficiales de J.E.J. en WebP, uno por tema, en «Cómo funciona» y en el acceso. Estilos en `static/css/start.css`. Sin migración; lleva `collectstatic`.

- **Enlaces oficiales de la DGAC en el panel y el menú (`LV-396`, `codex/banners-dgac`).** Dos tarjetas (SIGO, SIPA) bajo el encabezado del panel y un grupo «Enlaces oficiales» en el menú lateral, con el nombre oficial y para qué sirve cada sistema. Las URL son constantes (`apps/core/official_links.py`); enlaces externos con `rel="noopener noreferrer"`; sin logos de terceros ni cambio de CSP; estilos en `static/css/official-links.css`. Sin migración; lleva `collectstatic`.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **«Cómo funciona» al día con la Actualización 19 del Manual de Operaciones (`LV-440`, `codex/manual-act19-contenido`).** Registro Único de Misión REG-016 Rev. 2 en lugar de bitácora, check list, NEO y baterías (subida y revisión en 24 h), inspección LVE-002 cada 6 meses o 200 h, mantención por niveles (200 h/6 meses, 400 h/12, 600 h/18), instrucción inicial obligatoria, cuestionario anual y rol «Jefe de Seguridad de Vuelo». Sin migración; sin estáticos.

- **Act. 19 del Manual de Operaciones: tipos de documento (`LV-442`, `codex/act19-tipos-documento`).** El REG-016 Rev. 2 «Registro único de misión» reemplaza la bitácora REG-015, el check list LVE-003, el NEO y el registro de baterías (`flight-log` conserva su clave); LVE-003 queda archivado sin tocar sus documentos; LVE-002 Rev. 1 pasa a la aeronave con vencimiento; nuevos tipos REG-018, REG-019 y REG-020 (códigos provisorios); el cierre mensual cuenta sólo el REG-016. Lleva migración de datos `compliance/0030`; estáticos no.
- **Más contraste en la pantalla de análisis del log de vuelo (`LV-436`, `codex/log-contraste`).** Rótulos en el color primario, valores más grandes con el texto principal, tarjetas con borde de color, el relato del vuelo destacado, notas con el texto secundario y los gráficos en tarjetas de dos columnas con ejes legibles. Contrastes AA en los dos temas. Sin migración; lleva `collectstatic`.

- **Análisis y reporte del log de vuelo (LV-435).** Ubicación del despegue (comuna, provincia, región; referencial, calculada al dibujar y sin guardar) en el análisis, el reporte y el KML; chip de veredicto con la tipografía del cuerpo; fechas del resumen en d-m-Y; avisos y niveles con los tokens de severidad del tema; gráficos con la última etiqueta del eje X completa, color por variable CSS y relleno suave. Sólo estáticos y código, sin migración.

- **Pruebas estables bajo `-n auto` (`LV-414`, `codex/handoff-y-tests-inestables`).** Un autouse en `conftest.py` desactiva el idioma activo antes y después de cada prueba: las que usan `Accept-Language` lo dejaban filtrarse al siguiente test del mismo worker. `node_run` de LV-367 espera hasta 180 s y muestra el error de Node. Sin migración.
- **Permisos por centro de costo: faena legible y estado como semáforo (`LV-412`, `codex/permisos-por-centro-estado`).** El código y la línea de la faena van en tinta, con textos como «4 permisos vigentes · 1 en trámite ante la DGAC» o «Sin permiso vigente». El chip de estado dice el estado y no la acción: rojo «Sin permiso», ámbar «Vence en ≤30 días» (sólido) y «Vence en 31–60 días» (suave), verde «Al día»; se retira el cian. El tramo sale de `permit_band` y la barra de días lleva el mismo color del chip. La leyenda es un chip por estado posible. En oscuro, el texto de las filas sin permiso ya no hereda la tinta del tema claro. Sin migración; lleva `collectstatic`.
- **Imágenes de aviación (`LV-397`, `codex/imagenes-aviacion`).** Siluetas propias, sin marca, para Matrice 4, Matrice 400, Dock y base GNSS/RTK, elegidas por el nombre del modelo en la ficha de la aeronave. Seis ilustraciones propias (dron de ala fija, avión liviano, helicóptero, torre de control con pista y manga, área KMZ, escudo de cumplimiento); `kmz-area` y `compliance-shield` ya dibujan los estados vacíos de solicitudes de vuelo y no conformidades. Dos fotos de licencia libre en `static/img/photos/` con `LICENSES.md`; la de Atacama, atenuada, de fondo en el panel de marca del inicio de sesión (`static/css/imagery.css`). Guardián nuevo de licencias, peso e imágenes remotas. Sin migración; lleva `collectstatic`.
- **Fecha de emisión opcional según el tipo y color propio para subir (`LV-395`, `codex/subir-color-y-fechas`).** `DocumentType.requires_issue_date` (por defecto sí) y `Document.issue_date` admite nulos; el certificado de inscripción RPA ya no pide emisión, y «Tipos de documento» deja configurarlo en otros. Formularios de carga, lote y tipo, con `data-issue` en el selector y `doc-type-hint.js` que oculta el campo y avisa. Los lectores aguantan el nulo: orden con nulos al final, cierre mensual por `Coalesce(issue_date, created_at)`, guion en fichas y listas. Las acciones de subir pasan a azul corporativo `#1E418C` (`#8FB0F0` en oscuro; 9,59:1 y 8,54:1 sobre el relleno): `.btn-upload`, `.btn-upload-outline` y el botón del selector de archivo, con guardián que descubre las plantillas. «Cancelar» duplicado de `intake_upload.html` fuera. **Lleva migración** (`compliance 0029`, idempotente y reversible) **y estáticos** (`app.css`, `doc-type-hint.js`).
- **Confirmaciones sin JS en línea y glifos como controles reales (`LV-393`, `codex/confirmar-sin-inline`).** «Reportar accidente / daño» y «Desvincular» plan usan `data-confirm` en vez de `onsubmit` (con CSP estricto se habrían enviado sin preguntar); guardián que prohíbe manejadores `on*=` en `templates/`. El «×» de borrar vista guardada ahora sí pregunta (el atributo estaba en el botón, no en el formulario). «✎» de asignar responsable y «×» pasan a controles con `aria-label` y objetivo mínimo de 24×24 px; el «⚠» de permanencia muestra los días como texto. Sin migración; lleva `collectstatic` (`app.css`).
- **Catálogo español sin tuteo y encabezados del panel en orden (`LV-394`, `codex/registro-catalogo`).** Unas cien cadenas pasan de tuteo a impersonal o trato de usted («Seleccione un centro de costo», «Hay %(count)s borrador…»); guardián nuevo en `apps/core/test_translations.py`. Los `<h4>` del panel pasan a `h3` (mismo tamaño) con prueba de jerarquía. Sin migración ni estáticos.
- **Borde de campos y anillo de foco con contraste 3:1 (`LV-390`, `codex/foco-y-bordes`).** Tokens `--ac-control-border` (campos y casillas, igual a `--id-edge`) y `--ac-focus-ring` (un solo anillo de foco en claro y oscuro; se quita el azul `#0d6efd` y unifica el foco de la barra lateral, el formulario, el mapa y el login). `--ac-border` queda para tarjetas. Pruebas en `apps/core/test_ux_focus_and_control_borders.py`. Sin migración; **lleva `collectstatic`**.
- **Filtros con nombre accesible (`LV-392`, `codex/filtros-rotulados`).** Las listas de alertas, documentos, documentos de la empresa, no conformidades, planes, entregables, baterías y movimientos pasan a la barra `.id-filterbar` con rótulo (`visually-hidden`, sin crecer de alto); mantenciones, solicitudes, panel y tablero rotulan sus selects. Guardián `apps/core/test_control_labels.py` que falla si un `<select>`/`<input>` de `templates/` no tiene `<label for>` ni `aria-label`. Sin migración ni estáticos.
- **«Anular» desde la lista de mantenciones (`LV-389`, `codex/mantencion-anular-lista`).** Cada fila de la lista (y la ficha) ofrece «Anular», con confirmación, para un ingreso a taller activo o una mantención pendiente que nunca se inició ni se envió (`MaintenanceRecord.void_kind`/`can_be_voided`); cualquier otro estado no se anula (el botón no aparece y el POST responde con error sin cambios). Archiva (`is_active=False`), resuelve sus alertas abiertas, no borra nada ni toca documentos ni, en el caso pendiente, la aeronave. Ruta `records/<uuid>/void/` (`maintenance-void`; `void-intake` queda como alias), permiso `change_maintenancerecord`, acotada por empresa, auditada. Sin migración ni estáticos.
- **«Cancelar» arriba en el ingreso a servicio técnico, y borra el PDF provisional (`LV-388`, `codex/ingreso-taller-cancelar`).** Botón «Cancelar» en el encabezado de la subida y de la vista previa (se conserva el del pie). En la vista previa hace POST a `intake/cancel/` con el token: borra el archivo de `workshop-intake-pending/`, audita `workshop_intake_cancelled` y vuelve a la lista con un aviso; un token inválido, vencido o ajeno sólo redirige. Una cadena nueva, traducida a mano. Pruebas en `apps/maintenance/test_intake_cancel.py`.
  Además: **los documentos del ingreso cuelgan de la aeronave** (no de la mantención; la ficha de la mantención sigue mostrándolos) con la migración de datos `maintenance.0012_move_intake_documents_to_aircraft` (idempotente; mueve sólo los documentos que algún ingreso apunta), y un botón **«Anular ingreso»** en la ficha de la mantención (`change_maintenancerecord`, con confirmación): archiva el ingreso y la mantención sin borrar nada, deja los documentos en la aeronave, restaura la aeronave a casa matriz/activa sólo cuando es seguro hacerlo (si no, la deja y avisa) y audita `workshop_intake_voided`. La lista de mantenciones oculta los archivados por defecto. **Lleva una migración de datos; sin estáticos.** Pruebas en `test_intake_documents.py` y `test_intake_void.py`.
- **Distintivo «Enviado sin aviso a casa matriz» y filtro `?sent_by=` en las mantenciones (`LV-383` PR 4 de 4, `codex/ingreso-taller-distintivo`; cierra `LV-383`).** Cuando el ingreso a servicio técnico activo dice que un centro de costo envió el equipo por su cuenta (`sent_by == cost_center`), la ficha y la lista de mantenciones muestran el distintivo (`sev-caution`); «casa matriz» y «se desconoce» no lo llevan, porque «no se sabe» no es «nadie avisó». La lista gana el filtro «Todos los remitentes» (`?sent_by=`, valor inválido ignorado, sólo ingresos activos, acotado por empresa y por `view_maintenancerecord`, conservado en paginación y orden) y trae el ingreso con `select_related`. Dos cadenas nuevas, traducidas a mano. Sin migración; sin estáticos. Pruebas en `apps/maintenance/test_lv383_intake_badge.py`.
- **La pantalla «Registrar ingreso a servicio técnico» (`LV-383` PR 3 de 4, `codex/ingreso-taller-pantalla`).** Desde la lista de mantenciones y la ficha de la aeronave (botón sólo con `maintenance.add_maintenancerecord` y `compliance.add_document`; sin cualquiera de los dos, 403): se sube el PDF del taller (`intake/new/`), el servidor lo guarda en una ruta **provisional** y entrega un token firmado (`django.core.signing`, sal propia, vigencia de una hora, ligado a la persona) con ruta, sha256 y usuario —el cliente nunca elige la ruta—, **relee el archivo guardado** con `intake_text` y `read_intake` y muestra una vista previa editable (`WorkshopIntakeForm`, campo por campo). La aeronave sale de la coincidencia **exacta** de `normalize_serial` dentro de las aeronaves de la empresa (ADR-0002: ni difusa ni O/0); sin coincidencia aparece «Serie leída: X, sin coincidencia» y un selector obligatorio con las del mismo modelo primero. «Quién envía» es obligatorio (se preselecciona el centro de costo de la aeronave, pero hay que confirmarlo); la fecha de recepción puede quedar vacía; la cotización se muestra de sólo lectura y se guarda tal como se leyó (campos `disabled`: lo que mande el cliente se ignora). Si la OT ya existe, avisa con enlace y completa ese ingreso sin pisar lo ya guardado. Si el PDF no se puede leer, formulario manual con aviso. Confirmar (`intake/confirm/`) vuelve a leer, llama a `register_workshop_intake` y cuelga el `Document` de la mantención con el tipo nuevo `workshop-intake-receipt` («Recepción en servicio técnico», Mantención y calibración, no vence; en el sembrado con su guía), enlazado como `source_document` o `quote_document` según lo leído. Auditoría `workshop_intake_registered` (orden, lector y origen; sin «entregado por») o `intake_unreadable`. Sin migración. Pruebas en `apps/maintenance/test_intake_views.py`.
- **Subida de documentos por contexto (LV-387, codex/doc-upload-context; PR 4 de 4, cierra el frente LV-384 a LV-386).** El formulario de subida acepta doc_type por código (o pk), sólo si el tipo está activo; el selector pone primero los tipos sugeridos para el registro y las fichas de aeronave, operador, permiso, mantención, plan geoespacial y solicitud ganan un menú «Subir…» con un enlace por tipo (la credencial del operador va a su flujo propio). **Sin migración; sin estáticos nuevos.**
- **La cotización del taller como segundo documento del ingreso (`LV-383` PR 2b, `codex/ingreso-taller-cotizacion`).** Un equipo puede ir directo al taller y entonces lo primero que llega es la cotización, que trae el diagnóstico. `GeocomQuoteReader` lee OT, serie, equipo, fecha, validez (fecha + N días), neto/IVA/total (separador `.`, `,` o espacio), plazo de entrega, garantía y el resumen del diagnóstico (tope ~1500 caracteres); nunca guarda datos bancarios, RUT, correos ni contactos. `WorkshopIntake.received_at` pasa a opcional y se agregan `quote_date`, `quote_valid_until`, `quote_net`/`quote_vat`/`quote_total` (pesos, sin decimales), `quote_lead_time`, `quote_warranty`, `diagnosis` y `quote_document`. `register_workshop_intake` completa el ingreso existente de la misma (taller, OT) con `WorkshopIntake.merge_proposal` —sólo rellena vacíos, nunca pisa— en vez de fallar por duplicado; recepción y cotización dan el mismo ingreso en cualquier orden. Probado contra los dos PDF reales de Geocom: nuevo `intake_readers/pdf.py` (`intake_text`) que combina `pypdf` con `pdfminer.six` (**dependencia nueva, MIT, sólo para leer ingresos**; `pypdf` sólo ve las primeras páginas y no llegaba al «Resumen»), serie y equipo desde la fila de la tabla o la línea «equipo SN serie», y los hallazgos de la recepción se cortan en «CONSIDERACIONES»/pie. Lleva migración `maintenance.0011`; sin estáticos.
- **Selector de tipo de documento con ayuda (LV-386, codex/doc-type-picker; PR 3 de 4).** Las opciones muestran «Nombre · REF» y la ayuda bajo el campo (descripción y «Pide fecha de vencimiento: sí/no») se dibuja en el servidor y se actualiza al cambiar el tipo con `doc-type-hint.js`. Funciona en subida, edición, reemplazo, modal y carga por lote. **Sin migración; lleva estáticos.**
- **Taxonomía estandarizada de los tipos de documento (LV-385, codex/doc-type-taxonomy; PR 2 de 4).** Cada tipo gana `description`, `reference_code` y `sort_order`; los nombres sembrados pasan a «sustantivo + calificador» sin paréntesis (el código del formulario va en `reference_code`), las categorías se acortan («Personal», «Aeronave», «Trámites ante la DGAC», «Empresa», «Otros») y los selectores ordenan por `(sort_order, name)`. La revisión mensual deja de recortar el nombre en el paréntesis. **Lleva migración (`compliance.0028`, de datos idempotente por `code`: respeta lo renombrado desde la interfaz); estáticos no.**
- **Lectores del documento de recepción del taller (`LV-383` PR 2 de 4, `codex/ingreso-taller-lector`).** Paquete `apps/maintenance/intake_readers/` con `IntakeProposal` (todos los campos opcionales), el registro `READERS` y `read_intake(texto)`, que elige el primer lector que reconoce el documento. `GeocomReader` lee OT, serie y equipo, fecha de recepción (America/Santiago), accesorios, hallazgos y quién entregó, tolerando caracteres rotos y saltos de línea; la serie se devuelve tal cual (sin normalizar O/0) y el RUT de quien entrega nunca se guarda. Los lectores sólo proponen y nunca lanzan. Sin vistas ni migración; sin estáticos.
- **Modelo del ingreso a servicio técnico (`LV-383` PR 1 de 4, `codex/ingreso-taller-modelo`).** Modelo `WorkshopIntake` (taller, OT del taller, recepción, quién envía —centro de costo, casa matriz o se desconoce—, accesorios, hallazgos, lector y documento de origen; «entregado por» sólo vive en la base) y la regla `MaintenanceRecord.register_workshop_intake`: cuelga el ingreso de la mantención abierta de la aeronave o crea una no programada, y la lleva pendiente → enviada → en taller con su historial, moviendo la aeronave por la señal existente. `CheckConstraint` del centro de costo y unicidad por taller normalizado + OT (espejo en `clean()`). Sin vistas ni pantallas (PR 2–4). Lleva migración `maintenance.0010`; sin estáticos.
- **Correcciones de revisión de la navegación (LV-381, codex/nav-movil).** La barra de selección masiva y las anclas respetan la altura de la barra superior fija (scroll-padding-top), el menú «⋯» de fila no la tapa, la paleta no se abre al recibir foco (WCAG 3.2.1) y isRelativePath rechaza /\.
- **Cajón móvil modal y rail por defecto en tableta (`LV-381` F5, `codex/nav-movil`).** Bajo 769 px el menú es un cajón de verdad: fondo oscuro que cierra al tocar fuera, el foco entra al primer enlace y vuelve al botón al cerrar, barra superior, aviso sin conexión, enlace de salto y contenido quedan `inert` mientras está abierto, Esc cierra, el botón de la cabecera de la barra pasa a «Cerrar navegación» y, cerrado, el cajón sale de la tabulación y de los lectores de pantalla (`visibility`) y no arrastra el scroll de la página (`overscroll-behavior`). De 769 a 1199 px, sin preferencia guardada, la barra arranca en modo icono (D5) y ese arranque no se guarda como elección. Revisado con la skill `web-design-guidelines` (la pista `Ctrl K`/`⌘ K` lleva espacio no separable y el cajón `overscroll-behavior`). El techo de peso de las hojas sube a 257 KB (~0,3 KB, sin color nuevo). Cierra `LV-381`. Sin migración; lleva estáticos.
- **La paleta de comandos dice el grupo, recuerda lo reciente y se abre desde la barra (`LV-381` F4, `codex/nav-paleta`).** `command-palette.js`: el rótulo sale de `.nav-label` (ya no arrastra el contador de alertas), cada renglón lleva su grupo («Informes › Reporte de vigencias») y se busca también por grupo, los atajos de «Su jornada» no repiten destinos, y con la consulta vacía se ofrecen los «Recientes» (últimas 8 pantallas y fichas abiertas, en `localStorage` del navegador, por usuario, sólo rutas relativas, sin migración). El cuadro «Buscar en AeroControl» de la barra muestra `Ctrl K` (`⌘ K` en Mac, `aria-keyshortcuts`) y abre la paleta al recibir el foco o un clic. Los destinos siguen siendo los que el servidor ya filtró por permisos: la paleta no escribe ningún enlace. El techo de peso de las hojas sube a 256 KB (~0,8 KB, sin color nuevo). Sin migración; lleva estáticos.
- **El menú orienta desde las fichas: varios grupos abiertos y migas de pan (`LV-381` F3, `codex/nav-orientacion`).** Los grupos del menú ya no son un acordeón (D1): se abren y cierran de forma independiente, se recuerdan como lista en `localStorage['nav-groups-open']` (todo acceso con `try`, la lectura incluida; sin JS quedan todos abiertos) y el de la página actual está siempre abierto y no se cierra. Cada destino del registro declara sus fichas (`detail_url_names`) y pantallas hijas (`active_url_names`), así que desde `permission-detail`, `maintenance-detail`, `aircraft-detail`, `operator-detail`, `costcenter-detail` y las demás fichas del padrón queda marcada su lista (`aria-current="true"`: el `page` lo lleva la ficha). Sólo las fichas llevan migas `<nav aria-label="Ruta">` (`Grupo › Lista › ficha`, derivadas del mismo registro, `aria-current="page"` en el último). Se reescriben a propósito `test_lv309` y `test_lv170` (afirmaban el acordeón). Sin migración; lleva estáticos.
- **Menú lateral reagrupado: cinco grupos y un bloque sin título (`LV-381` F2, `codex/nav-agrupacion`).** Mismos veinticuatro destinos, nuevo reparto: arriba, sin título, Panel · Bandeja de trabajo · Alertas; **Vuelo** (Permisos, Planificación geoespacial, Vuelos, Entorno), **Cumplimiento** (Cierre mensual, No conformidades, Documentos de la empresa), **Informes** (Informe de catastro, Reporte de vigencias, Informe mensual RPA), **Flota y personal** (Aeronaves, Baterías, Mantenciones, Operadores, Evaluación de conocimientos), **Faenas y movimientos** (Centros de costo, asignaciones, Movimientos de recursos) y, fijo abajo, Administración (Centro de administración y Administración técnica, ésta sólo para `is_staff`). «Reporte» pasa a «Reporte de vigencias» y «Administración» (`/admin/`) a «Administración técnica», para no repetir nombres. Los colores de sección son siete y **ningún hex es nuevo** (`fleet` toma el azul de Padrón y `sites` el violeta que dejó libre Mantenimiento, 5,70:1 en claro y 8,02:1 en oscuro, calculado con `contrast.py`). `LV-381` D6: «¿Puedo volar?» sale de los atajos y del aterrizaje de Operations mientras siga fuera del menú (aterriza en Permisos de vuelo; el atajo de Mantenimiento se llama «Mantenciones», como su entrada). Se reescriben a propósito los guardianes de `LV-170` (cinco grupos), `LV-207` (clases `fleet`/`sites`), `LV-324` (los grupos de la barra ya no son los módulos de la cabecera) y `UX-31`. Sin migración; lleva estáticos.
- **El menú lateral como datos, con el permiso de cada entrada (`LV-381` F1, `codex/nav-registro`).** El menú ya no son 300 líneas de `base.html`: sale de `apps/core/navigation.py` (el mismo orden y los mismos grupos de siempre), se dibuja con `templates/core/_sidebar.html` y llega por el context processor `sidebar_menu`. Cada entrada declara los permisos de su vista, así que Operations, Maintenance y Compliance dejan de ver enlaces que terminaban en 403 y `admin:index` sólo se ofrece a `is_staff`; un grupo sin ninguna entrada permitida no se dibuja. El hito `<nav aria-label="Menú principal">` va dentro del `<aside>`. Los enlaces retirados (calendario, SIGO, Kanban, ¿Puedo volar?…) pasan de comentarios de plantilla a `RETIRED`, con su motivo y su condición de cierre. Guardián nuevo: por cada rol de `bootstrap_roles`, ningún enlace del menú responde 403. Los guardianes de `LV-170`, `LV-207`, `LV-309`, `R10.3`, `UX-05`, `UX-31`, `LV-324` y `LV-150` leen ahora el menú renderizado o el registro en vez de `base.html`. Sin migración; lleva estáticos.
- **Barra lateral fija y modo icono completo (`LV-381` F0, `codex/nav-fija-y-rail`).** El menú y la barra superior ya no se van con el scroll: la barra lateral cuelga de la altura real de la superior (medida en `app.js`, también con el aviso sin conexión), se desplaza sólo en la zona de grupos y deja Administración fija abajo. El modo icono muestra los 24 destinos (antes 7: la regla de `LV-170` perdía contra `[hidden]` de Bootstrap) con una línea entre grupos, y las burbujas con el nombre ya no las recorta el contenedor. Vuelve la línea que separa los títulos de grupo. Sin migración; lleva estáticos.
### Security

- **Django 6.1.3 → 6.1.4 (LV-493).** Cierra 7 vulnerabilidades (CVE-2026-132092, 132809, 115868, 127929, 124827, 119642, 125673) que dejaban rojo `pip-audit` en el CI. `pyproject.toml` pasa de `Django==6.1.3` a `==6.1.4`; en `uv.lock` solo cambia `django`. Al desplegar: lleva dependencias (`uv sync` en la VM), sin migración ni estáticos.

- **Django 6.1.2 -> 6.1.3 (`codex/deps-django-6.1.3`, reemplaza el PR #249 de dependabot, que no actualizaba `uv.lock`).** Versión de parche; se cambia el pin de `pyproject.toml` y `uv.lock`. Sin migración ni estáticos; el despliegue sólo necesita el `uv sync` que ya hace `deploy.sh`.
- **El prellenado del formulario de subida de documentos respeta la empresa y los tipos activos (LV-384, codex/doc-prefill-tenant-scope).** Un `object_id` de otra empresa en la URL ya no prellena el sujeto ni sus fechas, y un tipo de documento archivado en `doc_type` ya no queda elegible; la carga masiva y el enlace «Cancelar» siguen la misma regla. Sin migración ni estáticos.
- **`pypdf` 6.21.2 -> 6.21.4 (CVE-2026-119203 a 119209).** `pip-audit` volvió a fallar en el CI por siete avisos de `pypdf`; se sube sólo ese paquete en `uv.lock` (el rango `>=6,<7` de `pyproject.toml` no cambia). Sin migración ni estáticos; lleva `uv sync` en el siguiente despliegue.
- **`msgpack` 1.2.1 -> 1.2.4 (CVE-2026-114613).** `pip-audit` fallaba por esta dependencia transitiva de desarrollo (`pip-audit[filecache]` -> `cachecontrol` -> `msgpack`); se sube sólo ese paquete en `uv.lock` (corrección desde 1.2.3). Sin migración ni estáticos; no afecta a producción (grupo dev).

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Una sola cabecera y un solo papel en los informes operativos (`LV-355`, F2).** El PDF del Reporte de vigencia pasa de Carta a **A4 vertical** y el del Catastro de Carta horizontal a **A4 horizontal** (la `Letterhead` de `apps/core/pdf.py` lee los mismos `REPORT_CONTACT_*`; las columnas del catastro se reescalan al ancho útil); la pantalla del Catastro lleva ahora la misma cabecera y pie de papel que el Reporte (`_print_head`/`_print_foot`, LV-319) y el encabezado y el formulario de filtros de ambos no se imprimen. Sistemas de cabecera 3→2 (operativo y DGAC) y tamaños de papel 3→1 (A4). Bajo cada tabla del Catastro y del Reporte se lee el universo («Faenas activas: N · con operación: M», con la definición única de «opera», LV-266) y las tarjetas de permisos del Reporte dicen «al dd-mm-aaaa» (las cifras son de hoy, no del corte del mensual); las cifras no cambian. El informe mensual a la DGAC no se toca: su instantánea y sus 5 hojas (más el Dato Ejecutivo en 1) siguen idénticas. **Lleva estáticos** (`identity.css`: la frase de universo no se separa de su tabla al imprimir) y catálogo `.mo` recompilado; sin migración.

- **Una sola tubería de exportación para los informes operativos (`LV-355`, F1).** `apps/reporting/export.py` (`to_csv`, `to_xlsx`, `to_docx`, `Table`, `dated_filename`, `cost_center_filter`) reemplaza los cuatro escritores XLSX, los CSV con BOM escritos a mano y el bucle de autoancho copiado en Reporte de vigencia, Catastro, informe de tareas y el adjunto del correo ejecutivo; la neutralización de fórmulas (`apps.core.exports.neutralize`) se aplica al escribir, también en pie de totales, preámbulo y encabezados. Contenido idéntico (hojas, filas, columnas, negritas, filtro y anchos), comprobado contra salidas guardadas con el código anterior; solo cambia que el adjunto del correo ahora se autoajusta como la descarga. **Los archivos descargados llevan la fecha**: `aerocontrol-cumplimiento_AAAA-MM-DD.pdf|csv|xlsx|docx`, `aerocontrol-catastro_AAAA-MM-DD.pdf|xlsx|csv`, `aerocontrol-tasks_AAAA-MM-DD.csv|xlsx|docx` y el adjunto del correo (antes `aerocontrol-cumplimiento-AAAA-MM-DD.xlsx`). El informe mensual a la DGAC no cambia. Sin migración ni estáticos.

### Added

- **Capa de tokens técnicos `--id-tk-*` (`LV-446`, `codex/tech-tokens`).** Nuevas hojas `static/css/tech.css` (tokens claro/oscuro, `.tk-code`, `.tk-plate`, `.tk-art`) y `static/css/sheet.css` (vacía), enlazadas tras `identity.css`; guardián `test_tech_css.py` y pares de contraste en `diseno-ui`. Sin cambio visible. Sin migración; lleva `collectstatic`.
- **Mapa de Espacio aéreo: capa «Permisos en trámite» (`LV-379`, `codex/mapa-permisos-en-tramite`).** Capa aparte, apagada por omisión, con los permisos de vuelo solicitados a la DGAC y aún sin aprobar (contorno punteado magenta con halo y reloj de arena). Mismo endpoint y permiso que «Permisos vigentes» (`?layer=pending`), acotada por empresa; los sin ubicación no se dibujan y se cuentan en la pista. Sin operadores ni matrículas. Sin migración; lleva estáticos.

- **Cumplimiento v4: dos correcciones de la revisión (`LV-376`).** Un permiso vigente a 30 días o menos con la renovación ya solicitada no ofrece «Renovar» ni dice «renovar ya», sino que la renovación está solicitada; y la tarjeta «Faenas sin permiso» cuenta sólo las faenas sin solicitud ni permiso, así tarjeta, tira y tabla coinciden y cada faena cuenta en una sola tarjeta. Sin migración.
- **Cumplimiento: guía v4 (`LV-376`, fase 3).** La guía abre con una tabla de estados de la tabla de permisos (sin permiso, esperando, empieza, renovar ya, renovar pronto, al día): qué significa cada uno, qué hacer y un enlace sólo si la persona puede abrir esa pantalla. Las dos escalas (30 y 60 días para permisos, 7, 15 y 30 para documentos y alertas) se explican sin el motivo de negocio, que no estaba escrito en ningún lado y queda pendiente de la persona; «a hoy» se dice con su fecha frente al corte del informe. Sin migración; lleva estáticos.
- **Cumplimiento: resumen v4 (`LV-376`, fase 2).** Cuatro tarjetas arriba, también en el panel: faenas sin permiso, vencido, vence en 30 días y esperando a la DGAC, cada una enlazada a su bloque y con las mismas cifras del panel y de la tabla; un cero se dice con palabras. Debajo, la línea «Al día» y tiras por categoría con una barra apilada (vencido, 15 días, 30 días, más adelante) y sus cifras en palabras, sin filas de ceros. Rejilla: permisos a todo el ancho y, desde 1200 px, vencimientos a la izquierda y alertas con mantención a la derecha. **Sale de pantalla el mapa de calor «Próximos 90 días»** (se conserva el código, con su condición de cierre). Sin migración; lleva estáticos.
- **Cumplimiento: tabla de permisos v4 (`LV-376`, fase 1b).** Encima, el resumen «N faenas: sin permiso · esperando · por renovar · al día» con enlaces `?state=` (lista permitida; las cifras son siempre las totales y todas las faenas siguen visibles) y, en la página completa, un cuadro de búsqueda por código o nombre. Columnas Faena, Estado (chip sólido con símbolo y palabra; un permiso que vence en 30 días o menos es ámbar «Renovar ya», el rojo queda para «sin permiso»), «Qué hay que hacer» (con «Nuevo permiso» y «Renovar» sólo para quien puede) y Próximo vencimiento (fecha, «en N días» y barra de días con marcas en 30 y 60). Orden por urgencia; a 375 px cada faena es una tarjeta. Sin migración; lleva estáticos.
- **«Nuevo permiso» con la faena precargada (`LV-376`, fase 1a).** `permission-create?cost_center=<pk>` deja elegida la faena (el enlace saldrá de la fila de la faena en Cumplimiento); sólo si es una de las que la persona puede ofrecer, y si no se ignora sin error. Sin migración ni estáticos.
- **Cumplimiento: su CSS en un archivo propio (`LV-376`, fase 0).** Las reglas de la sección «Cumplimiento» (~10,5 KB) pasan de `identity.css` a `static/css/compliance.css`, que se carga sólo en la página completa y en el panel con hueco de Cumplimiento; el resultado visual es idéntico (estilos computados iguales a 1024 y 429 px, claro y oscuro) y se borran las reglas muertas. El guardián de peso de las hojas globales mide ahora en bytes con salto LF (Windows daba 255.573 B y el CI 249.611 B para el mismo árbol) y `compliance.css` tiene el suyo. Sin migración; lleva estáticos.
- **La ficha de la mantención lista sus documentos (`LV-382`).** Un documento subido contra un registro de mantención ahora aparece en la sección «Documentos» de su ficha (la misma de aeronave, operador y permiso), oculta sin `view_document`. Sin migración.

- **Informe mensual v2, fase 4: aviso al cerrar una faena con permisos vivos (`LV-378`, `codex/cc-cerrado-permisos`).** Al guardar una faena que pasa a cerrada o «no vuela», o al archivarla, un aviso lista los folios de sus permisos vivos con enlace a cada uno (sin bloquear, sin estado nuevo de permiso; sólo con `view_flightpermission` y dentro del tenant de la persona). Los permisos de una faena sin operación dejan de generar la alerta de renovación 45/30/15 (`generate_alerts`). Sin migración.
- **Informe mensual v2, fase 3: resumen, cobertura y anexo (`LV-378`, `codex/informe-resumen-cobertura-v2`).** En los informes nuevos el resumen cuenta para renovación sólo las faenas con operación (el rojo de «vencen en 60 días» no lo provoca una faena terminada) y desglosa «N vigentes = M en operación + K sin operación»; «Lo próximo que vence» va por faena; aparece «Cambios desde el informe anterior» (congelado en el payload); la cobertura declara su universo, trae una barra apilada, el Estado con símbolo y palabra y un Total que suma las filas, con las faenas sin operación aparte; el anexo pasa a «Registro permiso a permiso» (folio, N° DGAC, CC, vigencia y operadores de todos los permisos). Letra mínima de 8,5 pt en las hojas rediseñadas y «Página N de M» en una línea. Los informes ya emitidos no cambian. Hay que correr `collectstatic`; sin migración.
- **Informe mensual v2, fase 2: permisos agrupados por faena (`LV-378`, `codex/informe-permisos-v2`).** En los informes nuevos (`meta.layout = 2`) la sección 2 deja de repetir una fila por permiso: una línea por faena (sublíneas si sus permisos difieren; folios siempre explícitos), tira de vencimientos 0–90 días en SVG de servidor, leyenda de umbrales con símbolo + palabra + color, y los bloques «Sin operación», «En trámite» y «Vencidos sin cerrar» aparte. Hoja `report-a4-v2.css` nueva, enlazada sólo con el diseño 2 (letra mínima de 8,5 pt; `report-a4.css` no cambia, y agosto y septiembre salen idénticos). Hay que correr `collectstatic` al desplegar; sin migración.
- **Informe mensual v2, fase 1: las cifras cuadran (`LV-378`, `codex/informe-cifras-cuadran`).** Los informes nuevos declaran `meta.layout = 2` (los emitidos no cambian). Los conteos por faena salen de las filas de permisos (una sola fuente), así que el Total es la suma de las filas; las faenas sin operación (terminadas, que no vuelan o archivadas) con permiso vigente van aparte (`outside_centres`) y lo que mide renovación cuenta sólo las faenas con operación. Un permiso vigente al corte que se cierra después de él ya no desaparece del cierre (el caso del 1-nov). Nuevo guardián `invariants.py` (I1 a I8) y aviso de contradicciones entre lo escrito y las cifras; `payload.changes` congela lo que cambió desde el informe anterior; el comparador muestra «Formato del documento». Un aprobado vencido sin cerrar ya no se imprime como «en trámite». Sin migración; sin estáticos.
- **Informe con corte anticipado (`LV-375`).** Se puede emitir el informe del mes en curso con corte hoy y un motivo (permiso `reporting.issue_early_reportrun`, sólo Administrator); el 1 del mes siguiente se emite solo la revisión de cierre que lo reemplaza, sin `--force`. El papel lo declara en el pie y en la nota de estado; la portada no cambia. Lleva migración (sólo el permiso); sin estáticos.

- **Red de seguridad de los informes (`LV-355`, F0).** Prueba de instantánea del informe mensual a la DGAC y del Dato Ejecutivo: el HTML normalizado de un informe congelado de datos ficticios (`apps/reporting/snapshots/`) falla ante cualquier cambio de salida, y los presupuestos de consultas del Reporte de vigencia y del mensual en vista previa quedan fijados en lo que cuestan hoy (sin optimizar). Solo pruebas; el A4 no cambia. Sin migración ni estáticos.

- **Registrar la salida de una persona de la empresa (`LV-369`).** En la ficha del operador, «Registrar salida de la empresa» pide fecha de salida (hoy o pasada), motivo opcional (renuncia, término de contrato, desvinculación, jubilación, otro) y una nota corta; el motivo y la nota son sensibles (solo con `change_operator`, fuera de la auditoría, los registros y la exportación sin permiso). La ficha no se borra: queda marcada «Ex colaborador · salió el dd-mm-aaaa», cierra sus asignaciones **con la fecha de salida**, resuelve sus alertas abiertas con el motivo «Ya no pertenece a la empresa» y deja de vigilarse y de ofrecerse en los selectores; los permisos, operaciones y documentos anteriores siguen mostrando su nombre. «Reincorporar» limpia la salida, conserva el rastro en la auditoría y reabre las alertas. El padrón del informe mensual cuenta a quien salió **después** del corte y no a quien salió en el corte o antes (sin salida registrada, igual que siempre). **Lleva migración** `registry.0042_operator_left_company`; sin estáticos.
- **La tarjeta del tiempo marca la hora actual y el cambio de día (`LV-373`).** En «Próximas 24 horas», la columna de la hora actual lleva «Ahora» + `hh:mm`, resalte con contorno y `aria-current="time"`; la primera columna de cada día nuevo, un filo y su día y fecha. «Próximos 7 días» muestra día y fecha con hoy resaltado (`aria-current="date"`), y los eventos que cruzan la medianoche, la fecha corta. Sólo presentación, sin cadenas nuevas; lleva estáticos.

- **Credencial DGAC leída desde su PDF (`LV-368`, fase 3).** En la ficha del operador, «Subir credencial» guarda el documento (tipo `dgac-credential`, sin tocar al operador), el servidor vuelve a leerlo (solo PDF con capa de texto; foto o escaneo se guardan igual con «No se pudo leer el archivo; complete los campos a mano») y una pantalla de confirmación muestra, por campo, valor actual, propuesta, confianza («Leído del PDF» / «Dudoso») y fragmento. Ninguna propuesta viene aceptada: lo que se escribe es lo que la persona marca «Usar». Reglas en `Operator.apply_credential` (vencimiento posterior a la emisión, número no repetido en el tenant con el nombre de quien lo tiene, número y vencimiento obligatorios, titular o RUT que no calzan solo avisan); rellena `issue_date`/`expiry_date` del documento y lo deja como versión vigente. Exige `compliance.add_document` y `registry.change_operator`, acotado por tenant. El RUT leído solo se compara («coincide / no coincide / no se leyó»): no se muestra, no se guarda y no va a la auditoría (que lleva nombres de campo) ni al log. Sin migración ni estáticos; clase y restricciones se muestran como información y no se guardan.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **`gunicorn` 23.0.0 a 26.2.0 (`codex/deps-gunicorn`). Sin migración ni estáticos; la VM sólo necesita `uv sync` y reiniciar `aerocontrol`; no exige cambiar flags ni la unit.** Revisado el changelog 23 a 26: el comando de la VM (`--bind 127.0.0.1:8000 --workers 3 --timeout 60`, worker síncrono) no usa ninguna opción retirada (sólo se quitó el worker `eventlet`); `forwarded_allow_ips` conserva su default (`127.0.0.1,[::1]`) y `X-Forwarded-Proto` sigue llegando a Django desde el proxy local. Cambia que el parser rechaza más peticiones mal formadas (Host/Content-Type duplicados, URI de otra forma que `origin-form`, caracteres de control en cabeceras, chunked truncado), lo que no debería afectar a Tailscale ni a navegadores. `packaging` deja de ser dependencia. Probado en Ubuntu (WSL) con ese mismo comando: `/health/`, login y redirección responden. Producción sin verificar.

- **«Cumplimiento»: todas las faenas siempre visibles en la tabla de permisos (`LV-374`). Sin migración ni estáticos; LLEVA `.mo`.** Se retira el truncado de `LV-367`: la tabla muestra todos los centros de costo, también los vigentes, en el mismo orden de atención; el contador del encabezado es el número de filas y desaparecen «Ver todas (N más)» y «Ver sólo las faenas con problema». `?all=1` se acepta sin efecto. Cifras y cálculo sin cambio; el detalle por faena sigue en una consulta.

- **Lectura de PDF en un solo lugar (`LV-368`, fase 2).** `apps/operations/dgac_pdf.py` pasa a `apps/core/pdf_text.py` con `text_from_pdf(stream, pages=2)`; `folio_from_pdf` y `window_from_pdf` lo usan sin cambiar su comportamiento (`None` ante la duda, nunca lanzan). `dgac_pdf` queda como shim con condición de retiro en su docstring. Sin migración ni estáticos.
### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Asistente de IA endurecido para probar el alcance de NVIDIA (`LV-362`).** Cadena de modelos de respaldo (`NVIDIA_MODEL_FALLBACKS`), `enable_thinking:false` con reintento sin la opción, limpieza del razonamiento, reintento acotado ante 429, errores tipados, cupo devuelto cuando la llamada no llegó a responder y `assistant_probar --models`. El asistente sigue apagado en producción; sin migración ni estáticos.

### Removed

- **Expediente operativo sin «Revisión meteorológica registrada» (`LV-344`, paso 1).** La persona dijo que ya no se ocupa: el renglón opcional y su botón «Abrir el plan» salen del expediente; la cuenta de faltas no cambia. El modelo, el registro en el plan geoespacial y las revisiones guardadas siguen intactos hasta el paso 2 (condición de cierre en `MASTER_PLAN.md`).

### Fixed

- **Residuos de F-08, fase 4: el motor de alertas respeta la empresa de cada regla (`LV-372`). Sin migración, sin estáticos; LLEVA `.mo` (una cadena).** Las reglas de alerta son de cada empresa, pero `generate_alerts` vigilaba los registros de **todas**: con dos empresas, el seguro vencido de una aeronave de B generaba una alerta bajo la regla de A, que A veía con la matrícula de B y B nunca. Ahora cada regla sólo vigila los registros de su empresa (y un modelo vigilable sin camino a su empresa se salta con aviso en vez de vigilar de más), una alerta no puede unir una regla de una empresa con un objeto de otra, y `seed_alert_rules --tenant <slug>` siembra las reglas de una empresa (sin la opción, la empresa por defecto, como siempre). Una empresa nueva arranca sin reglas hasta sembrarla.
- **Residuos de F-08, fase 3: la alta manual de alertas valida su objeto (`LV-372`). Sin migración, sin estáticos; LLEVA `.mo` (una cadena).** El formulario aceptaba cualquier UUID en «Id del objeto»: uno inexistente, o el de una aeronave, persona o documento de otra empresa, y la alerta quedaba colgada de un registro ajeno. Ahora el registro debe existir, ser del tipo elegido y de las empresas de quien crea la alerta; si no, el formulario lo rechaza.
- **Residuos de F-08, fase 2: importaciones CSV y su reversión por empresa (`LV-372`). Sin migración, sin estáticos; LLEVA `.mo` (una cadena).** `ImportBatch` no lleva empresa y las vistas no la miraban: con dos empresas, una persona podía revertir por identificador un lote de la otra (archivaba sus centros, aeronaves u operadores), el ofrecimiento de deshacer mostraba el último lote de cualquiera, los códigos y centros se resolvían en todas las empresas y lo importado nacía siempre en la empresa por defecto. Ahora la empresa de un lote es la de las filas que creó (revertir uno ajeno da 404), la oferta salta los lotes ajenos, y lo importado se crea en la única empresa que ve quien importa, con códigos, matrículas y centros resueltos ahí. Con varias membresías la importación se rechaza con un mensaje, en vez de adivinar; root conserva la empresa por defecto.
- **Residuos de F-08, fase 1: `snapshot_compliance` escribe por empresa (`LV-372`). Sin migración, sin estáticos, sin cadenas nuevas.** Con dos empresas el comando sumaba todo en **una** fila consolidada bajo la empresa por defecto y buscaba la faena por `code` (sólo único dentro de una empresa). Ahora recorre cada empresa activa: una fila por faena con su empresa y una consolidada por empresa (también las que no tienen faenas). `latest_snapshot_before` devuelve la base de la empresa de quien mira, la suma si ve varias y ninguna (el informe recalcula) si a una visible le falta la fila. Con una sola empresa el resultado es el mismo y lo ya guardado no necesita backfill.
- **Residuos de F-08, fase 0: guardián de permisos de toda la organización (`LV-372`). Sin migración, sin estáticos, sin cadenas nuevas.** `apps/core/test_lv372_org_wide_permissions.py` falla si `view_auditevent`, `view_jobrun`, `add/change_operationaltenant`, `add/change_tenantmembership`, `change_importbatch`, `add_alert`, `add_costcenter`, `add_aircraft` o `add_operator` aparecen en algún rol de `bootstrap_roles.py` distinto de Administrator. Decisiones documentadas en `MASTER_PLAN.md`: `AuditEvent` sin empresa a propósito, `is_staff` sólo para root, el admin de Django no aísla por empresa mientras haya una sola.
- **Aislamiento por empresa (F-08) en listas, acciones, informe de cumplimiento, bandeja, búsqueda, calendario, tablero y formularios (`LV-372`, segunda tanda). Sin migración, sin estáticos, sin cadenas nuevas.** Con dos empresas, una persona de una veía filas de la otra en las listas de mantenciones, permisos, solicitudes SIGO, vuelos, entregables, no conformidades, documentos y reglas de alerta (y en sus CSV, búsquedas y parciales), podía abrir por su identificador fichas, KMZ y acciones de la otra (las transiciones respondían 302 en vez de 404 porque las compuertas buscaban el registro antes de acotar), y recibía de las dos el informe de cumplimiento (pantalla, CSV, XLSX, DOCX y PDF), la bandeja de trabajo, la búsqueda global, el calendario, los desplegables de filtro y todos los formularios de alta y edición (que además aceptaban por POST una faena, aeronave o documento ajeno). El tablero mostraba **todas** las empresas a quien no era miembro de ninguna. Ahora todo acota por la empresa de quien mira: 404 en detalle y acciones, excluido en listas, cifras y exportaciones, y rechazado en formularios. El informe mensual DGAC queda **global por diseño** (un informe por período para toda la organización) con una prueba que lo declara. Con una sola empresa no cambia nada y los techos de consultas se mantienen. Pendientes anotados en `MASTER_PLAN.md` (fila `LV-372`): fila consolidada de `snapshot_compliance`, `AuditEvent` sin tenant, admin técnico, importaciones.
- **Aislamiento por empresa (F-08) en los planes geoespaciales, el panel y los vencimientos (`LV-372`). Sin migración, sin estáticos, sin cadenas nuevas.** Con dos empresas, una persona de una veía planes de la otra (lista, ficha, CSV, archivar, restaurar, transiciones, revisión meteorológica), y el panel, el contador de alertas de la barra lateral, la bandeja de alertas (con sus cuatro botones), «Situación» del centro de administración y `upcoming_expirations` sumaban datos de todas. Ahora todo acota por la empresa de quien mira (404 en detalle y acciones, excluido en listas y cifras); con una sola empresa no cambia nada y los techos de consultas se mantienen (49/50, 29/32, 13/9, 11). Importación, API de planes, franja de entorno, «Cumplimiento», calendario y digest ya acotaban y quedan con prueba guardián. Siguen abiertos, fuera de alcance y demostrados con `xfail(strict)`: las listas de mantenciones, permisos, solicitudes, bitácora, reglas de alerta y documentos, y las transiciones de estado fuera de `geo` (tabla de cierre en `MASTER_PLAN.md`).
- **Los mensajes de confirmación ya no se imprimen (`LV-377`).** El aviso «Informe aprobado…» salía como una hoja propia al guardar el informe mensual como PDF y empujaba la portada a la página 2; el bloque de mensajes de `base.html` ahora lleva `d-print-none`. Sin migración ni estáticos.
- **Espacio aéreo: el mapa real dejaba el panel vacío y las herramientas muertas (`LV-363`). Sin migración; LLEVA ESTÁTICOS (`airspace-map.js`) y `.mo`.** Un `MultiGeometry` del KML (SC-P29) se servía con `coordinates: null`, Leaflet lanzaba al dibujarlo y el `catch` mostraba «no se pudieron cargar» sin rastro. Ahora el servidor envía las piezas de la colección, «¿qué hay cerca?» las entiende, el script aísla el dibujo de cada elemento, deja el motivo en la consola y ofrece «Reintentar»; medir termina con doble clic y una pista chica ya no cuenta dos clics.

### Added

- **Lo geoespacial dentro del permiso: selector de plan con vista previa y «Subir un KMZ nuevo» en el formulario (`LV-368`, fase 5). Sin migración; LLEVA ESTÁTICOS (`permission-plan-picker.js`, `mini-map.js`) y 12 cadenas nuevas (`.mo` versionado).** Al dar de alta **o editar** un permiso ya no hay que cambiar de pestaña: se elige el plan y el formulario muestra al instante lo que trae (tabla, modalidad, aeródromo más cercano, comuna y región, y un mini-mapa de solo lectura), sin rellenar las casillas a la fuerza: el relleno sigue ocurriendo al guardar y solo llena huecos. Si el KMZ no está subido, se sube sin salir, en un recuadro que abre la importación de siempre (mismo lector, mismas validaciones, mismo permiso) con la faena ya puesta, y el plan nuevo queda elegido. Las casillas que el plan llenará lo dicen. Elegir o cambiar el plan al editar vincula por la misma función que la ficha, con su auditoría y su bitácora, y no pisa lo escrito. La ficha muestra la misma lectura del plan vinculado dentro de «Ubicación y área». Además, la importación y el enlace «separar en solicitudes» ya no abren faenas ni planes de otra empresa.
- **Mini-mapa de solo lectura de un plan y vista previa «lo que trae el plan» (`LV-368`, fase 4). Sin migración; LLEVA ESTÁTICOS (`static/js/geo/mini-map.js`, `static/css/geo-mini-map.css`) y 8 cadenas nuevas (`.mo` versionado).** Un mapa que dibuja el centro, el círculo o los vértices del área (corredor, triangular, cuadricular) y el aeródromo más cercano de un plan, con Leaflet y las teselas que ya se usaban, sin herramientas de edición. Va dentro de un recuadro plegable (abierto en escritorio, cerrado en móvil) y no se dibuja hasta que el recuadro mida algo, para no colgarse con el contenedor oculto; si falla, la consola dice dónde y por qué. Además, una vista parcial que devuelve, para un plan y una faena, la tabla de lo que el archivo trae y lo que falta, la modalidad, el aeródromo con su distancia y la comuna y la región con la marca «Derivada»; con más de un área no elige ninguna y manda a separarlas en solicitudes. Pide el permiso de ver planes, y un plan o una faena de otra empresa responde 404. Aún no se usa en el formulario: eso llega en la fase 5.
- **Espacio aéreo desde el AIP-Chile: la capa del AIP en el mapa (`LV-361`, fase 5). Sin migración; LLEVA ESTÁTICOS (`airspace-map.js`, `airspace.css`, plantilla, `collectstatic`) y traducciones nuevas (`.mo` recompilado).** Con un snapshot AIP publicado, `data.json` sirve las zonas aprobadas del AIP (nunca las pendientes, rechazadas, archivadas ni de un borrador) con la insignia «AIP · AMDT n (fecha)»; la forma de Google de una zona que el AIP ya trae pasa a la capa «Referencia Google» (apagada por omisión) y las zonas que sólo trae Google (SC-D12, SC-P77, navales) van a esa capa rotuladas «referencia» con «Solo mapa Google (no está en el AIP vigente)»; aeródromos, pistas y FIR no cambian. Una zona aprobada sólo como texto (arco o sector) se busca y tiene ficha con su texto y la nota «sin forma dibujada», pero no se dibuja. «Diferencia con Google: X m» aparece donde existe el cruce, sin color ni veredicto hasta que la persona fije `AIRSPACE_CROSSCHECK_THRESHOLD_M` (con él, símbolo y texto en ámbar, nunca rojo). Los conteos no duplican una zona presente en ambas fuentes; la fila «Fuente» y la franja dicen qué fuente alimenta qué, con la atribución textual del AIP y un chip de frescura que se pone ámbar si la tabla de snapshots conoce una AMDT más nueva (sin consultar nada; el aviso de NOTAM/SUP queda siempre visible). El ETag pasa a ser un digest de las dos fotos cuando hay AIP publicado. **Sin snapshot AIP publicado todo es idéntico a antes** (payload byte a byte, ETag y pantalla). Pruebas con datos sintéticos, incluido el script real en Node contra un Leaflet de mentira, contraste calculado y mutaciones comprobadas; ningún dato del AIP entra en git.
- **Espacio aéreo desde el AIP-Chile: pantalla de revisión en la administración (`LV-361`, fase 4). LLEVA MIGRACIÓN (`airspace.0004_review_airspacesnapshot_permission`: sólo un permiso) y ESTÁTICOS (`airspace-review.css`, `airspace-review-map.js`, `collectstatic`); traducciones nuevas y `.mo` recompilado. La pantalla del mapa para el usuario final NO cambia.** `/administracion/espacio-aereo/` lista las fotos del AIP en borrador o en revisión; por zona muestra, lado a lado, el texto leído del PDF (depurado de contactos) con su página, la geometría propuesta sobre un mini-mapa de sólo lectura y la forma de Google con la distancia del cruce, y permite aprobar, rechazar o corregir (vértices y textos, con validación de rangos y de polígono simple). Todo exige el permiso nuevo `airspace.review_airspacesnapshot`, que no está en ningún rol salvo Administrator; cada acto deja un `AuditEvent` con códigos y estados, sin texto. Un polígono que se cruza no se aprueba; **las zonas con aviso (orden cruzado, errata, arco, sector) no se aprueban en lote**, sólo las limpias y con confirmación; **una foto pasa a `published` sólo con todas sus zonas resueltas**, y entonces reemplaza a la vigente del AIP (archivada, no borrada) sin tocar la copia de Google. No muestra el recorte de la página del PDF: renderizarlo exigiría una dependencia que el proyecto no tiene (se muestra el texto y el número de página).
- **Espacio aéreo desde el AIP-Chile: comando `import_aip_enr5`, snapshot en borrador y tabla de cruce (`LV-361`, fase 3). LLEVA MIGRACIÓN (`airspace.0003_crosscheck_snapshot_and_measured`); sin estáticos; traducciones nuevas y `.mo` recompilado.** `import_aip_enr5 --file|--url [--dry-run]` lee el PDF de ENR 5.1 (la descarga ocurre sólo en el comando; si falla, no toca nada) y crea un snapshot **en borrador** con una zona por código: inactivas y `pending`/`needs_review`, así que **nada se dibuja hasta que una persona las apruebe** (fase 4). Idempotente por el SHA-256 del PDF; un PDF nuevo conserva la decisión de la persona sobre lo que no cambió y reabre lo cambiado, sin borrar nada. El resumen cuenta zonas por tipo y avisos (bowtie, errata, arco/sector sin geometría). **Tabla de cruce** con la foto vigente de Google: distancia máxima y mediana de los vértices del AIP al borde de la forma de Google, y zonas que faltan de un lado; el umbral de discrepancia lo fija la persona (`AIRSPACE_CROSSCHECK_THRESHOLD_M`, sin valor: se muestra la distancia sin veredicto). Se endureció la depuración de contactos del parser (un teléfono pegado de 7–8 dígitos sobrevivía) y el parser ahora devuelve la página de cada zona y la enmienda del documento. Pruebas con texto y PDF sintéticos; ningún texto del AIP entra en git.
- **Espacio aéreo desde el AIP-Chile: parser de ENR 5.1 (`LV-361`, fase 2). Sin migración ni estáticos; no lo usa todavía ninguna pantalla.** `apps/airspace/aip_parser.py` son funciones puras sobre texto (sin ORM, sin red): lee los seis formatos de coordenada y las erratas conocidas (`07 031 15 W`, `48 .74W`, espacio antes de la W, longitud de seis dígitos, separador con coma) salen como valor propuesto MÁS aviso, nunca corregidas en silencio; lo ambiguo o fuera de rango (lat −17 a −57, lon −66 a −110, min/seg < 60) es error y el vértice no entra en la geometría. Separa bloques por código SC (misma normalización que el importador KML), clasifica polígono / círculo (NM, km, m; `500m (0.3 NM)` avisa la discrepancia) / arco y sector (sin geometría: el centro VOR/DME lo carga una persona) y valida que el polígono sea simple: si el ORDEN de los vértices lo cruza, lo marca `needs_review` y NO lo reordena. Límites verticales y horario quedan como texto de la fuente; las observaciones se depuran (teléfonos, correos y nombres con grado, reemplazados por «[contacto omitido]»). `aip_pdf.py` es la única capa que toca el PDF (pdfplumber, import perezoso, no es dependencia obligatoria). Pruebas sobre texto sintético: ningún PDF ni texto del AIP entra en git (derechos de la DGAC, y las observaciones traen datos personales).
- **Ficha del permiso con jerarquía (`LV-368`, fase 1). Sin migración; LLEVA ESTÁTICOS (`identity.css`, sección B2) y 16 cadenas nuevas (`.mo` versionado).** La ficha era una sola tabla con todo a la misma altura. Ahora arriba va la cabecera con **un** chip de estado y a quién espera (`FlightPermission.waiting_on()`: la DGAC, el operador o nadie), y la franja «Qué falta», de tres ítems como máximo y armada en Python (vencido, seguro, folio, expediente, región; ⚠ sólo si está vencido o se excede el seguro). Se eliminó la fila «Estado» duplicada (con `bg-danger`). Las acciones secundarias pasan a un menú «⋯» que respeta los permisos y deja el archivado como `POST`. El aviso de la BCN se escribe una sola vez (`_derived_location.html`, chip informativo y «¿Por qué?» plegado). El resto va en secciones plegables que se abren según lo que haya que atender, y la vigencia es una línea de tiempo SVG de servidor. En el formulario, la vigencia (opcional hasta aprobar) va plegada y se abre con errores o valores. Dos pruebas escritas en inglés contra una ficha en español pasaban siempre y se migraron.
- **Espacio aéreo: campos de fuente y revisión, un snapshot vigente por fuente (`LV-361`, fase 1).** Prepara el AIP-Chile como fuente primaria (`docs/dev/espacio-aereo-aip.md`) sin cambiar lo que ve la persona: el snapshot guarda de qué fuente viene (`source_kind`), la enmienda y el `status`; la restricción de «una sola foto vigente» pasa a ser **una por fuente**; cada zona guarda su texto lateral, el método de geometría, avisos del parser y su estado de revisión (la pantalla sigue dibujando sólo las aprobadas de la foto de Google). Modelo nuevo `AirspaceCrossCheck` (calculado, admin de sólo lectura). **LLEVA MIGRACIÓN (`airspace.0002_aip_source_and_review_fields`); sin estáticos;** traducciones nuevas y `.mo` recompilado. Se quitó el `KINDS` duplicado de `models.py`.
- **Mapa de espacio aéreo: capa «Límites administrativos» y búsqueda de comunas y regiones (`LV-367`, fase 7). Sin migración; LLEVA ESTÁTICOS (`airspace-map.js`, `airspace-search.js`, `airspace.css`, sprite de íconos y plantilla) y `.mo`.** Casilla «Límites administrativos» en la leyenda (apagada al abrir): al encenderla —y sólo entonces— se pide `admin.json` (LOD 1 con zoom <= 7, LOD 2 con zoom >= 8, un nivel por vez y sin repetir lo ya cargado) y se dibuja en lienzo: comuna en línea blanca de 1 px sobre un halo oscuro, con los colores leídos de variables CSS (`--id-air-admin-*`) y releídos al cambiar el tema; nombres de región desde el zoom 5 y de comuna desde el 9. Las comunas y regiones entran al buscador (tipo «Comuna» / «Región»; sin tildes ni mayúsculas; el padrón de nombres y encuadres, ~40 KB, viaja en la configuración de la página para poder buscar con la capa apagada); elegir una encuadra, enciende la capa, la realza (comuna: halo, línea ámbar de 3 px y relleno del 12 %; región: sus comunas rellenas sin trazo interno) y lista, en una lista accesible, las zonas y aeródromos que contiene o toca desde `admin/<código>/contains`, con la advertencia «referencial BCN». Errores con causa en la consola (`airspace-map: <dónde>: <mensaje>`) y «Reintentar». «Ciudades»: el repositorio no tiene localidades; se ofrecen comunas y la pantalla lo dice (localidades INE/OSM: pregunta abierta).
- **Mapa de espacio aéreo: datos de la capa «Límites administrativos» (`LV-367`, fase 6). Sin migración, sin estáticos, sin `.mo`; NO hay UI todavía (fase 7).** `apps/geo/administrative_layer.py` (puro) genera desde `apps/geo/data/comunas.txt` (BCN) dos niveles con Douglas-Peucker y coordenadas a 3 decimales: LOD 1 (0,02°, 263 KB) y LOD 2 (0,005°, 943 KB); sin polígonos degenerados ni comunas vacías. `GET /environment/airspace/admin.json?lod=1|2` (permiso `view_airspacefeature`, LV-268; ETag = sha256 del archivo + versión de la simplificación; 304; `lru_cache`; sin tenant) y `GET /environment/airspace/admin/<código>/contains` (comuna, `r<N>` región o `0` zona sin demarcar): zonas P/R/D/N contenidas o que tocan y aeródromos dentro, con las funciones puras nuevas `geometry_intersects_rings` y `features_in_area` de `airspace_geometry.py`, contra los anillos COMPLETOS del archivo (referencial BCN, ±111 m). Las regiones se calculan como unión de sus comunas y «Zona sin demarcar» se rotula así, nunca como región. Límites conocidos y documentados: rendijas de hasta ~550 m entre comunas (sólo 26.534 de 212.478 vértices son compartidos), islotes menores que la tolerancia se pierden y «contenida» es muestreada.
- **Mapa de espacio aéreo: aspecto visual v3 (`LV-367`, fase 5). Sin migración; LLEVA ESTÁTICOS (`airspace.css`, `airspace-map.js`, plantilla y sprite `_airspace_icons.html`) y `.mo`.** Las zonas se dibujan con doble trazo (halo oscuro de 4 px en su propio panel debajo de todo + línea de color de 2 px) y un patrón al 30 % sin fondo; al seleccionar, línea de 3 px y relleno sólido del 12 %. Colores propios `--id-air-*` (las teselas no siguen el tema): contraste calculado y vigilado (trazo/halo, halo/blanco y trazo/negro >= 3). Códigos de zona y aeródromo con halo desde el zoom 9; pistas de radio 4 con halo desde el zoom 8; jerarquía de marcadores (aeropuerto 30 px con borde, aeródromo e insignia 22 px). Leyenda plegable con muestra, nombre y cantidad; ficha técnica en tarjetas con los textos de la fuente tal cual; resultados con ícono, código monoespaciado, distancia y rumbo; conteos con cifras grandes e íconos; fila «Fuente de los datos» legible con chip de frescura; atribución de Leaflet sobre una superficie al 90 %. Sin llamadas nuevas ni `innerHTML`. Íconos en un sprite propio `air-i-*` y respaldo de `--id-edge`/`--id-tile` hasta que la base visual v3 llegue a `main`.
- **Mapa de espacio aéreo: capa «Límites administrativos» y búsqueda de comunas y regiones (`LV-367`, fase 7). Sin migración; LLEVA ESTÁTICOS (`airspace-map.js`, `airspace-search.js`, `airspace.css`, sprite de íconos y plantilla) y `.mo`.** Casilla «Límites administrativos» en la leyenda (apagada al abrir): al encenderla —y sólo entonces— se pide `admin.json` (LOD 1 con zoom <= 7, LOD 2 con zoom >= 8, un nivel por vez y sin repetir lo ya cargado) y se dibuja en lienzo: comuna en línea blanca de 1 px sobre un halo oscuro, con los colores leídos de variables CSS (`--id-air-admin-*`) y releídos al cambiar el tema; nombres de región desde el zoom 5 y de comuna desde el 9. Las comunas y regiones entran al buscador (tipo «Comuna» / «Región»; sin tildes ni mayúsculas; el padrón de nombres y encuadres, ~40 KB, viaja en la configuración de la página para poder buscar con la capa apagada); elegir una encuadra, enciende la capa, la realza (comuna: halo, línea ámbar de 3 px y relleno del 12 %; región: sus comunas rellenas sin trazo interno) y lista, en una lista accesible, las zonas y aeródromos que contiene o toca desde `admin/<código>/contains`, con la advertencia «referencial BCN». Errores con causa en la consola (`airspace-map: <dónde>: <mensaje>`) y «Reintentar». «Ciudades»: el repositorio no tiene localidades; se ofrecen comunas y la pantalla lo dice (localidades INE/OSM: pregunta abierta).
- **Mapa de espacio aéreo: datos de la capa «Límites administrativos» (`LV-367`, fase 6). Sin migración, sin estáticos, sin `.mo`; NO hay UI todavía (fase 7).** `apps/geo/administrative_layer.py` (puro) genera desde `apps/geo/data/comunas.txt` (BCN) dos niveles con Douglas-Peucker y coordenadas a 3 decimales: LOD 1 (0,02°, 263 KB) y LOD 2 (0,005°, 943 KB); sin polígonos degenerados ni comunas vacías. `GET /environment/airspace/admin.json?lod=1|2` (permiso `view_airspacefeature`, LV-268; ETag = sha256 del archivo + versión de la simplificación; 304; `lru_cache`; sin tenant) y `GET /environment/airspace/admin/<código>/contains` (comuna, `r<N>` región o `0` zona sin demarcar): zonas P/R/D/N contenidas o que tocan y aeródromos dentro, con las funciones puras nuevas `geometry_intersects_rings` y `features_in_area` de `airspace_geometry.py`, contra los anillos COMPLETOS del archivo (referencial BCN, ±111 m). Las regiones se calculan como unión de sus comunas y «Zona sin demarcar» se rotula así, nunca como región. Límites conocidos y documentados: rendijas de hasta ~550 m entre comunas (sólo 26.534 de 212.478 vértices son compartidos), islotes menores que la tolerancia se pierden y «contenida» es muestreada.
- **Mapa de espacio aéreo: aspecto visual v3 (`LV-367`, fase 5). Sin migración; LLEVA ESTÁTICOS (`airspace.css`, `airspace-map.js`, plantilla y sprite `_airspace_icons.html`) y `.mo`.** Las zonas se dibujan con doble trazo (halo oscuro de 4 px en su propio panel debajo de todo + línea de color de 2 px) y un patrón al 30 % sin fondo; al seleccionar, línea de 3 px y relleno sólido del 12 %. Colores propios `--id-air-*` (las teselas no siguen el tema): contraste calculado y vigilado (trazo/halo, halo/blanco y trazo/negro >= 3). Códigos de zona y aeródromo con halo desde el zoom 9; pistas de radio 4 con halo desde el zoom 8; jerarquía de marcadores (aeropuerto 30 px con borde, aeródromo e insignia 22 px). Leyenda plegable con muestra, nombre y cantidad; ficha técnica en tarjetas con los textos de la fuente tal cual; resultados con ícono, código monoespaciado, distancia y rumbo; conteos con cifras grandes e íconos; fila «Fuente de los datos» legible con chip de frescura; atribución de Leaflet sobre una superficie al 90 %. Sin llamadas nuevas ni `innerHTML`. Íconos en un sprite propio `air-i-*` y respaldo de `--id-edge`/`--id-tile` hasta que la base visual v3 llegue a `main`.
- **Visual v3, fase 4: «Cumplimiento» simple (`LV-367`). Sin migración; LLEVA ESTÁTICOS (`identity.css`) y la traducción nueva (`.mo` versionado).** Arriba, de un vistazo: «Qué atender primero» (hasta tres, sólo en la página completa; el panel ya tiene «Requiere atención»), cinco indicadores con icono, cifra a atender en 30 días y ✕ si hay vencidos, y las categorías sin nada agrupadas en «Sin pendientes ✓». Los anillos salen de pantalla. El detalle va en secciones plegables que salen abiertas sólo si hay algo (vencimientos, alertas, mantención por definir, permisos con problema); el mapa de calor, el historial y la guía, siempre cerrados. Los ceros se dicen con «·» (y un «0» para el lector de pantalla) y las categorías sin vencimientos se resumen en una línea. La tabla «Permisos por faena» queda en tres columnas (faena, un chip de estado y próximo vencimiento con días y fecha), con el resto en el detalle de la faena; por omisión muestra sólo las faenas con problema y «Ver todas» abre el resto, conservando el orden por columna. Las cifras son las mismas del panel y no suman consultas. **Decisión pendiente:** el orden de «Qué atender primero» (hoy sin permiso, vencidos, alertas de más de 30 días) es una propuesta.
- **Visual v3, fase 3: la pestaña Centelleo como infografía (`LV-367`). Sin migración; LLEVA ESTÁTICOS (`identity.css`) y la traducción nueva (`.mo` versionado).** Una línea de 24 horas en pistas separadas (noche de la puesta al amanecer del pronóstico, ventana típica con trama ámbar, hora pico rotulada como interpretación nuestra y la marca «ahora»), un calendario de temporada de 12 casillas con el mes actual marcado y la palabra «hoy», la regla de años (máximo 2025 según la fuente, efectos hasta 2028) y un glosario con iconos. Todo es SVG o HTML de servidor, sin JavaScript, y la misma cifra va escrita al lado. **No hay escala de intensidad**: la fuente no publica ningún índice y aquí no se inventa; la pantalla lo dice («Sin medición: referencia estadística del criterio de GEOCOM») y una prueba impide que se nombre uno. La ventana es la misma de la cabecera, también el día del cambio de hora.
- **Visual v3, fase 2: la franja «Entorno hoy» en tarjetas (`LV-367`). Sin migración; LLEVA ESTÁTICOS (`identity.css`, `icons-ui.svg`) y la traducción nueva (`.mo` versionado).** Tres tarjetas sobre la superficie interna, con borde de 3:1 y un filete izquierdo de 4 px del color de su nivel: Tiempo (icono de 48 px, temperatura grande, evento principal o «sin eventos» con ✓), Centelleo GNSS (banda de 24 h dibujada en el servidor, sin JavaScript, con la ventana típica en trama ámbar, la marca «ahora» y la ventana también escrita) y Espacio aéreo (cifra grande y la frase con la fecha de la foto). ● Info pasa del gris a cian, ▲ Atención sigue ámbar y ◆ Fuerte es un naranja propio con borde de 2 px (no es rojo); símbolo, palabra y color siempre juntos, y el chip «Info» ya no aparece donde no hay nada que advertir. La cabecera común deja de repetir «Situación del día»: queda la ciudad, la hora de Chile y el amanecer y la puesta con su icono. Los contrastes de niveles, filete y borde se calculan en claro y oscuro (`test_lv367_tiles.py`).
- **Visual v3, fase 1: base visual (`LV-367`). Sin migración; LLEVA ESTÁTICOS (`identity.css`, `icons-ui.svg`); sin cambio visible.** Dos tokens nuevos en la sección LV-315 de `identity.css`, en claro y oscuro: `--id-edge`, el borde de figuras y tarjetas que llega a 3:1 (WCAG 1.4.11) contra el fondo, la tarjeta y la superficie interna, y `--id-tile`, esa superficie interna. El diagnóstico medido del diseño es que el texto ya cumplía en oscuro y lo que «no se entendía» eran los bordes y las figuras bajo 3:1. Sprite de contenido `static/img/icons-ui.svg` (satélite, luna, puesta, reloj, zona, visto, info) aparte del menú, sin color propio y con guardián de huérfanos. Los pares de contraste nuevos entran a la skill `diseno-ui` y a `apps/core/test_lv367_visual_base.py`, que mide con el propio `contrast.py`. Nota de diseño en `docs/dev/visual-v3.md`.
- **Buscador de ciudades del tiempo con las comunas de BCN, sin red (`LV-366`). Sin migración ni estáticos; lleva traducción nueva.** `search_places` busca primero en las 346 comunas (nombre sin tildes, punto interior del polígono, zona horaria de Magallanes y Pascua) y cita a BCN. Nominatim es opcional y viene apagado (`WEATHER_NOMINATIM_ENABLED`, 1 req/s, caché, sin autocompletar, User-Agent propio); la geocodificación de Open-Meteo sólo con `WEATHER_PROVIDER=open_meteo`.
- **El tiempo usa MET Norway por omisión (`LV-365`). Sin migración ni estáticos; lleva traducción nueva y `WEATHER_USER_AGENT` por entorno.** Nuevo `WEATHER_PROVIDER` (`met_norway` \| `open_meteo`) y adaptador `apps/core/weather_met.py` con la misma forma de datos que Open-Meteo. Cumple las reglas de MET (User-Agent obligatorio, `Expires`, `If-Modified-Since`, 203, 429, una llamada por ubicación). Sin ráfagas, probabilidad de lluvia ni visibilidad (fuera de los países nórdicos) la tarjeta dice «No disponible en esta fuente» y no afirma calma. La atribución sigue al proveedor. Se retira el riesgo aceptado de licencia de Open-Meteo.
- **Amanecer y puesta de sol calculados en local (`LV-364`). Sin migración ni estáticos.** Módulo puro `apps/core/solar.py` (NOAA/Meeus, ±1 min entre ±72° de latitud, sin red ni dependencias) que alimenta `sunrise`/`sunset` del pronóstico del panel; la ventana de centelleo y la escena del cielo ya no dependen de que el proveedor traiga esas horas. Sin sol (latitudes polares) queda `None`, nunca una hora inventada.
- **Espacio aéreo desde el AIP-Chile: parser de ENR 5.1 (`LV-361`, fase 2). Sin migración ni estáticos; no lo usa todavía ninguna pantalla.** `apps/airspace/aip_parser.py` son funciones puras sobre texto (sin ORM, sin red): lee los seis formatos de coordenada y las erratas conocidas (`07 031 15 W`, `48 .74W`, espacio antes de la W, longitud de seis dígitos, separador con coma) salen como valor propuesto MÁS aviso, nunca corregidas en silencio; lo ambiguo o fuera de rango (lat −17 a −57, lon −66 a −110, min/seg < 60) es error y el vértice no entra en la geometría. Separa bloques por código SC (misma normalización que el importador KML), clasifica polígono / círculo (NM, km, m; `500m (0.3 NM)` avisa la discrepancia) / arco y sector (sin geometría: el centro VOR/DME lo carga una persona) y valida que el polígono sea simple: si el ORDEN de los vértices lo cruza, lo marca `needs_review` y NO lo reordena. Límites verticales y horario quedan como texto de la fuente; las observaciones se depuran (teléfonos, correos y nombres con grado, reemplazados por «[contacto omitido]»). `aip_pdf.py` es la única capa que toca el PDF (pdfplumber, import perezoso, no es dependencia obligatoria). Pruebas sobre texto sintético: ningún PDF ni texto del AIP entra en git (derechos de la DGAC, y las observaciones traen datos personales).
- **Ficha del permiso con jerarquía (`LV-368`, fase 1). Sin migración; LLEVA ESTÁTICOS (`identity.css`, sección B2) y 16 cadenas nuevas (`.mo` versionado).** La ficha era una sola tabla con todo a la misma altura. Ahora arriba va la cabecera con **un** chip de estado y a quién espera (`FlightPermission.waiting_on()`: la DGAC, el operador o nadie), y la franja «Qué falta», de tres ítems como máximo y armada en Python (vencido, seguro, folio, expediente, región; ⚠ sólo si está vencido o se excede el seguro). Se eliminó la fila «Estado» duplicada (con `bg-danger`). Las acciones secundarias pasan a un menú «⋯» que respeta los permisos y deja el archivado como `POST`. El aviso de la BCN se escribe una sola vez (`_derived_location.html`, chip informativo y «¿Por qué?» plegado). El resto va en secciones plegables que se abren según lo que haya que atender, y la vigencia es una línea de tiempo SVG de servidor. En el formulario, la vigencia (opcional hasta aprobar) va plegada y se abre con errores o valores. Dos pruebas escritas en inglés contra una ficha en español pasaban siempre y se migraron.
- **Espacio aéreo: campos de fuente y revisión, un snapshot vigente por fuente (`LV-361`, fase 1).** Prepara el AIP-Chile como fuente primaria (`docs/dev/espacio-aereo-aip.md`) sin cambiar lo que ve la persona: el snapshot guarda de qué fuente viene (`source_kind`), la enmienda y el `status`; la restricción de «una sola foto vigente» pasa a ser **una por fuente**; cada zona guarda su texto lateral, el método de geometría, avisos del parser y su estado de revisión (la pantalla sigue dibujando sólo las aprobadas de la foto de Google). Modelo nuevo `AirspaceCrossCheck` (calculado, admin de sólo lectura). **LLEVA MIGRACIÓN (`airspace.0002_aip_source_and_review_fields`); sin estáticos;** traducciones nuevas y `.mo` recompilado. Se quitó el `KINDS` duplicado de `models.py`.
- Inventario de licencias y términos de las fuentes externas (`docs/dev/licencias-y-terminos.md`, LV-360): qué exige cada fuente y qué decisiones le tocan a la persona. Solo documentación.
- **Entorno: banda GNSS, capas propias del mapa y celda de espacio aéreo (`LV-358`, fase E3). Sin migración; LLEVA ESTÁTICOS (`identity.css`, `airspace.css`, `airspace-map.js`) y la traducción nueva (`.mo` versionado).** La franja de 24 h del Tiempo sombrea la ventana típica de centelleo GNSS (puesta del pronóstico ya cargado + desfase, hasta el fin de siempre) con trama y leyenda con texto, calculada en horas reales (cambio de hora y ventana que cruza la medianoche) y sin consulta ni red nuevas; con banda, las estrellas titilantes de la escena se retiran. El mapa de espacio aéreo gana las capas propias «Mis faenas» (`view_costcenter`) y «Permisos vigentes» (`view_flightpermission`), apagadas por omisión, pedidas a `own-layers.json?layer=…` al encenderlas, con 403 por capa y acotadas por tenant. La franja del panel suma la celda «Espacio aéreo» («3 zonas a ≤10 km de faenas con permiso vigente · foto del dd-mm», ámbar pasados 30 días, con enlace al mapa; pide `view_airspacefeature` y `view_flightpermission`) y la «Situación del día» su tercer renglón con el mismo dato (una sola función, `airspace_near.py`). Techo de consultas de la franja: 13 (antes 9); el panel sigue en 49/50. Se retiran la tarjeta GNSS en línea (`{% gnss_card %}`, `_gnss_card.html`, CSS `.gn-*`) y sus pruebas.
- **Sección «Cumplimiento»: la tabla «Permisos por faena» se muda del panel (`LV-359`, fase 4).** Ahora es ordenable (clic en el encabezado; `aria-sort`; sin orden pedido, las faenas sin permiso vigente van primero), muestra los días restantes del primer permiso en vencer como medidor de 0 a 90 con el texto «17 d» y un chip con símbolo y palabra, y cada faena se abre para ver sus permisos vivos. El cálculo es el mismo (`permit_status_by_cost_center`, tramos de 30 y 60 días) y ahora se acota por empresa y pide `view_flightpermission`. El chip «faenas sin permiso» de «Requiere atención» lleva a `#cx-permits`. El techo de peso de las hojas de estilo sube de 235 a 245 KB. Lleva estáticos; sin migración.
- **Sección «Cumplimiento»: guía de lectura e historial de revisión (`LV-359`, fase 3).** El historial muestra los seis últimos meses cerrados con el estado del cierre mensual (✕ no cumple, ▲ pendiente, ● cumple, ○ sin revisar; símbolo y texto además del color), acotado por tenant y por la faena elegida, y cada mes enlaza a su cierre (`monthly-review?month=`); sólo con `view_monthlycompliancereview`. La guía («Cómo leer y revisar esta sección», cerrada por defecto) trae la leyenda de símbolos, las dos escalas de umbrales (7/15/30 de documentos y alertas, 30/60 de permisos), «hoy» frente al corte del informe y los cinco pasos de revisión; cada enlace aparece sólo si la persona puede abrir esa pantalla. Sin modelo nuevo. Lleva estáticos; sin migración.
- **Sección «Cumplimiento»: gráficos (`LV-359`, fase 2).** Cinco anillos por categoría (documentos, personas, aeronaves, permisos, mantención), mapa de calor de vencimientos a 90 días (tabla real: Vencido y semanas S1 a S13; bajo 576 px, cuatro columnas) y barras de alertas abiertas por antigüedad con «N sin responsable». Son SVG de servidor sin JavaScript ni librerías (`compliance_charts`: `ring`, `hbar`, `sparkline`; geometría en atributos, sin `style`, con `role="img"`, título, descripción y la cifra impresa al lado). «Vencido» y «hasta 30 días» coinciden con las cifras de la tarjeta del panel (misma función, otra ventana). Cada categoría exige el permiso de sus fuentes; alertas sólo con `view_alert` y mantención sólo con `view_maintenancerecord`. Símbolo y texto además del color (✕ ▲ ◆ ● ○); tokens `--id-cx-*` claro y oscuro con contraste calculado. Cada ítem de `upcoming_expirations` lleva ahora `subject_kind`. Lleva estáticos; sin migración.
- **Sección «Cumplimiento» del panel: hueco y endpoint (`LV-359`, fase 1).** `GET /dashboard/compliance/` (`dashboard-compliance`) devuelve el fragmento con htmx y la página completa sin él. El panel cierra con un hueco (`_compliance_slot.html`, `hx-trigger="revealed"`, esqueleto, `aria-busy`, `<noscript>` a la página completa) que sólo se dibuja si la persona puede ver al menos una fuente y que cuesta 0 consultas (`test_lv237` sigue en 49/50). Cada bloque exige el permiso de su fuente; sin ninguna, el fragmento es un contenedor vacío sin nombres. La faena viaja explícita en la URL y se acota por tenant; un UUID inválido o una faena ajena se ignoran sin error. Encabezado «A hoy, fecha · faena» y aviso del informe DGAC (corte y estado, leídos del último `ReportRun`, sólo con `view_reportrun`, nunca recalculados). `resolve_cost_center` se extrajo del panel a `apps/dashboard/selection.py` sin cambiar su comportamiento. Los bloques aún son esqueletos; los gráficos llegan en la fase 2. Estáticos (`identity.css`), sin migración.
- **Escena animada del cielo en la tarjeta del tiempo (`LV-356`).** La cabecera dibuja un SVG decorativo (`weather/_sky.html`, `aria-hidden`, sin `defs` ni `id`) con degradado por fase, sol y luna colocados con el `sky` de LV-354, fase lunar, estrellas, nubes, lluvia, nieve o niebla y la silueta de los Andes con la ciudad; sin destellos de tormenta. Tokens `--id-sky-*` en claro y oscuro (`identity.css`, F3c) con un velo que mantiene el texto a 4,5:1 o más en cada fase; el movimiento es lento, solo bajo `no-preference` y `[data-ambient]`, y con movimiento reducido la escena es estática y completa. Vista previa de 24 h al pasar el puntero o enfocar la cabecera (`static/js/sky-preview.js`) y cuatro estrellas que titilan mientras dura la ventana de centelleo GNSS. Sin migración; lleva estáticos.
- **Sección «Entorno»: tiempo y centelleo GNSS en un conjunto (`LV-358`, fase E1).** App nueva `apps/environment` sin modelos: `/environment/` redirige a la primera pestaña permitida (403 si no hay ninguna) y las pestañas `/environment/weather/` y `/environment/gnss/` son rutas reales, cada una con su permiso de modelo (`view_userweatherlocation`); un solo ítem «Entorno» en el menú, visible sólo si hay alguna pestaña permitida, y un punto de extensión para la pestaña «Espacio aéreo». Cabecera común con UNA ciudad, UNA zona y UN pronóstico (hora de Chile, amanecer, puesta y «Situación del día»: hechos con nivel ● Info / ▲ Atención / ◆ Fuerte, nunca un veredicto ni el rojo de «crítico»), un solo texto «Referencial» que reemplaza las advertencias duplicadas, y niveles comunes en `apps/environment/levels.py`. La tarjeta del tiempo se reutiliza tal cual (htmx); la pestaña Centelleo explica y declara el supuesto de las horas. `build_gnss_card(now, sunsets, city)` ahora es una función pura: la tarjeta del panel ya no sale a la red al armar la página (usa las horas fijas; la ventana desde la puesta de sol vive en la sección). Sin migración; LLEVA ESTÁTICOS (`identity.css` subsección E7, `icons.svg`) y la traducción nueva (`.mo` versionado). Diseños en `docs/dev/entorno-conjunto.md` y `docs/dev/cumplimiento-panel.md`; el trabajo de «Cumplimiento» queda registrado como `LV-359` (sin implementar).
- **Pestaña «Espacio aéreo» dentro de Entorno (`LV-357`, fase 3). Sin migración; LLEVA ESTÁTICOS (`airspace.css`, `airspace-map.js`, `airspace-search.js`) y la traducción nueva (`.mo` versionado).** `/environment/airspace/` (nombre `airspace-map`) con `view_airspacefeature`: franja con conteos por tipo, fecha y fuente de la foto (ámbar pasados 30 días) y atribución; buscador único (OACI, código de zona, nombre sin tildes, coordenada decimal o GMS que centra el mapa, región o comuna), filtros por tipo, carpeta, FIR y «solo con código», y lista de resultados con distancia al punto de referencia (la ciudad de la persona). Mapa Leaflet con los fondos que ya había, capas conmutables con leyenda accesible, zonas P/R/D/N con patrón y letra además del color, íconos de avión, FIR punteado y pistas chicas rotuladas «no oficial» desde el zoom 8. Herramientas: medir (km, NM y rumbo), círculo de radio con lo que toca y lo cercano, «¿qué hay cerca de aquí?» (contiene, cercano ≤ `AIRSPACE_NEAR_KM`, 3 aeródromos más cercanos) y copiar el punto en formato SIGO. Ficha técnica con límites verticales, horario y coordinación COMO los escribió la fuente (nunca convertidos) y enlaces al IFIS y al AIP ENR 5.1. `data.json` con ETag (sha256 de la foto vigente) y 304; `near/` calcula con las mismas funciones de geometría del servidor. Sin «puede volar», sin buffers inventados y sin «activa ahora». Sin foto, la pantalla da 404 con la guía de cómo importar.
- **Franja «Entorno hoy» en el panel (`LV-358`, fase E2).** Reemplaza las dos tarjetas en fila del panel (el tiempo y el centelleo GNSS) por una franja compacta cargada por htmx desde `/environment/strip/`: tiempo actual con su evento principal, estado del centelleo con la próxima ventana y un enlace «Ver entorno». Cada celda se dibuja sólo si la persona tiene el permiso de su fuente (`view_userweatherlocation`) y el interruptor está encendido; sin ninguna no hay franja, ni petición, ni hueco. Usa la misma ciudad, zona y pronóstico que la cabecera de «Entorno» y un solo texto «Referencial»; armar el panel ya no sale a la red y `test_lv237` sigue en 49/50. La escena animada del cielo vive ahora sólo en la pestaña Tiempo. `weather-card.js` sirve también a la franja (estado de error con «Reintentar»). Sin migración; LLEVA ESTÁTICOS (`identity.css` E7b, `weather-card.js`) y la traducción nueva (`.mo` versionado).
- **Sección «Entorno»: tiempo y centelleo GNSS en un conjunto (`LV-358`, fase E1).** App nueva `apps/environment` sin modelos: `/environment/` redirige a la primera pestaña permitida (403 si no hay ninguna) y las pestañas `/environment/weather/` y `/environment/gnss/` son rutas reales, cada una con su permiso de modelo (`view_userweatherlocation`); un solo ítem «Entorno» en el menú, visible sólo si hay alguna pestaña permitida, y un punto de extensión para la pestaña «Espacio aéreo». Cabecera común con UNA ciudad, UNA zona y UN pronóstico (hora de Chile, amanecer, puesta y «Situación del día»: hechos con nivel ● Info / ▲ Atención / ◆ Fuerte, nunca un veredicto ni el rojo de «crítico»), un solo texto «Referencial» que reemplaza las advertencias duplicadas, y niveles comunes en `apps/environment/levels.py`. La tarjeta del tiempo se reutiliza tal cual (htmx); la pestaña Centelleo explica y declara el supuesto de las horas. `build_gnss_card(now, sunsets, city)` ahora es una función pura: la tarjeta del panel ya no sale a la red al armar la página (usa las horas fijas; la ventana desde la puesta de sol vive en la sección). Sin migración; LLEVA ESTÁTICOS (`identity.css` subsección E7, `icons.svg`) y la traducción nueva (`.mo` versionado). Diseños en `docs/dev/entorno-conjunto.md` y `docs/dev/cumplimiento-panel.md`; el trabajo de «Cumplimiento» queda registrado como `LV-359` (sin implementar).
- **Espacio aéreo y aeródromos, fase 1: modelo e importador (`LV-357`). LLEVA MIGRACIÓN (`airspace.0001`) y comando por correr en `p340`.** Nueva app `apps/airspace` con `AirspaceSnapshot` (registro append-only de cada importación) y `AirspaceFeature` (aeródromos, pistas, zonas P/R/D, zonas navales, límites de FIR; lo que desaparece o cambia se archiva, nunca se borra). `import_airspace_zones --file/--url [--dry-run]`: parser KML endurecido, círculos de LineString cerrado a polígono, códigos `SC - R54` a `SC-R54`, HTML a texto plano, idempotente por sha256 y con reporte de agregado/cambiado/archivado y avisos de calidad; si la fuente no responde no toca la foto vigente. Admin de solo lectura; permiso `view_airspacefeature` para `Operations`. Los datos reales no van a git; las pruebas usan un KML sintético. Sin pantalla todavía (fase 3).
- **Geometría y buscador puros del espacio aéreo (`LV-357`, fase 2).** `apps/geo/airspace_geometry.py` (punto en polígono con huecos, distancia a borde y línea, círculo contra polígono o círculo, prefiltro por bbox, km/NM, rumbo y «qué hay cerca de aquí») y `apps/geo/airspace_search.py` (consulta única: OACI, código de zona en cualquier forma, coordenada decimal o GMS con hemisferio, nombre sin tildes con puntaje). Funciones sin modelos ni ORM, con pruebas; se mueven a `apps/airspace` cuando exista. Sin migración ni estáticos.
- **Estado del cielo para la tarjeta del tiempo y centelleo GNSS desde la puesta de sol (`LV-354`).** `apps/weather/sky.py` calcula fase del día, sol, luna y nubes en hora de Chile a partir del pronóstico (respaldo 07:00/20:00), y `build_card` lo entrega como `sky`; `WEATHER_FAKE_NOW` fija la hora sólo con DEBUG y el pronóstico de demostración. La ventana del centelleo GNSS abre a la puesta de sol del pronóstico más `GNSS_SCINT_SUNSET_OFFSET_MIN` (60 por omisión) y la tarjeta muestra atardecer y anochecer; sin pronóstico conserva las 21:00. Sin migración.
- Propuesta de optimización de la sección Informes (`docs/dev/informes-optimizacion.md`, LV-355): inventario, solapamientos, arquitectura objetivo y plan por fases; el informe mensual DGAC se conserva como contrato.
- **Tarjeta del tiempo encendida por omisión, con Santiago como ciudad (`LV-353`).** `WEATHER_ENABLED=True` por omisión (`False` lo apaga todo: sin hueco, sin petición, rutas `weather/*` en 404, sin llamadas salientes). Si la petición de la tarjeta falla, `weather-card.js` cambia el esqueleto de carga por el estado de error con «Reintentar». Riesgo aceptado: licencia gratuita no comercial de Open-Meteo (ver `docs/dev/tiempo.md`). Lleva estáticos; sin migración.

- **Tarjeta «Centelleo GNSS» en el panel (`LV-352`).** Referencia estadística (no medición) tomada del portal de GEOCOM: indica si ahora cae en la ventana típica de mayor centelleo ionosférico (noche, septiembre a abril, período 2025–2028) y cuándo es la próxima. Sin llamadas externas, sin permisos ni cruces; fila «Condiciones del entorno» junto al tiempo. Se apaga con `GNSS_SCINTILLATION_ENABLED=False`; parámetros `GNSS_SCINT_*` por entorno. Lleva estáticos; sin migración.
- **Prompt, modo demo y evaluación del asistente (`LV-345`).** Prompt de sistema versionado con sus reglas (sin URL, sin «puede volar», datos de herramientas tratados como dato); el servidor quita las URL y recorta la respuesta; cliente guionizado para demo sin llave (`AI_ASSISTANT_FAKE`, sólo con `DEBUG`); golden set de 16 preguntas y `assistant_probar --eval` que imprime sólo cifras.
- **Herramientas del asistente (`LV-340`).** Siete herramientas de solo lectura nuevas (mantención, documentos de aeronaves y faenas, seguro, alertas por urgencia, solicitudes de vuelo, disponibilidad de flota y registros de una aeronave), cada una con su permiso y acotada por empresa; salida validada y recortada por filas, sin campos libres ni datos de personas. El panel se dibuja con el permiso de al menos una herramienta.
- **Legibilidad y señales en alertas y bandeja (`LV-350`).** El vencimiento de cada alerta se lee por símbolo + texto + color, «Sin asignar» y el motivo de resolución dejan el gris chico por señales, los vacíos de alertas y tareas dicen qué hacer, y la bandeja suma símbolos a sus avisos. Contraste calculado ≥4,5:1 en claro y oscuro. Lleva estáticos y 2 cadenas nuevas.
- **Arreglos del movimiento ambiental y del voto del asistente (`LV-348`).** `ambient-motion.js` re-escanea en `htmx:afterSwap`/`htmx:load` (el contenido que llega por htmx también se pausa fuera de pantalla) y `AssistantVote` acepta el permiso de cualquier herramienta, como el panel. Lleva estáticos; sin migración.
- **Panel del asistente (`LV-346`).** Sugerencias por módulo y sólo según el permiso de la herramienta que las contesta, aviso «generada por IA», voto útil/no útil con `usage_id` firmado y «Copy answer» detrás de `AI_ASSISTANT_ALLOW_COPY` (apagado). Sin migración; `collectstatic`.
- **Observabilidad y voto del asistente (`LV-341`). LLEVA MIGRACIÓN** (`assistant.0002_assistantusage_vote`): voto +1/-1 sin texto, pantalla `/assistant/usage/` de sólo lectura con aviso al 80 % del tope diario, y endpoint de voto con `usage_id` firmado. Sin estáticos.
- **Tarjeta del tiempo en el panel (`LV-347`). Sin migración; lleva estáticos.** Fragmento htmx `/weather/panel/` con el tiempo actual, las próximas 24 h, 7 días y los eventos climáticos previstos en la región de la ciudad elegida. Solo informativo: no se cruza con permisos, faenas ni aeronaves y no dice si se puede volar. Con `WEATHER_ENABLED=False` (producción) no se dibuja nada ni se pide el fragmento. Traducción nueva en `django.po`/`.mo`.
- **Ciudad predeterminada del widget del tiempo (`LV-343`). LLEVA MIGRACIÓN** (`weather.0001_user_weather_location`): cada persona elige su ciudad desde una faena con coordenadas o buscando, en `/weather/location/`; nunca se guardan coordenadas enviadas por el navegador, y la búsqueda tiene tope por hora. Permisos nuevos para Operations, Compliance y Maintenance, y sólo ver para Viewer (correr `bootstrap_roles`). Ajustes opcionales `WEATHER_DEFAULT_*`. Sin estáticos.
- **Tarjeta del tiempo, cliente (`LV-342`).** `panel_forecast`, `search_places` y `regional_events` en `apps/core/weather.py` (eventos climáticos informativos, sin cruce con permisos ni faenas), con caché, `WEATHER_API_KEY` opcional y modo demo `WEATHER_FAKE_FIXTURE` sólo con DEBUG. Producción sigue apagada (`WEATHER_ENABLED=False`): el uso gratuito de Open-Meteo es no comercial. Sin migración ni estáticos.
- **Privacidad de HEAD y escáner más estricto (`LV-338`).** Nombres de personas, una ruta personal, direcciones internas y un usuario de la máquina de desarrollo reemplazados por equivalentes ficticios en pruebas y documentos. `tools/kit/privacy_scan.py` suma las reglas `user-path`, `home-path`, `private-ip` y `tailnet-host`, y `.privacy-scan.json` deja de eximir la regla de RUT por archivo: acepta sólo una lista de cuerpos inventados (`allow_ruts`).
- **Panel lateral del asistente (`LV-332`).** Botón flotante «Ask» + Ctrl+J abren un panel con sugerencias por pantalla, estados (pensando, error, tope alcanzado) y citas armadas por el servidor (`pk` en `expiring_permits`); texto del modelo escapado, historial sólo en el DOM. Sólo con el asistente encendido (demo) y `view_flightpermission`; producción sigue sin HTML del panel. Sin migración; estáticos nuevos (`assistant-panel.js`, `identity.css`).

- **Interruptor de producción del asistente y comando `assistant_probar` (`LV-336`).** Fuera de `DEBUG` el asistente exige además `AI_ASSISTANT_ALLOW_PRODUCTION` (apagado por omisión: producción no cambia); apagado de emergencia con `AI_ASSISTANT_ENABLED=0` + reinicio. `assistant_probar [--ping]` diagnostica sin imprimir la llave. Sin migración ni estáticos.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Los chips de «Requiere atención» enlazan a listas que respetan la faena elegida (LV-351).** Con una faena elegida en el panel, «Mantenciones por definir» y «Solicitudes en SIGO» llevan ?cost_center= y las listas lo aplican (acotado al tenant, vacío si no existe o es de otra empresa) y muestran el filtro activo con un botón para quitarlo; la cifra del chip y el total de la lista coinciden con y sin faena.

- **Privacidad: `load_dgac_vigencias` sin datos reales (`LV-339`).** La tabla embebida de vigencias DGAC queda vacía; los datos reales se cargan con `--file` desde un CSV privado fuera del repo.
- **Limpieza de skills (`LV-337`).** Se borran `rumbo-1.0.md`, `lecciones.md` y `despliegue-p340.md` de `aerocontrol/references`; lo único vigente de este último pasa a `desplegar-p340` (camino principal `scripts/deploy.sh`, bloques A-D como plan B) y la política de modelos de `AGENTS.md` se alinea con la orden vigente. Sólo documentación.

- **`deploy.sh`: el chequeo de salud habla HTTPS como el proxy (`LV-335`).** El primer uso real abortó en el paso 12 con la aplicación sana: producción redirige HTTP a HTTPS (301) y el `curl` local no mandaba `X-Forwarded-Proto: https`. Ahora lo manda, y el `curl` simulado de las pruebas reproduce el 301. Sólo código.
- **Visual v2, ola H: fondos de módulo con más presencia (`LV-331`).** El dibujo de la cabecera de módulo se ancla al título, sube su opacidad a 0,16 (claro) / 0,24 (oscuro) sin tapar los botones de acción y las seis máscaras suman cotas, rumbo y retícula; el guardián de contraste se recalculó. Sólo estáticos (CSS/SVG): sin migración ni cadenas.
- **Ruff 0.15.22 → 0.17.0 (`LV-329`).** Sustituye el PR #93 de dependabot (no actualizaba `uv.lock`). 0.17 amplía las reglas por defecto; se fija `select = ["E4","E7","E9","F"]` para conservar el comportamiento anterior. Sólo herramienta de desarrollo: sin migración ni estáticos.

### Security

- **El receptor de informes CSP responde 204 ante cualquier forma de cuerpo (`LV-370`).** `POST /csp-report/` con `{"csp-report": []}` daba un 500 (`.get` sobre una lista); lo que no es un objeto se trata como un informe vacío. Sin migración ni estáticos.
- **Plan geoespacial y permiso acotados por empresa (`LV-368`, fase 0; cierre parcial de F-08). Sin migración ni estáticos; lleva dos cadenas nuevas (`.mo` versionado).** El selector «Traer los datos de un plan» ofrecía planes de otra empresa; vincular y desvincular aceptaban un permiso ajeno; y la API de planes (lectura, versiones, restaurar, exportar) resolvía el plan sólo por identificador. Ahora los tres acotan por la empresa de la persona y responden 404. La regla «un plan sólo alimenta un permiso de su misma faena» se espeja en `GeoPlan.clean()` y `FlightPermission.clean()`: el admin y los import ya no la evaden. Pruebas con dos empresas, que fallaban antes del arreglo. Siguen sin acotar el listado y la ficha de planes de `geo`.
- **Mapa de espacio aéreo: rótulos de Leaflet como nodos, no como texto HTML (`LV-357`).** Los rótulos de las pistas pequeñas y de las zonas pasaban un string con nombres de la fuente importada a `bindTooltip`, que Leaflet inserta con `innerHTML` (XSS potencial con un nombre malicioso en el KML). Ahora todo rótulo es un nodo (`tipNode`), con una prueba que impide volver a pasar strings. Lleva estáticos; sin migración.
- **Historial de git reescrito y publicado (`LV-349`).** Los valores privados (identificadores, correos, nombres, datos de la VM y credenciales) se reemplazaron por ficticios en todo el historial y los autores pasaron al noreply de GitHub. Todos los hashes cambiaron (`main` en `738a317`); los SHAs anteriores siguen accesibles hasta que GitHub Support purgue las referencias de PR.
- **Asistente IA: registro de uso y topes en la base (`LV-326`).** Cada pregunta deja una fila `AssistantUsage` (sin texto de pregunta ni respuesta); los topes por hora y global por día (`AI_ASSISTANT_DAILY_CAP`, 300) se cuentan ahí y se revisan antes de cada llamada. **LLEVA MIGRACIÓN** (`assistant.0001`); sin estáticos.

- **Asistente IA acotado por empresa y sin nombres de faena (`LV-323`).** Las tres herramientas ven sólo los permisos de la empresa de quien pregunta; `cost_centres_permit_status` ya no envía el nombre de la faena. El tope por hora cuenta llamadas al servicio (no preguntas) y se registra `total_tokens`. Sin migración ni estáticos.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Lista de permisos, ola G del «Visual v2» (`LV-330`).** «Ver» siempre a la vista y renovar/archivar/restaurar en un menú «⋯» (mismos permisos; ya no se corta «Renovar permiso»); filtros en una franja con rótulos; estados con `.id-chip`; hover de fila con filete; regla genérica que acomoda las barras `col-md-*` de las demás listas.
- **Pulido global (`LV-328`, ola E).** Mensajes con icono y gravedad (`role="alert"` sólo en error), estado vacío unificado con acción sólo con permiso, foco `:focus-visible` uniforme y arreglos a 375 px (insignia desbordada en el panel, cabeceras que envuelven); 30 colores de insignias de estado pasan a tokens `--sev-*`/`--id-ok-*` con el mismo valor. Sin migración.
- **Legibilidad, contraste y señales (`LV-333`, ola K).** Gris secundario más oscuro en claro (≥7:1), gris débil más claro en oscuro, `--bs-secondary-color` atado al token, ayudas de formulario de 14 px con icono, títulos de sección numerados y clases `.id-hint/note/warn/ok/danger` (icono + texto + color).
- **`scripts/deploy.sh` (`LV-327`).** Despliegue en la VM con un solo comando: comprueba rama, árbol y entorno de producción, respalda antes del `pull` si hay migraciones, y aborta ante cada señal de despliegue fantasma, imprimiendo (sin ejecutar) el rollback. `--dry-run` sólo lee. `deploy_plan.ps1` lo dicta (`-FromJson`), y `shellcheck scripts/*.sh` entra al CI y a `verify.ps1`.
- **`manage.py deploy_status` (`LV-322`).** Estado del despliegue de sólo lectura (hash, rama, migraciones pendientes, trabajos; `--json`). No imprime rutas ni secretos. `activar-sync-baterias.sh` ya no trae un usuario escrito. Sin migración ni `collectstatic`.
- **Formularios, ola C del rediseño (LV-318).** Resumen de errores arriba, barra de acciones pegajosa con un solo botón primario, foco visible y estado de envío sin parpadeo en los formularios genéricos y sus modales. Sólo presentación; sin migración; lleva estáticos (collectstatic).
- **Listas, tablas y filtros (LV-316, ola A del rediseño).** Barra de filtros compacta, encabezados en versalitas, hover de fila de 120 ms respetando `prefers-reduced-motion`, paginación y barra masiva coherentes, estados Activo/Archivado como `.id-chip`; esconder una columna ya no corre los anchos de las demás. Sin migración; lleva estáticos.
- **Plano técnico y movimiento ambiental (LV-321, ola F).** La cabecera del panel dibuja un cuadricóptero y un ala fija acotados, y la portada hace volar el cuadricóptero técnico por la ruta; el movimiento continuo queda sólo en la portada y se pausa fuera de pantalla (`ambient-motion.js`). La portada suma topografía, rumbo, waypoints numerados, estela, radar y telemetría decorativa, y un wordmark mayor. Se quita el LED parpadeante de los dibujos por serie. Sin migración; lleva estáticos (collectstatic).
- **Cabecera por módulo y fondos (LV-324, ola F).** Las listas y formularios genéricos muestran sobre el título el rótulo del módulo (icono y nombre, como en la barra lateral) y un fondo de trazo propio por módulo —ruta, sello, ejes y barras, despiece, ficha y retícula de cajas— a muy baja opacidad que sigue el tema claro y oscuro; entra con un fundido de 300 ms, sin animación repetida. Los estados vacíos ganan una retícula y un halo sólo con CSS. Se retira la barra punteada bajo cada título. Sin migración.
- **Renovar un permiso con la misma área (LV-320, PR 1).** Botón «Renovar permiso» en la ficha: abre el alta precargada con los datos del anterior (sin número ni vigencia) y, al guardar, copia el plan geoespacial —mismo KMZ, folio PG nuevo, estado heredado— y enlaza `renews`. Una sola renovación viva por permiso. **LLEVA MIGRACIÓN** (`operations.0033_permit_renews`, `geo.0007_geoplan_copied_from`); sin estáticos.
- **Renovar un permiso, seguimientos (LV-325, PR 2).** La lista de planes muestra «Renovado → PG-…» (chip neutro) en vez del rojo «Permiso vencido» cuando el plan ya tiene una copia con permiso vivo; la lista de permisos ofrece «Renovar permiso» en las filas renovables (mismos permisos que la ficha); y al crear la renovación se cierran los avisos de 45 y 30 días del permiso anterior con el motivo «Renovación iniciada: <folio>». Sin migración.
- **Base de la identidad visual (LV-315, ola 0).** identity.css suma tokens --id-*, cinco secciones con marca para el rediseño por olas y el chip .id-chip; no cambia nada visible. Sin migración; lleva estáticos (collectstatic).
- **Informes impresos, documentos y SIGO (LV-319, ola D).** Hoja impresa limpia (A4 con márgenes, 11 pt, siempre en claro, sin sombras, filas sin cortar, encabezado y pie de papel con el contacto de la configuración) y estados como `.id-chip` en el informe de cumplimiento y los documentos; el informe mensual y el Dato Ejecutivo no cambian.
- **Fichas de detalle (LV-317, ola B).** Cabecera de entidad unificada con chip de estado, pastillas de sección en la aeronave, datos clave con rótulos en versalitas y trazabilidad como línea de tiempo.
- **Skills del repo más cortas (`LV-314`).** Se quitan duplicados de `AGENTS.md` en las skills (convenciones, mapa del plan, pasos de PR a mano) y `pendientes-github` entra en las tablas de skills. Sólo documentación; sin migración ni `collectstatic`.
- **Django 6.1.2 (`LV-313`).** Corrige cuatro vulnerabilidades (DoS en el análisis de cabeceras HTTP y en `get_supported_language_variant()`, y permisos en formsets con clave editable; lo de GeoDjango no aplica) y varios errores. Sube `pyproject.toml` y `uv.lock` juntos; reemplaza el PR #92. Sin migración ni `collectstatic`.
- **Cabecera del panel con fondo aeronáutico atenuado y chips con acción (`LV-312`).** SVG propio (cielo, cordillera, retícula y ruta con avión), saludo con el nombre, y cada chip de «Requiere atención» dice qué hacer con una flecha. Se retiran las animaciones infinitas del panel (la ruta se dibuja una vez).
- **Panel: «Requiere atención» y «Próximas mantenciones» (`LV-310`).** Chips con cifra y enlace antes de los indicadores, en lugar de la rejilla de seis tarjetas; «Faenas sin permiso» respeta la faena elegida; la tabla de vencimientos lee el estado también por texto; «Próximas mantenciones» reemplaza al gráfico de mantenimiento por tipo.
- **Barra lateral en acordeón y con burbuja en modo icono (`LV-309`).** Un solo grupo abierto a la vez (se recuerda cuál; el de la página activa gana), tres niveles visuales (título de grupo, enlace, zona de administración), ítem activo con `aria-current`, y en modo icono el texto de cada enlace aparece en una burbuja al apuntar o tabular. La animación de altura sólo corre sin `prefers-reduced-motion`.
- **Asistente: tope por hora y mensajes de límite (`LV-308`).** Cada persona puede hacer `AI_ASSISTANT_MAX_PER_HOUR` preguntas por hora (30 por omisión) para no gastar los créditos de prueba de NVIDIA; un 429 o una llave rechazada tienen su propio mensaje en vez del genérico.
- **Rediseño visible (`LV-307`).** Portada de inicio de sesión en dos paneles con una ruta de vuelo y un dron
  animado; indicadores del panel con icono, cifra grande y barra con la meta; tipografía de AeroAcademy
  (Archivo, servida desde el propio servidor) en títulos y cifras; fondo de plano técnico. Lleva `collectstatic`.
- **Datos personales reales fuera del repositorio público (`LV-306`).** Cinco RUT y correos corporativos
  reemplazados por equivalentes ficticios en pruebas, documentos y código; sin cambios de comportamiento.
  El historial de git conserva los originales: limpiarlo es decisión del usuario.
- **Asistente de consulta con IA, prototipo solo para el demo (`LV-305`).** Responde preguntas sobre
  permisos con tres herramientas de solo lectura y sin datos personales. Apagado por omisión y exige
  `DEBUG`: en producción no se enciende. Ver `docs/dev/asistente-ia.md`.
- **Panel lateral rediseñado (`LV-304`).** Fondo con profundidad, ítems con micro-movimiento, ítem activo con
  degradado y halo en su icono, y un tramo de color sobre cada grupo. Sólo CSS: los grupos, los colores por
  sección y el modo icono no cambian. Lleva `collectstatic`.
- **Cada aeronave tiene su dibujo por serie, con hélices que giran (`LV-303`).** Matrice, Mavic, Phantom,
  Elios y uno genérico, en la ficha de la aeronave; el operador y el centro de costo también llevan su
  ilustración. Si se deja una foto con derecho de uso en `static/img/equipment/`, esa foto manda. Lleva
  `collectstatic`.
- **Capa de identidad al estilo de AeroAcademy (`LV-302`).** Láminas con relieve, ilustraciones de drones
  en estados vacíos y portada, cabecera del panel con ruta de vuelo, el recorrido del permiso arriba de su
  ficha y animaciones suaves que respetan «reducir movimiento». Lleva `collectstatic`.
- **La lista de permisos abre con los últimos generados primero (`LV-301`).** Antes salía por número
  ascendente; un orden elegido en la columna sigue mandando.
- **La habilitación escrita en la ficha del operador también cumple (`LV-300`).** «Mavic-Phantom-Matrice /
  Series» cubre un «Mavic 3 Enterprise» (la serie, no cualquier palabra del modelo).
- **Subir la autorización de la DGAC saca las fechas del PDF (`LV-299`).** Un permiso recién solicitado no
  tiene fechas, así que ahora se leen del PDF subido (escrito a mano > PDF > permiso) en vez de pedirlas.
- **«Registro de operaciones» usa los rótulos del portal (`LV-298`).** Fecha, Hora de inicio, Hora de fin,
  Operador y Aeronave (N° de serie), en lugar de los del alta de vuelo de siempre.
- **El panel dice cuándo empieza un permiso aprobado que aún no empieza (`LV-296`).** La faena sale en ámbar
  con «Inicia el dd/mm» y no en rojo con «Ninguno». El conteo de faenas sin permiso no cambia.

- **Aprobar cruza la vigencia con el PDF de la DGAC (`LV-295`).** La autorización se lee: sin fechas en el
  permiso las recibe, con fechas distintas no se aprueba. Y el formulario del permiso resume arriba sus errores.

- **Las fechas de un documento de permiso se toman del permiso (`LV-297`).** Si se dejan en blanco al
  cargar la autorización de la DGAC, la emisión y el vencimiento salen de la vigencia del permiso.

- **Que AeroLink caído se vea, y que el espejo de baterías tenga timer (`LV-294`).** El endpoint de
  baterías de AeroLink respondió `500` en `p340` ocho semanas sin que nadie lo supiera. `sync_batteries`
  ahora registra el fallo **dentro** de su `JobRun` (antes salía sin dejar nada, porque cargaba el
  payload antes de abrir el registro) y entra al vigilante con 48 h. `AEROLINK_*` documentadas en
  `.env.example` y `scripts/activar-sync-baterias.sh` para dejarlo funcionando en la VM.

- **«Vuelos»: los permisos van en una lista desplegable (`LV-293`).** El muro de botones no escalaba;
  ahora es un selector agrupado por faena que abre el registro de operaciones del permiso elegido.

- **Registro de operaciones: botón en la cabecera, entrada principal del menú y equipo del permiso (`LV-292`).**
  El botón se ve junto al título del permiso; «Vuelos» abre una lista que enlaza a cada permiso vigente
  y la pantalla del permiso muestra su responsable y su equipo (operadores y aeronaves).

- **«Vuelos» vuelve al menú lateral (`LV-291`).** Es donde vive el registro de vuelos y el acceso
  a la pantalla de operaciones de cada permiso. «¿Puedo volar?» sigue oculto.

- **Registro de operaciones en el formato de la DGAC (`LV-290`).** Cada permiso tiene una pantalla
  con el encabezado del portal, el alta de una línea (fecha, horas, operador, aeronave por N° de serie),
  la tabla de operaciones registradas y el adjunto del registro de vuelo `.TXT`. Una operación es un
  registro de vuelo: pasa por las mismas reglas, el aviso de jornada y el chequeo prevuelo. Migración
  `compliance/0027` (tipo de documento `flight-log-txt`).

- **«Esperando» en naranja y dos entradas fuera del menú (`LV-284`).** En el panel, la
  faena sin permiso vigente pero con uno esperando respuesta se pinta en ámbar y no en
  rojo. «¿Puedo volar?» y «Vuelos» se ocultan del menú de momento (las pantallas siguen
  accesibles por su URL).

### Added

- **Skills de diseño UI fijadas (`LV-334`).** `ui-ux-pro-max`, `web-design-guidelines` y `bencium-controlled-ux-designer`, revisadas y fijadas a un commit, más la skill propia `diseno-ui` con su verificador de contraste (`.claude/skills/VENDOR.md`). Sin cambios de CSS, plantillas ni tokens.
- **Skill `pendientes-github` (`LV-311`).** Inventario de solo lectura de PR abiertos, ramas fusionadas y worktrees, y la receta para cerrarlos con Opus decidiendo, Sonnet implementando y Haiku revisando; `orquestar` queda alineada.
- **Auditoría atómica con cada cambio, apagada por omisión (`T1.4`, paso 2).** Con
  `AUDIT_FAIL_CLOSED=True`, cada cambio se guarda y se audita en una sola transacción: si el
  registro de auditoría no se puede escribir, el cambio entero se deshace y la persona ve
  «Cambio no guardado» (503). Ninguna mutación queda sin su entrada. Apagado (como llega) se
  comporta exactamente igual que antes; se enciende en la VM tras una semana con el aviso de
  fallos de auditoría en cero.
- **El chequeo prevuelo se puede hacer y firmar antes de volar (`LV-238`).** Hasta ahora
  sólo se abría desde un registro de vuelo ya cargado, así que la firma de un chequeo
  «previo» quedaba con fecha posterior al despegue. Ahora se empieza desde la ficha del
  permiso («Empezar antes de volar»), con una aeronave de su flota y el día previsto; se
  contesta y se firma en el momento, y cuando el vuelo se registre lo adopta. Migración
  `operations/0032`.
- **Skill `/terminar-bloques` (`LV-289`).** Hace todos los bloques pendientes hasta GitHub (rama,
  prueba, gate, PR, CI, fusión) y al final lista lo que falta subir a la VM con los comandos
  justos: sólo los bloques que hacen falta según lo que cambió. Sus scripts viven ahora en el
  repositorio.

### Fixed

- **El orden por columna ya no se pierde ni se ve desordenado (`LV-288`).** Filtrar o buscar
  en una lista ordenada conserva el orden elegido; los vacíos (por ejemplo «Esperando a la
  DGAC») van al final tanto al ascender como al descender; «Estado» de permisos ordena por lo
  que muestra la celda (los «Caducado» ya no se reparten entre los aprobados); y la flecha del
  encabezado queda junto a su rótulo.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Una solicitud de permiso no puede pasar del seguro de sus aeronaves (`LV-287`).** El
  techo de tres meses cede ante el vencimiento del seguro más próximo: el permiso puede
  terminar, como máximo, **el día anterior** (seguro hasta el 21 → permiso hasta el 20). Se
  restringe al guardar con la fecha recomendada, sólo para permisos solicitados; la casilla
  de cada aeronave muestra su «seguro hasta» y la ficha dice la fecha máxima.
- **La revisión meteorológica del expediente es informativa (`LV-286`).** Ya no suma un
  «por confirmar» ámbar en la ficha del permiso ni impide «Completo»: sigue en la lista,
  con su atajo para registrarla, marcada como opcional.
- **El despliegue pasa a ser por tandas (`LV-285`).** Se fusiona bloque tras bloque y se
  despliega una sola vez al terminar, con el seguimiento de lo pendiente en `HANDOFF.md`.
  Regla en `AGENTS.md` y en la skill `/desplegar-p340`, ahora en cuatro bloques cortos.

### Added

- **Ordenar por columna en seis listas más (`LV-280`, segunda tanda).** Asignaciones de
  operador y de aeronave, tipos de documento, reglas de alerta, tipos de habilitación y
  etiquetas del tablero se ordenan con un clic en el encabezado, ascendente y descendente.
- **La hoja SIGO sigue el portal, modalidad por modalidad (`LV-278`, bloque B).** Con las
  capturas del formulario: el **corredor** se declara con «Punto Inicio» y «Punto
  Término» (sin radio ni ancho; si la línea tenía más vértices se avisa y se declaran los
  extremos), el **triangular** y el **cuadricular** con «Vértice 1, 2, 3 (y 4)», y todas con
  tres casillas por eje. Nueva casilla **«Tiempo aproximado de vuelo (minutos)»**
  (migración `operations/0031`) y la altura también en pies.
- **Un fallo al escribir la auditoría ahora se ve (`T1.4`, paso 1).** Si el `AuditEvent` de
  una mutación no se puede escribir, además de la línea de log queda una marca en disco y
  el centro de administración muestra «Escrituras del registro de auditoría» en rojo, con
  cuántos cambios se guardaron sin su entrada y cuándo fue el último. `manage.py
  clear_audit_failure` la da por revisada. Sigue siendo fail-open: no cambia qué pasa con
  la mutación (eso es el paso 2, detrás de `AUDIT_FAIL_CLOSED`).
- **Las cuatro modalidades de área de vuelo de SIGO (`LV-278`, bloque A).** Además de
  Punto Centro, el motor reconoce **Triangular** (3 vértices), **Cuadricular** (4) y
  **Punto Corredor** (un trazado abierto, que antes se descartaba sin aviso). Los
  vértices salen en sentido horario y toda área trae su punto central (el dibujado o el
  calculado), desde el cual se mide el aeródromo. La pantalla de separación dice qué
  modalidad es cada área, qué trae el KMZ y qué falta completar; la hoja lista los
  vértices con botón de copiar. Migración `operations/0030` (`area_modality`,
  `vertices`): las solicitudes anteriores quedan como Punto Centro.
- **Color por capa en el editor geoespacial (`LV-282`).** Cada capa tiene un selector de
  color en el árbol; al recolorear el anillo de una circunferencia su centro lo sigue. El
  color se valida (`#rrggbb`) y se exporta como `<Style>` en línea del KML.
- **Al mover una circunferencia en el editor, su centro la acompaña (`LV-277`).** El pin
  «Centro» se mueve en vivo con el anillo y ambos se guardan juntos (un solo Deshacer).
  Sólo sigue al anillo el punto que está **dentro** del círculo y que el servidor
  emparejaría como su centro; un punto vecino no se toca.
- **Ordenar las listas con un clic en el encabezado (`LV-280`).** Permisos, Vuelos,
  Solicitudes SIGO, Mantenciones, Operadores, Aeronaves y Centros de costo se ordenan
  ascendente/descendente desde la columna, igual que las siete que ya lo hacían. El orden
  de omisión de Aeronaves, Operadores y Centros de costo pisaba el pedido y ahora sólo
  entra si nadie eligió otro.

### Fixed

- **La solicitud creada desde un plan guarda lo que muestra la hoja SIGO (`LV-283`).**
  Sobre un área irregular la hoja mostraba el círculo que la encierra, pero la solicitud
  guardaba el punto dibujado y el radio promedio, y la vista previa mostraba otra versión.
  Ahora las tres usan la misma fila. El radio se redondea al entero más cercano
  (`.5` hacia arriba): 30,5 m se declara como 31.
- **Mover o editar una figura en el editor geoespacial vuelve a guardarse (`LV-277`).**
  La sincronización leía la geometría del grupo de `L.geoJSON`, cuyo `toGeoJSON()` no trae
  `geometry`, y no escribía nada; ahora lee la figura que Geoman realmente edita.
- **La hoja «Datos para SIGO» entrega números cerrados (`LV-279`).** SIGO no acepta
  decimales y la hoja mostraba segundos como `16.48` y la distancia al AMC como `206,8`.
  Ahora segundos y distancia son enteros (.5 hacia arriba, con acarreo al minuto/grado), y
  una casilla en `0` ya no se dibuja como «sin valor» ni pierde su botón de copiar.
- **El panel distingue «Ninguno» de «Esperando» (`LV-281`).** En «Permisos de vuelo por
  centro de costo», una faena sin vigentes pero con un permiso esperando respuesta decía
  «Ninguno» igual que una sin nada. Ahora dice «Esperando» en color de advertencia; la
  fila sigue crítica.
- **El CI vuelve a poder estar verde (`LV-271`).** Llevaba semanas en rojo en cada push
  porque su último paso corría sobre una base vacía, sin migrar. Ahora migra primero, y
  `scripts/verify.ps1` corre ese mismo paso —sobre una base temporal— para que el gate
  local y el CI digan lo mismo.

- **Ningún historial de estados queda huérfano si el guardado falla (`LV-270`, `LV-273`,
  `LV-274`, `LV-275`, `LV-276`).** Antes se escribía antes de guardar el registro: con un
  error en el guardado, el historial decía que el permiso había pasado, por ejemplo, de
  aprobado a denegado mientras la base seguía diciendo aprobado. Ahora se escribe dentro del
  mismo guardado y, si este falla, se deshace con él. Vale para los cinco historiales: el
  permiso de vuelo, la solicitud de vuelo, la mantención, el plan geoespacial y el trámite
  del seguro de una aeronave. Lo mismo vale para lo que se hace junto con el cambio: la
  aeronave ya no puede quedar en «mantención» sin que la mantención se haya guardado, ni un
  plan figurar enlazado a un permiso que nunca tuvo, ni registrarse un movimiento que la
  aeronave no hizo.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Las insignias ámbar dejan de nombrar la utilidad de Bootstrap (`LV-269`).** Diez
  insignias de las listas de aeronaves, operadores, habilitaciones y solicitudes, de la
  puesta en marcha del panel y del editor geo usan ahora los niveles de severidad de la
  aplicación. Se ven exactamente igual en los dos temas.

### Added

- **Skills de flujo para agentes (`LV-272`).** `/abrir-pr`, `/cerrar-tarea`, `/verificar` y
  `/desplegar-p340`: el agente crea, verifica y fusiona sus PR con el CI verde, y el
  usuario sólo despliega en `p340`. Recogen los errores de esta jornada —commits en una
  rama equivocada que nunca llegaron a `main`, y un CI en rojo durante semanas— para que
  no se repitan.
- **Un guardián recorre las rutas y exige permiso en cada vista (`LV-268`).** Toda ruta
  fuera de `admin/` tiene que pedir un permiso de modelo o figurar en una lista de
  excepciones con su motivo; una vista nueva con sólo sesión ya no pasa el gate sin que
  nadie lo note. Es sólo una prueba: no cambia ninguna pantalla.
- **Skill `aerocontrol` para agentes (`.claude/skills/aerocontrol/`).** Resume `AGENTS.md`,
  las lecciones operativas, el despliegue a `p340` y el rumbo a 1.0 en un `SKILL.md` corto con
  referencias que se cargan solo cuando hacen falta, y trae `scripts/plan_query.py`, que
  consulta `MASTER_PLAN.md` (`--pending`, `--id`, `--summary`, `--ghosts`) sin leerlo entero.
  Reconoce el estado `🔶` (a medias) —sin él las filas como `LV-218` quedaban
  invisibles para `--pending`— y no toma un sub-ítem (`LV-168b`) por una fila fantasma.
  Es una vista derivada: manda `AGENTS.md`. El `.gitignore` deja de excluir
  `.claude/skills/` y sigue excluyendo el resto de `.claude/`.
- **`HANDOFF.md` vuelve a ser corto.** Tenía 3261 líneas de historia acumulada; ahora
  trae sólo la entrada vigente (qué corre en `p340` y qué falta), el índice de punteros y
  un aviso de que cada despliegue deja una entrada nueva al principio. Lo anterior se
  movió **sin cambiar una línea** a `docs/dev/handoff-archive.md` (comprobado: ninguna
  línea del original se perdió).
- **El inventario `UX-nn` de `docs/ux-ui-plan.md` dice lo que el código hace.**
  Verificadas contra el código y sus pruebas: `UX-02` ✅; `UX-11` ✅ en selección y
  exportación (archivar y resolver en lote no existen); `UX-01`, `UX-03`, `UX-04` y
  `UX-05` 🔶 con lo que falta y su condición de cierre; `UX-30` ⛔ a la espera del texto
  de la DAN 151 Ed. 4.
- **Las tablas se ordenan por columna, se acomodan y se guardan como vistas
  (`UX-07`, `UX-09`, `UX-12`).** Las 16 listas de la aplicación pasan ahora por
  un mismo componente. Con eso: **ordenar apretando el encabezado** —que no
  existía en ninguna—, **esconder las columnas que uno no usa**, y **guardar un
  filtro con nombre** que aparece como pestaña sobre la tabla ("Seguros
  vencidos", "Credenciales a 60 días"), propia o compartida con todos. Cada
  persona tiene sus columnas y sus vistas; compartir una vista es ofrecerla, no
  cederla: la borra quien la creó. De paso, siete listas que se escribían la
  tabla a mano ganan la **selección múltiple** que ya tenían las demás — sus
  filas estaban preparadas y les faltaba sólo la barra. **El orden se ofrece
  únicamente donde corresponde a lo que la celda muestra**: no se puede ordenar
  por "Entidad" en alertas, porque ahí el orden sería por identificador interno,
  o sea azaroso con aspecto de orden.
- **El número del permiso se toma de la autorización de la DGAC (`LV-231`).**
  Pedido del usuario: es siempre el mismo PDF y trae el número escrito, así que
  transcribirlo a mano era abrirle la puerta a un error en un dato que va a la
  autoridad. Ahora la ficha lo **propone**, rotulado con su procedencia, y se
  escribe sólo al confirmarlo — nunca solo, porque leer un PDF es heurística y un
  número equivocado escrito por la máquina nadie lo revisa. Si no se puede leer,
  o si el PDF trae dos números distintos, no propone nada y la casilla se teclea
  como siempre.
- **La región y la comuna de un permiso dicen de dónde salieron (`LV-220`).**
  Cuando se deducen de las coordenadas del plan, la ficha lo advierte con el
  mismo aviso de la BCN que ya usa la hoja SIGO; una escrita del papel de la DGAC
  no lleva aviso. Antes eran indistinguibles, y la capa administrativa está
  simplificada a ~111 m: cerca de un límite devuelve la comuna vecina. Corregir a
  mano una región deducida **le quita el aviso**, porque después de esa
  corrección ya no es deducida. Los permisos cargados antes de esto quedan sin
  marca —"no se sabe"— y se ven como siempre: inventarles una procedencia sería
  el mismo defecto al revés.

- **El informe mensual RPA se ve dentro de la aplicación (`R3`).** Las cinco
  hojas A4 del documento que se emite a la DGAC —portada, resumen ejecutivo,
  permisos, cobertura por Centro de Costo y plan de normalización— salen de las
  plantillas del diseño con el que se emitió el de agosto, y no de una
  reinterpretación. La pantalla dibuja el **payload congelado** del período
  cuando hay un `ReportRun`, y una vista previa en vivo cuando todavía no lo
  hay; el aviso de arriba dice cuál de los dos se está mirando, porque en el
  papel los dos son idénticos y un borrador firmado como emitido es el peor
  resultado posible. **Lo que no tiene dato sale en ámbar punteado y nunca como
  cero**, que es la regla que manda sobre todo el informe: un cero afirma ("hay
  cero") y la ausencia no afirma nada. Entra al menú el mismo día que gana
  pantalla, y exige `reporting.view_reportrun` — nombra cada faena y si está
  habilitada para volar.
- **Las listas dicen cuántos registros hay, y se puede exportar lo marcado.**
  La paginación desaparecía con una sola página, así que una lista de ocho filas
  no decía si eran ocho de ocho o **ocho de doscientas filtradas** — y es la
  lista corta la que más invita a creer que se está viendo todo. Ahora cada lista
  paginada muestra "mostrando N–M de T". Y se puede **marcar filas por casilla y
  exportar sólo esas**: la selección es explícita, nunca inferida por fecha ni
  por regla, y la barra aparece sólo cuando hay algo marcado.
- **La fila se apila como tarjeta en el teléfono.** La lista de aeronaves medía
  **900 px de tabla dentro de un contenedor de 356** en una pantalla de 390:
  leer una fila en faena obligaba a arrastrar de lado, con guantes, y volver a
  empezar en la siguiente. Ahora cada fila se apila con el nombre de su columna
  delante de cada dato, y no hay desplazamiento horizontal. En escritorio no
  cambia nada.
- **Las filas se pueden ver compactas.** Un botón junto al del tema alterna
  entre cómoda y compacta, y recuerda la elección de cada persona. Sólo cambia
  el espacio: bajar además el cuerpo de letra habría hecho que "compacta"
  significara también "más difícil de leer".
- **Un solo tamaño de título en toda la aplicación.** Había ocho formas de
  escribir el encabezado de página repartidas en 59 pantallas, así que el título
  cambiaba de tamaño al navegar y hacía dudar de si se había cambiado de
  sección. Los 28 iconos del menú pasan además a un solo archivo, referenciados
  por nombre.
- **El informe cuenta bien los registros que ya terminaron (`LV-189`).** Un
  documento colgado de una aeronave retirada, o de un permiso caducado, seguía
  contando en el cumplimiento de su faena: se excluían los archivados, no los
  terminados, y son cosas distintas — una aeronave `retired` sigue activa en la
  base. Contar lo que terminó hace que el porcentaje baje para siempre por una
  decisión correcta. ⚠️ **Esto mueve las cifras del informe de cumplimiento**,
  igual que el arreglo anterior de la atribución por faena.
- **La región del permiso se deduce de las coordenadas, y dice que se dedujo
  (`LV-220`).** Presentar una región derivada con el mismo aspecto que una
  declarada es peor que dejarla vacía: quien lee la ficha para llenar el SIGO no
  podría distinguir el dato del papel de una inferencia. Va con su propio rótulo
  y con el aviso de la BCN, sólo cuando no hay dato declarado, y fuera de la
  cobertura cartográfica vuelve a decir "sin informar" en vez de adivinar.
- **El informe se congela solo y se aprueba a mano (`R5`).**
  `manage.py generate_monthly_report` deja el borrador del período con sus
  cifras fijas, para que quien firma llegue a una pantalla quieta en vez de a
  una vista previa que se mueve mientras la lee. **Congela y no aprueba**:
  aprobar es un acto de una persona —el informe va firmado ante la DGAC— y un
  trabajo nocturno que aprobara estaría firmando en nombre de alguien. **Es
  idempotente**, que es lo que le permite ser un timer: correrlo dos veces no
  crea dos informes. `--force` **emite la revisión siguiente y nunca
  sobrescribe**; las anteriores quedan marcadas como reemplazadas, no borradas,
  porque lo que se envió sigue siendo evidencia — y quién aprobó la revisión 0
  sigue siendo un hecho después de que exista la 1. La narrativa **viaja** a la
  revisión nueva: si las cifras se corrigen los hallazgos pueden quedar
  desactualizados, pero borrarlos obliga a reescribir de cero y ahí nadie nota
  que uno dejó de ser cierto. Aprobar cierra el informe y una corrección nace
  como revisión.
- **La pantalla de acceso dice qué hacer, y el bloqueo se explica.** Tras cinco
  intentos fallidos la cuenta queda retenida quince minutos, y hasta ahora eso
  devolvía **un 403 pelado en inglés** mientras el formulario decía "probá de
  nuevo" — justo lo que no funciona y lo que reinicia la espera. Ahora hay una
  pantalla propia que dice qué pasó, **cuánto dura** (leído del ajuste, no
  escrito a mano) y que la retención es sobre el nombre de usuario y no sobre el
  equipo, así que cambiar de computador no la levanta. El acceso gana además:
  **mostrar/ocultar la contraseña** y **aviso de Bloq Mayús** —las dos causas
  más comunes de gastar intentos, y con el bloqueo a los cinco eso cuesta la
  mañana—, una línea de ayuda que dice a quién pedirle el reinicio (no hay
  recuperación por cuenta propia), y **a qué instancia estás entrando**: la
  demo, el respaldo y producción tienen la misma cara, y cargar evidencia en la
  máquina equivocada es la peor equivocación posible de esa pantalla. Se quita
  el eslogan que estaba impreso **dos veces**, palabra por palabra.
- **El informe trae la tabla permiso a permiso y sus semáforos (`R4`).** La
  página 3 lista cada permiso con su folio JEJ, su número DGAC, la faena, los
  operadores designados, las aeronaves, la vigencia y los días que le quedan; la
  página 4 gana el **próximo vencimiento** de cada faena con sus días, y la
  concentración operacional deja de estar pendiente. **Los vigentes y las
  solicitudes en trámite van en dos bloques separados**: una solicitud no
  habilita a volar, y una tabla que los junte lo sugiere — sus días son un guion
  y nunca un cero, porque un cero se leería como "vence hoy". El semáforo del
  permiso corta en **30/60 días** y no en los 7/15/30 de los documentos, porque
  una renovación exige carta nueva del mandante y el aviso arranca a los 45; los
  **nombres** son los mismos niveles de severidad que ya usa el resto de la
  aplicación, así que el rojo significa lo mismo en la bandeja, en el panel y en
  el papel. El semáforo de una faena es **el peor** de sus habilitantes, nunca
  el promedio, y una faena sin permiso vigente es lo peor de la escala y no la
  ausencia de una. Y la tarjeta de "por vencer" pasa a contar **60 días**, que es
  lo que el informe emitido cuenta: hasta ahora se rotulaba por lo que medía —30—
  porque relabelarla habría sido inventar el dato.
- **La narrativa del informe se escribe dentro de la aplicación (`LV-227`).** Los
  dos bloques que el informe emitido trae redactados y que cambian todos los
  meses —los hallazgos y la observación del período— se guardan en el informe y
  se editan en un formulario. **No es un editor de plantillas**, y la distinción
  es la fila entera: las cifras no están ahí porque salen de la base, y corregir
  una cifra es corregir el dato. Si el formulario pudiera tocarlas, el informe
  dejaría de poder afirmar de dónde viene cada número, que es la garantía que lo
  hace firmable. Un hallazgo es **un juicio sobre** las cifras —"la renovación
  exige una nueva carta del mandante, cuya gestión debía haber comenzado ya"— y
  no se deriva de ninguna columna: lo escribe quien firma. Escribir necesita un
  informe donde guardar, así que aparece antes un botón que **congela el
  borrador del período**; es un paso explícito y no un efecto secundario de
  teclear el primer hallazgo, porque congelar es lo que separa "esto se mueve
  con la base" de "esto es el informe de agosto". **Un informe aprobado no se
  edita**: es el documento que se envió, y una corrección nace como revisión
  siguiente.
- **El informe cuenta el padrón que existía al corte, no el de hoy.** La función
  que da flota, seguros y credenciales recibía la fecha de corte y la usaba sólo
  para comparar vencimientos: la **población** era siempre la actual. Medido en
  producción, el payload de agosto devolvía 42 operadores y el informe emitido a
  la DGAC decía 41 — y uno generado en diciembre habría dado otra cifra más, que
  es justo lo que congelar el dato viene a evitar. **El panel no cambia**: con la
  fecha de hoy la condición es verdadera para toda fila, y una segunda función
  "igual pero con corte" es cómo el panel y el informe empiezan a discrepar.
  ⚠️ Lo que el corte **no** hace: no reconstruye el padrón de esa fecha, sólo
  deja de contar lo que todavía no existía. Sin historial de archivado no hay
  más, y hay un test que fija ese límite para que nadie lo lea de más.
- **El informe distingue una fecha ausente de una vencida.** Los "8 sin
  credencial vigente" del informe emitido eran **7 sin fecha cargada más una
  vencida**, y no se arreglan igual: una es cargar un dato que nadie ingresó, la
  otra es un trámite ante la DGAC. Sumadas, la cifra no dice a quién llamar — y
  encima no conversa con el resto del documento, porque una fecha ausente no
  genera alerta ni aparece en la lista de vencimientos. El panel ya hacía esta
  distinción; el informe la heredaba sumada.
- **Todo lo que se imprime deja de llevar el menú encima (`UX-06`).** El árbol
  tenía **cero** reglas `@media print`, así que cualquier impresión salía con la
  navegación entera arriba y el contenido estrujado en la columna que le dejaba
  la barra lateral. Ahora la navegación, los diálogos y los botones no se
  imprimen; ninguna fila de tabla se parte entre dos páginas y el encabezado se
  repite arriba de cada una; los fondos de las insignias de estado sobreviven,
  que es lo que distingue un "Vencido" de un "Vigente" en papel. Y sale un
  **sello de generación** —de qué pantalla, de qué servidor, cuándo y quién—,
  porque un papel que circula en una reunión sin eso no se contrasta con nada, y
  las cifras de cumplimiento cambian todos los días.
- **La severidad es un token, en cinco niveles (`UX-01`, `UX-03`).** Reutiliza
  los valores que `LV-D10` ya había medido para AA, y las clases nuevas **no
  llevan `!important`**. `UX-03` alinea las cifras con `tabular-nums`.

- **`manage.py check_email`: probar que el correo sale, no suponerlo (`LV-119`).**
  `manage.py check` pasa con el tubo cortado, que es cómo `p340` corrió meses
  imprimiendo cada notificación en el log. El comando nuevo informa la
  configuración —**nunca la contraseña**, sólo si está y cuántos caracteres
  tiene—, abre la conexión SMTP para probar host, puerto, TLS y credenciales, y
  con `--to` envía un mensaje real: un servidor puede autenticar y negarse a
  retransmitir con esa dirección de remitente, y eso sólo se ve enviando. Cada
  error nombra la variable que hay que revisar, y sale con código distinto de
  cero para que un paso de despliegue pueda apoyarse en él. Entra `EMAIL_USE_SSL`
  para el 465 con SSL implícito, que no tenía variable. **El correo sigue sin
  salir hasta que las credenciales estén en el entorno de `p340`**: el
  procedimiento quedó en `HANDOFF.md`.
- **"Solicitudes SIGO" sale del menú (`LV-150`, paso 1).** Desde que los datos de
  SIGO se leen y se copian en la ficha del plan, con una sola circunferencia no
  hay nada que separar y la lista era una pantalla a la que se llegaba sin tener
  nada que hacer en ella. **Nada se borra**: la vista, la URL y los permisos
  siguen enteros, y se llega igual desde el panel, desde el expediente del
  permiso y desde la ficha del plan, que gana un enlace contextual — "N
  solicitudes de este plan" — con un filtro nuevo por plan en el listado.
  Reversible descomentando una línea. Si en un mes aparece al menos una
  solicitud creada, el retiro se revierte en vez de avanzar.
- **"Datos para SIGO" se copia con un botón (`LV-149`).** Cuando el KMZ trae una
  sola circunferencia —el caso normal— la tarjeta deja de ser una tabla de seis
  columnas y pasa a ser una hoja de campo: área, comuna, provincia, región,
  latitud y longitud partidas en grados/minutos/segundos/hemisferio, radio,
  aeródromo y distancia, cada una en su caja rotulada y con un botón que la
  copia. Con varias circunferencias la tabla se queda —ahí la pregunta es cuál
  separar— y el botón entra sólo en la celda de coordenadas. Los tres avisos de
  honestidad (aeródromo propuesto, cartografía BCN referencial, círculo
  envolvente) siguen en las dos formas, palabra por palabra. Requiere
  `collectstatic` al desplegar.
- **La ficha del plan geoespacial dice de qué faena y de qué archivo es
  (`LV-149`).** El encabezado es más chico y muestra el código del centro de
  costo y el nombre del KMZ; el título guardado **no** se reescribe, así que un
  plan cuyo título escribió una persona lo conserva entero. El permiso enlazado
  pasa a ser un enlace. En el listado la segunda columna muestra el nombre del
  archivo y se puede buscar por él.
- **Informe de catastro de flota y personal (`LV-145`).** "Padrón → Informe de
  catastro": las dos tablas base —aeronaves y operadores— con la **fecha de corte
  declarada**, en pantalla, PDF con membrete, Excel y CSV. Filtros por centro de
  costo y estado, con la opción de incluir retiradas y archivadas. Cuando un
  filtro por faena deja fuera lo no asignado, el informe **dice cuánto**: el
  centro de costo es opcional en los dos modelos, así que filtrar escondía filas
  sin avisar. La pantalla muestra exactamente las celdas que imprime el papel.
  Exige los dos permisos de lectura (aeronaves **y** operadores), porque el
  documento lleva las dos mitades. Sin correo ni teléfono de las personas: se
  pidió el catastro, no una lista de contactos.
- **Los PDF llevan el membrete corporativo JEJ (`LV-144`).** Logo, azul de marca
  `#1E418C` (PANTONE 661 C), Helvetica, y un pie con la razón social, la dirección
  y "Página X de Y". El membrete es un helper compartido (`apps/core/branding.py`
  y `apps/core/pdf.py`) y el Reporte de cumplimiento es su primer consumidor: el
  mobiliario cambió y el contenido no, salvo la línea "Generado:" del cuerpo, que
  se fue porque el membrete ya imprime esa fecha en todas las páginas. En la tabla
  por centro de costo las cuatro columnas de vencimiento se pintan con los mismos
  colores que el panel. El correlativo `J.E.J. N° 00x-26` **no** se inventa: lo
  asigna una persona, así que el PDF lleva una referencia derivada y rotulada
  (`Ref. CUM-20260826`). El logo se lee del disco y nunca por URL, y si el archivo
  falta el informe sale igual con la razón social en su lugar. Requiere
  `collectstatic` al desplegar.
- **La causa de una no conformidad ahora se puede contar (`LV-127`).** Además del
  texto libre —que es lo que lee un auditor y se queda— hay una **categoría de
  causa raíz**: persona, procedimiento, equipo, material, entorno, planificación,
  información, y "sin determinar" como valor de partida. Sin ella, "¿de qué se
  repiten nuestras no conformidades?" sólo se responde leyéndolas todas, y por eso
  no se responde. Migración `compliance.0022`.
- **El número de serie, en la lista de aeronaves (`LV-126`).** Debajo de la
  matrícula y el modelo. La matrícula la ponemos nosotros; el serial lo pone el
  fabricante y es con el que la aeronave aparece en la garantía, en el registro
  de la DGAC y en las carpetas del repositorio documental.

### Fixed

- **Los avisos al grupo Dirección se perdían si un miembro no tenía correo
  (`LV-267`).** Bastaba una persona sin correo en el grupo para que el vigilante de
  trabajos, la verificación de respaldos, el informe ejecutivo y otros cuatro
  avisos no le llegaran a nadie. Ahora se descarta sólo a quien no tiene correo.
- **El resumen de vencimientos ya no salta a las faenas sin responsable
  (`LV-267`).** Su aviso llega al grupo Dirección, con una línea que pide asignar
  un responsable.
- **El escalamiento por carta del mandante avisa por correo (`LV-267`).** Los
  permisos que vencen en 15 días o menos sin la carta se informan a Dirección; el
  trabajo queda registrado y lo supervisa el vigilante.

### Added

- **«Revisar antes de emitir» en el informe mensual (`LV-265`).** Avisa, sólo en
  pantalla, de un permiso vigente cuya faena no sale en la tabla de cobertura, de
  faenas nombradas en el texto escrito que no existen en el informe, de la
  observación o los hallazgos sin redactar y de un cambio en el total de Centros de
  Costo contra el mes anterior. No bloquea aprobar.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Una faena cerrada o sin operación no entra en los registros (`LV-266`).** La
  regla era distinta en cada pantalla; ahora hay una sola definición para la
  cobertura de permisos, el cierre mensual y «¿Puedo volar?». El resumen de
  vencimientos deja de escribirle a las faenas con el contrato cerrado.
- **Las confirmaciones preguntan una sola vez (`LV-264`).** «Aprobar» el informe
  mensual, «Archivar» y el resto de los botones que piden confirmación mostraban
  la pregunta dos veces, y la segunda aparecía aun después de cancelar la primera.
- **El informe mensual y el Dato Ejecutivo se descargan en PDF (`LV-263`).** Botón
  «Descargar PDF» en las dos pantallas: abre el diálogo de impresión, donde se elige
  «Guardar como PDF», y el archivo se propone con el código del informe. Además el
  informe impreso dejó de salir con una primera página vacía y una última con sólo
  el sello (7 páginas para un documento de 5), y el Dato Ejecutivo vuelve a caber
  en una hoja.
- **Cierre mensual: los registros operacionales y la revisión del mes, en una
  pantalla (`LV-262`).** Una fila por faena con los registros del mes por tipo —y
  cuáles faltan—, para cargarlos desde la misma fila y marcar «Cumple» o «No
  cumple». Marcar «No cumple» abre sola la no conformidad. Funciona aunque no haya
  vuelos registrados en la aplicación, que es la situación de hoy. El menú de
  Cumplimiento tiene una entrada menos.
- **El informe mensual es más corto y dice primero lo importante (`LV-260`).** La
  hoja de resumen abre con la conclusión —qué faenas no pueden volar, qué permiso
  vence primero, qué espera a la DGAC— y cuatro indicadores cuyo color depende de
  su valor. La hoja de permisos ya no repite esas cifras, la cobertura por faena y
  el plan comparten hoja cuando caben, y el plan se lee en una franja de cuatro
  fases. Con los datos de hoy el informe pasa de 6 hojas a 5, sin sacar nada del
  papel.
- **La verificación del código tarda 3 minutos en vez de 19 (`LV-256`).** Las
  pruebas corren en paralelo, una por núcleo. No cambia nada de la aplicación: es
  la herramienta con la que se comprueba cada cambio antes de publicarlo, y cuesta
  menos minutos del servicio de integración continua, que estaba cerca de su tope
  mensual.

### Fixed

- **Pasar el mouse por una fila roja ya no la vuelve gris (`LV-261`).** La fila se
  oscurece en su mismo rojo, entera, en el panel y en las listas con borde de
  severidad.
- **El modo oscuro se lee bien (`LV-259`).** El Dato Ejecutivo salía con el texto
  casi invisible en modo oscuro. También se corrigieron el botón «Archivar» y los
  ✓/✕ del expediente en oscuro, las insignias amarillas con letra blanca, y los
  colores más claros del informe impreso. Se midieron 16 pantallas en los dos temas:
  ningún texto queda por debajo del mínimo de legibilidad.
- **Un permiso aprobado que todavía no empieza ya no cuenta como vigente (`LV-258`).**
  La tabla por faena del panel y del informe lo sumaba, así que una faena cuyo único
  permiso arranca la semana próxima aparecía con permiso y no entre las que no
  pueden volar. Se notó porque el informe decía 12 vigentes en una fila y 11 en el
  total.
- **«¿Puedo volar?» juzga todo con la misma fecha (`LV-257`).** La comprobación
  de habilitación por modelo usaba el día real aunque se preguntara por otro. Hoy
  no cambiaba nada en pantalla, que siempre pregunta por hoy. Y cinco pruebas que
  fallaban solas según el día (cuatro cada fin de mes, una a partir de febrero de
  2027) quedan fijas.
- **«Archivar» se ve como lo que es (`LV-255`).** En las fichas de permisos y de
  planes geoespaciales el botón iba en gris, como «Volver»; ahora va en rojo, como
  en el resto de las fichas.
- **Las listas más usadas reparten bien sus columnas (`LV-254`).** Planes
  geoespaciales, vuelos, no conformidades, documentos y mantención dejan de repartir
  el ancho por contenido: los folios, las fechas y los códigos de faena ya no se
  parten, y el texto largo se lleva el espacio. En la **lista de permisos**, la
  columna de operadores había quedado **sin ancho** con el cambio de `LV-246`; ahora
  tiene el suyo, y la fila muestra tres nombres y «+N más» (la nómina completa sigue
  en la ficha y al pasar el ratón). **Mantención**, la pantalla de inicio del rol
  Mantenimiento, gana lo que las demás listas ya tenían: búsqueda mientras se
  escribe, selección múltiple, columnas ocultables y la vista de tarjetas en el
  teléfono. Documentos marca en rojo lo vencido también en la lista. Y cuando un
  filtro no encuentra nada, estas listas ofrecen quitarlo en vez de decir que no hay
  registros.
- **Una sola forma de decir «vencido» (`LV-253`).** Pólizas, credenciales,
  habilitaciones, pruebas de conocimientos y documentos vencidos se marcaban con el
  mismo rojo que «Rechazado» o «Insuficiente». Ahora todos llevan la misma insignia
  con **⚠**, la del panel. Y la ficha del operador **avisa cuando su credencial DGAC
  venció** — hasta ahora sólo lo decía la lista.
- **Los mensajes de error salen en rojo (`LV-252`).** Los 32 avisos de error de la
  aplicación se mostraban sin color: la clase que los pintaba no existe. También: la
  lista de mantención hacía una consulta por fila, y el panel calculaba «y N más» con
  un número fijo en vez del real.
- **El informe mensual es más corto: la sección de permisos cabe en una hoja
  (`LV-248`).** La tabla dice ahora «4 operadores» en vez de listar cada nombre, y la
  nómina completa va a un anexo al final — nada sale del papel. El ciclo de cuatro
  pasos del permiso pasó a ser una nota breve en el resumen. Y lo que de verdad
  alargaba la tabla era un error de estilo: el folio se partía en dos líneas porque
  la letra salía más grande de lo que el diseño pedía. Con los datos de hoy el
  informe queda en 5 hojas más el anexo, y se corrigió de paso un caso límite en que
  el bloque de cierre de la sección podía quedar recortado sin aviso.
- **Cuatro defectos del informe mensual (`LV-247`).** Emitir una revisión para
  corregir una cifra **borraba las acciones** ya escritas. El Dato Ejecutivo titulaba
  «Vencimientos próximos 60 días» sobre filas que cuentan lo **ya vencido**. Su hoja
  no tenía formato de página —usaba un estilo que no existía— y salía como texto
  suelto. Y un comentario del código describía un estado de hace semanas.
- **Lo vencido se ve, y en rojo (`LV-246`).** Tres pedidos del mismo día. En el
  panel, las **faenas sin permiso vigente van primero** y en rojo, con una tarjeta
  nueva que las cuenta: es el mismo indicador que el informe mensual firma, y hasta
  ahora sólo existía en el papel. La fila que debía destacarlas **nunca se había
  pintado**: usaba una clase de estilo que no existe. En la lista de permisos, un
  permiso caducado dejó de verse en el mismo ámbar que uno «Solicitado»: ahora dice
  **«⚠ Caducado» en rojo**, incluido el que venció anoche y el trabajo nocturno
  todavía no cerró. La lista se reparte mejor (los folios y las fechas ya no se
  parten en dos líneas). Y un plan geoespacial aprobado cuyo permiso caducó muestra
  **«⚠ Permiso vencido»** en la lista y en su ficha.

### Added

- **Ver qué cambió entre dos informes (`LV-251`).** El botón «Ver los cambios»
  compara el informe con su revisión anterior —qué se corrigió— o con el del mes
  anterior —cómo se movió la operación—: los 18 indicadores con su diferencia, los
  permisos que entraron y salieron, y el texto escrito que cambió. Compara los
  informes tal como quedaron congelados, así que lo que muestra es lo que cada uno
  dijo cuando se emitió. Era la mitad pendiente de un pedido del 8 de septiembre.
- **El borrador del informe mensual se congela solo el día 1 (`LV-250`).** Hasta
  ahora había que hacerlo a mano. Queda listo para instalar el trabajo programado
  que lo deja con las cifras fijas —sin aprobarlo: la firma es de una persona— y
  el vigilante de trabajos avisa si un mes no corrió. La hora está elegida para
  que el reloj en UTC del servidor no congele el mes equivocado.
- **Los textos fijos del informe mensual se editan desde la app (`LV-249`).** La
  portada, las fases del plan de normalización y la matriz de exigibilidad estaban
  escritas en el código —la matriz decía «SEP–DIC» a mano, así que en enero habría
  quedado vieja— y cambiar una coma exigía un despliegue. Ahora hay una pantalla
  «Textos del informe», con el mismo permiso que la narrativa. Las columnas de la
  matriz salen de las fases: agregar una fase agrega su mes. **Un informe ya
  emitido no cambia** al editar: estos textos se copian al informe cuando se
  congela, que es lo que lo vuelve un documento controlado.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Dependencias al día: Django 6.1.1, crispy-bootstrap5 2026.9, pytest-django
  4.14.0 y reportlab hasta la 6 (`LV-244`).** Las cinco ramas de Dependabot que
  estaban abiertas, resueltas de una. Dos de ellas **no se podían mergear**: eran
  de antes de la tanda de septiembre y su diff revertía trabajo — bajaban Django a
  6.0.7 y borraban dependencias añadidas después. Se tomó sólo la subida de
  versión de cada una. `ruff` se queda en 0.15.22 a propósito: la 0.16 amplió las
  reglas por defecto y trae 480 hallazgos, de los cuales 268 son el patrón normal
  de un modelo Django. Es una decisión de política de linting, no un bump, y queda
  anotada para tomarla aparte.

### Fixed

- **Una faena sin registros ya no dice «todo al día» (`LV-243`).** Al elegir una
  faena administrativa en el filtro, las tarjetas mostraban «0/0 · todo al día»:
  con nada que contar no hay nada vencido ni sin fecha, así que la tarjeta caía a
  la frase de cierre y **declaraba cumplimiento sobre un conjunto vacío** — en la
  tira que existe para contestar «¿puedo operar hoy?». Ahora dice «sin registros».
  Cuando sí hay registros y sí están todos al día, se sigue diciendo.
- **Las cifras del panel ahora llevan al trabajo que anuncian (`LV-242`).** Decía
  «1 vencido» y el clic traía las dieciséis aeronaves, así que el número informaba
  y no servía: el filtro por vigencia no existía en ninguna de las dos listas.
  Ahora la tarjeta lleva exactamente a los que contó — y el criterio vive en un
  solo lugar, para que la lista no muestre cinco donde la tarjeta dijo cuatro. Con
  eso, tres arreglos de la misma familia: «Abrir» en la bandeja abre **la alerta**
  y no el listado entero (las veinte filas apuntaban a la misma página), la lista
  de vencimientos **dice cuántos esconde** cuando se corta en diez, y la tabla por
  faena muestra **la fecha del próximo vencimiento** — un dato que ya se calculaba,
  que el informe dibuja hace meses y que el panel descartaba, siendo el que dice
  cuál renovar primero.
- **Lo vencido se contaba mal, y por eso el panel se veía limpio (`LV-241`).**
  Pedido del usuario mirando la pantalla: una faena tenía dos documentos atrasados
  en la lista de vencimientos y su fila de la tabla de permisos estaba **entera en
  guiones**. La causa no era un rótulo: la columna «Vigencia pasada» contaba sólo
  los permisos *aprobados* con fecha pasada, y el trabajo nocturno los pasa a
  *caducado* cada noche — así que **el permiso vencido salía del conjunto antes de
  que nadie lo viera**, y la faena cuyo único permiso caducó desaparecía de la
  tabla. Ahora se cuentan los dos hechos y siguen separados, porque se arreglan
  distinto: un aprobado sin cerrar delata que el cron no corrió; un caducado del
  mes es trabajo de renovación. **El porcentaje no cambia**: el denominador sigue
  siendo los permisos vivos, así que la cifra que va firmada a la DGAC mide lo
  mismo que ayer y lo vencido se ve al lado, no dentro.
- **Las tarjetas del panel ya no muestran un número sin decir de qué es
  (`LV-241`).** Se leía *"13/14 · **1** · 2 vencen en 30 días"*. Tres de las cuatro
  tarjetas no tenían rótulo para su faltante, así que cuando ese faltante no era
  ninguno de los casos con nombre —vencido, sin fecha, esperando— el número salía
  mudo. En permisos ese 1 era uno **aprobado que todavía no empieza**, un dato que
  se calculaba desde hace semanas y que ninguna pantalla dibujaba.
- **El correo diario avisaba de dos de seis fuentes (`LV-240`).** El seguro JAC, la
  credencial DGAC, la prueba de conocimientos y la vigencia del permiso salían en
  el panel y **no** en el correo, porque cada uno tenía su propia forma de juntar
  lo que vence. La que se quedaba corta era la única que va a buscar a la persona:
  el panel hay que abrirlo, el correo llega. Hoy no se notaba porque todavía no
  sale correo de la VM — se habría notado el día de encender el SMTP. De paso el
  correo hereda tres reglas que le faltaban: no repite lo que ya se revisó y se
  cerró (decisivo en algo que llega **cada mañana**), no avisa por equipos dados de
  baja, y de la prueba de conocimientos toma sólo la última de cada persona.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **El plan geoespacial abre en satélite (`LV-239`).** Pedido del usuario: el área
  de un plan es terreno —un tranque, una ladera, un rajo— y sobre el callejero la
  circunferencia queda flotando en blanco, así que había que cambiar de capa antes
  de poder mirar nada, todas las veces. El callejero sigue a un clic. De paso deja
  de depender del **orden** de la lista de proveedores: cuál capa sale al abrir
  era un efecto de qué entrada iba primero en la configuración, y ahora está
  marcado explícitamente — reordenar esa lista ya no cambia en silencio lo que ve
  el operador.
- **El panel deja de pagar por trabajo que nadie mira: de 58 consultas por carga
  a 48 (`LV-237`).** La pantalla dice exactamente lo mismo; lo que cambia es lo
  que cuesta abrirla, y se abre en cada inicio de sesión. Cuatro cosas, y tres
  son la misma historia: **una sección se retira de la pantalla y su cálculo se
  queda vivo**, porque mirando la pantalla no se nota. (1) El **pronóstico del
  tiempo**, cuya tarjeta el usuario mandó retirar hace un mes (`LV-216`): se
  borró de la plantilla y la vista siguió calculándolo en cada carga —permisos
  con coordenadas, sitios, el plan geo ligado y la posible salida al proveedor—
  para un contexto que ya nadie leía. (2) Los **dos gráficos** que `LV-89` había
  retirado, que seguían agregándose y viajando al navegador sostenidos por un
  test que los usaba como evidencia. (3) El **número de permisos vigentes**,
  calculado dos veces para dibujarlo dos veces a cien píxeles de distancia. Y
  (4) la consulta de alertas resueltas, que **no tenía cota ninguna**: traía toda
  la historia de la operación a memoria en cada login para filtrar una lista de
  diez filas, así que su costo crecía para siempre sin que se notara en pantalla.
  Ahora se pregunta sólo por lo que se va a mostrar. Nada de esto cambia una
  cifra: lo que el panel decía ayer es lo que dice hoy. La fila deja además un
  **techo de consultas sobre la vista entera** —había techos sobre funciones
  sueltas y ninguno sobre el panel—, que es lo que habría delatado el clima el
  mismo día en vez de un mes después.
- **La tarjeta "Esperando SIGO" dice cuánto lleva esperando la más antigua
  (`LV-237`).** Decía "3", y había que bajar tres bloques de la pantalla para
  saber si eran de ayer o de hace dos meses — que es la única parte que decide si
  hay que llamar a la DGAC. El dato se calculaba desde `R9.6`, tenía sus pruebas
  y ninguna plantilla lo dibujaba; ahora se lee al lado del número, sin costar
  una consulta.
- **Una faena con contrato cerrado sale del indicador de cumplimiento
  (`LV-236`).** Pedido del usuario mirando el panel: eran siete faenas cerradas
  ocupando la tabla con "Ninguno". No era sólo ruido de pantalla — esas filas son
  el universo del indicador **que va firmado a la DGAC**, así que cada faena
  terminada empeoraba una cifra de cumplimiento por una operación que ya no
  existe. La regla no admite excepción, por decisión del usuario: *"independiente
  que tenga permiso o no, si está cerrado no cuenta"*. De paso, el denominador de
  ese indicador pasa a **ser** las filas de la tabla en vez de una consulta
  aparte que debía coincidir con ellas — que es como un informe empieza a decir
  "7 de 12" en una página y "7 de 11" en la siguiente.
- **Desde una alerta se llega a la ficha de la entidad (`LV-125`).** Clicar
  `RPA-5534` abre su aeronave, que es donde están el estado del seguro, el
  historial del trámite y los documentos. Antes había que ir al padrón, buscar la
  matrícula y entrar: tres pasos hasta la única pantalla desde la que se resuelve.
  El enlace sale de `get_absolute_url` del propio objeto, así que aparece para lo
  que tiene ficha sin mantener un mapa de tipos.
- **Diez orígenes de no conformidad en vez de cuatro (`LV-127`).** Entran reclamo
  del cliente, documento vencido o faltante, falla de equipo, desviación de
  procedimiento, observación en terreno y condición externa. Con los cuatro
  anteriores había que meter en "Incidente" cosas que no lo son, y con eso
  agrupar por origen dejaba de decir nada. Las claves originales se conservan.
- **Entregables sale del menú (`LV-128`).** No se está usando y ocupaba sitio en
  la columna de cumplimiento. La función queda entera —modelo, vistas, permisos y
  URL—; volver a mostrarla es descomentar una línea.

### Added

- **Se registra por qué se cerró un plan, para poder contarlo (`LV-178`).** Dos
  motivos: **rechazo de la DGAC** y **modificación interna**, más *Otro* que
  exige decir cuál. Son cosas distintas y por eso se cuentan aparte: diez
  rechazos de la autoridad dicen que estamos presentando mal, diez
  modificaciones internas son trabajo normal. No se deduce del estado —un plan
  aprobado puede archivarse por modificación interna— y los planes archivados
  antes de esto quedan **sin motivo**, porque inventarles uno haría mentir a
  cualquier informe.
- **Del clima del panel a donde ese clima queda registrado (`LV-179`).** La
  tarjeta del panel se recalcula en cada visita y no guarda nada; la ficha del
  plan muestra el pronóstico sobre el área dibujada y ahí se archiva como
  evidencia. Ahora hay un enlace entre las dos. No se repiten las cifras: dos
  pantallas con el mismo pronóstico y una sola que deja constancia invita a
  mirar la que no registra y creer que se hizo el chequeo.
- **El plan geoespacial se cierra junto con sus permisos, sin cascada
  (`LV-176`).** Al archivar un plan aparece una casilla por cada permiso ligado
  y vivo —los del plan y los de las solicitudes SIGO nacidas de él—, todas
  desmarcadas: lo que no marcás sigue abierto. Cada permiso cerrado deja su
  propia entrada de auditoría, y todas comparten el identificador de la
  petición, así que se ve que fue un solo acto.
- **El padrón se ordena por apellido (`LV-177`).** Estaba ordenado por el nombre
  de pila, porque el nombre vive en un solo campo. Entran dos campos auxiliares
  —nombres y apellidos— que **nacen vacíos**: mientras no estén cargados, la
  ficha ordena por su nombre completo y no desaparece de donde se la busca. El
  comando `split_operator_names` propone el corte y sólo escribe con `--apply`,
  dejando a mano los que no calzan en el patrón. El nombre completo sigue siendo
  el de registro.
- **Un intento de la prueba se puede retirar, archivándolo (`LV-173`).** Nunca
  borrándolo: además de la regla del proyecto, un intento aprobado alimenta el
  motor de vencimientos, y `generate_alerts` sólo mira los activos. Si al
  archivar la persona queda **sin prueba vigente**, se avisa antes con su
  nombre y con la consecuencia escrita —su alerta deja de generarse—; si el
  intento no sostenía ninguna vigencia, se archiva directo. Los archivados
  quedan a la vista en la ficha, con su botón para restaurarlos, y tanto
  archivar como restaurar quedan en la auditoría.
- **El catastro cierra con su total (`LV-172`).** Cuántas aeronaves y cuántos
  operadores, al final del documento y no sólo en el encabezado: con varias
  páginas de tablas, el total del cierre es lo que confirma que no se cortó
  nada. Sale de la misma función en pantalla y en el PDF, así que no pueden
  decir cifras distintas. **No** se agrega al CSV ni a la planilla: una fila de
  totales dentro de un archivo de datos rompe ordenar, filtrar y sumar.

### Security

- **`pypdf` 6.19.0 y `urllib3` 2.8.0.** `pip-audit` publicó el 2026-10-05 siete
  avisos para `pypdf` 6.16.2 (lo usa la lectura del folio de la DGAC, `LV-231`) y
  tres para `urllib3` 2.7.0; los dos suben dentro del rango ya declarado.
- **La clave de respuestas deja de mostrársele a quien rindió la prueba
  (`LV-184`).** La revisión listaba la respuesta correcta de cada pregunta
  fallada, a la persona que acaba de rendir y puede volver a rendir: con eso se
  memoriza y se aprueba, y un intento aprobado alimenta el motor de
  vencimientos. Ahora hace falta el permiso `view_assessment_answers`, que va al
  rol **Compliance** y no al de quien rinde. Quien rindió sigue viendo qué falló
  y qué contestó — lo que sirve para estudiar, sin el examen resuelto.
  **Al desplegar hay que correr `bootstrap_roles`.**

### Added

- **El panel y el informe dicen cuántos permisos hay vigentes (`LV-201`).** La
  fila de indicadores mostraba flota, seguros y credenciales, y ninguna cifra del
  objeto que la aplicación existe para tramitar. Ahora hay una cuarta: permisos
  vigentes sobre los que están vivos, con los que esperan aprobación de la DGAC y
  los que ya pasaron su vigencia contados aparte, porque se resuelven distinto.
  La misma cifra aparece en el informe y sale de la misma función, así que las dos
  pantallas no pueden discrepar.
- **"Patrullaje" entra al vocabulario de propósito (`LV-196`).** Hasta ahora un
  patrullaje se registraba como "Otro" con el detalle en texto libre, así que no
  se podía contar ni filtrar. Los permisos ya guardados no se reclasifican: mover
  una fila histórica es decisión de quien la mira, no de una migración.

### Fixed

- **Una novena frase con tono rioplatense en la interfaz, y el guardián que
  faltaba.** El aviso de cuenta bloqueada decía "si necesitás levantarla antes".
  El día anterior se habían neutralizado ocho frases y el trabajo se dio por
  cerrado, con ésta viva: una revisión manual que se declara completa y no lo
  está es peor que no haberla hecho, porque nadie vuelve a mirar. Ahora una
  prueba automática revisa el catálogo entero en cada entrega.

- **La misma carta en varios permisos deja de subirse varias veces (`LV-200`,
  segundo paso).** El primer paso sabía reconocer el archivo repetido y sólo lo
  comentaba. Ahora, cuando el archivo es byte por byte el mismo, la fila del
  permiso nuevo apunta al que ya está cargado y no se escribe una segunda copia:
  **dos permisos, dos filas de documento, un solo archivo.** Se reutiliza el
  archivo y **no** se comparte la fila, y ésa es la decisión de fondo — un
  documento por permiso deja intacto el expediente, la atribución por faena y
  los porcentajes del informe de cumplimiento, donde un documento contado dos
  veces o ninguna mueve una cifra que va a la DGAC. La limpieza de documentos
  archivados comprueba ahora que ninguna otra fila viva use ese archivo antes de
  borrarlo: sin esa guarda, archivar un permiso se habría llevado el papel de
  otro sin avisar, a diez años de retención vista.
- **Dos papeles que eran el mismo vuelven a ser uno (`LV-230`).** El expediente
  pedía dos veces la carta del mandante y la bandeja mostraba dos alertas por un
  solo vencimiento. La causa no fue una lectura descuidada: el tipo que ya
  existía se llamaba "Autorización DGAC (carta de permiso)" mientras su propia
  documentación decía que es lo que va **hacia** la DGAC. **Un nombre equivocado
  hizo inventar un tipo nuevo**, así que el arreglo de fondo es el nombre. El
  catálogo vuelve a 19 tipos, su valor original.
- **Tres alertas por el mismo vencimiento eran ruido, no escalamiento
  (`LV-232`).** Se retira el aviso a 15 días, que repetía la fecha del de 30 y
  sólo cambiaba el destinatario. Quedan dos, cada uno con su propia acción:
  pedir la carta y renovar el permiso. El escalamiento a Gerencia se queda en
  `check_client_letters`, que es de solo lectura y no ensucia la bandeja.
- **Cada sección del menú tiene su propio color (`LV-207`).** Antes el color lo
  daba la pantalla de destino, no la sección, así que Informes mezclaba azul y
  ámbar, Inventario mezclaba azul y gris, y tres secciones compartían el azul —el
  color no servía para agrupar ni para distinguir. Ahora las ocho secciones se
  diferencian entre sí, y los iconos siguen cumpliendo el contraste mínimo en los
  dos temas.
- **El panel ya no cuenta como brecha los equipos que están en bodega
  (`LV-229`).** Una aeronave de un centro administrativo, que no opera, figuraba
  como "sin seguro al día" y bajaba el indicador por una decisión correcta. La
  tabla de permisos por faena ya excluía esos centros; ahora el contador de flota
  también, así que las dos cifras del panel dicen lo mismo sobre la misma faena.
  Una aeronave **sin** faena asignada sigue contando: eso es un dato que falta, no
  un equipo que no vuela.
- **La ficha del permiso enlaza a los NOTAM de su aeródromo (`LV-218`).** Un clic
  desde el permiso a la consulta oficial del IFIS de la DGAC para el aeródromo más
  cercano que el permiso declara. **La app no resume ni interpreta los avisos**:
  lleva a la fuente, porque un aviso mal leído o una consulta fallida no pueden
  parecer "no hay NOTAM". Si el permiso no tiene aeródromo declarado, no se ofrece
  el enlace.
- **La altitud del permiso se pide en metros (`LV-221`).** El campo decía pies, y
  la operación piensa y vuela en metros: los tres permisos que tenían el dato
  cargado decían 120 pensando en metros, o sea un tercio de la altura real. Ahora
  se escribe en metros y la ficha muestra al lado el equivalente en pies —394 ft
  para 120 m— listo para copiar al formulario del SIGO sin calcular. Los valores
  ya cargados se corrigieron, y el número original queda guardado por si alguna
  solicitud ya se había presentado con él.
- **Las etiquetas de tipo ahora tienen color (`LV-217`).** En la lista de
  vencimientos y en la bandeja de alertas, los tipos iban todos del mismo gris, así
  que había que leer cada etiqueta para saber de qué hablaba la fila. Ahora el
  color dice de qué cuelga el vencimiento: de una persona, de una aeronave, del
  permiso, o de un documento. Los colores de urgencia (rojo y ámbar) siguen siendo
  solo de la urgencia, para que no compitan.
- **El ancho de la barra de navegación se regula arrastrando su borde (`LV-208`).**
  Antes había dos estados y nada en medio: abierta o en modo icono. Ahora el borde
  se arrastra, el ancho se recuerda entre visitas, y un doble clic lo devuelve al
  valor original. Funciona también con el teclado (flechas, `Inicio` y `Fin`), y el
  botón de colapsar sigue haciendo lo mismo de siempre.
- **Los listados de operadores y aeronaves se leen parejos (`LV-222`).** Al buscar,
  las casillas quedaban a distintas alturas y un nombre largo desordenaba la
  columna entera; con las aeronaves era peor, porque su etiqueta lleva matrícula,
  modelo y número de serie. Ahora cada fila queda alineada y el texto que ocupa
  dos líneas se indenta bajo sí mismo, no bajo la casilla. El buscador y el
  contador "3 de 42 elegidos" siguen igual.
- **La app ya conoce el plazo de la DGAC: 3 meses (`LV-224`).** El máximo se lee
  en la casilla de "Vigente hasta" antes de escribir nada, y una vigencia más
  larga se rechaza diciendo cuál es la última fecha posible. Si la DGAC otorgó de
  verdad un plazo distinto, se puede guardar escribiendo el motivo, que queda
  registrado — la app no obliga a falsear una fecha para cargar el papel que
  existe.
- **La carta del mandante entra al expediente del permiso (`LV-225`).** Es el
  tercer papel del trámite y el único que no es de la DGAC: la emite el cliente, y
  sin ella la DGAC no renueva. Aparece en el expediente como los otros dos y no
  bloquea la aprobación, porque lo que autoriza a volar sigue siendo la
  autorización firmada.
- **Avisos de renovación a 45, 30 y 15 días (`LV-226`).** El primero sale a 45 y no
  a 30 porque la carta del mandante hay que pedírsela a un tercero y eso toma
  tiempo. Cada umbral deja su propio aviso, así que un permiso próximo a vencer
  acumula tres — que es la señal de que ya no queda holgura. Además, un chequeo
  diario lista los permisos por vencer **sin** la carta cargada.
- **Pedir un permiso ya no obliga a inventar dos fechas (`LV-219`).** "Vigente
  desde" y "Vigente hasta" eran obligatorios en el alta, pero la vigencia la fija
  la DGAC al responder: antes de eso nadie la sabe. Ahora quedan vacías mientras
  el permiso está solicitado, y se exigen al aprobarlo, que es cuando ya vienen
  en la autorización firmada. Un permiso sin vigencia **no caduca solo, no cuenta
  como vigente ni como vencido, y no aparece en el calendario ni entre los
  vencimientos próximos** — queda en "esperando a la DGAC", que es lo que de
  verdad es. Tampoco se le puede registrar un vuelo: sin autorización no hay
  vuelo que registrar, y ahora lo dice en vez de fallar.
- **La ficha del permiso ya muestra la región, incluso cuando falta (`LV-220`).**
  La fila sólo se dibujaba si había región, comuna o nombre de área, así que en un
  permiso sin los tres desaparecía entera y no se distinguía de un dato que no
  aplica. Ahora dice "Sin informar", que es lo que corresponde: la DGAC pide la
  región en el formulario del SIGO. No se deduce de las coordenadas — una región
  inferida no debe verse igual que una declarada.
- **El clima sale del panel (`LV-216`).** No se miraba ahí y además mostraba "el
  pronóstico no está disponible" cuando el proveedor no responde. La revisión
  meteorológica que el expediente pide se sigue registrando en la ficha del plan,
  que es donde siempre estuvo el botón.
- **Un formulario caducado ya no responde con un 403 en blanco (`LV-215`).**
  Cuando una pestaña queda abierta de un día para otro, su ficha de seguridad
  caduca y el envío se rechaza — correctamente, pero antes con un mensaje que no
  decía qué hacer. Ahora la página explica que caducó y ofrece volver a cargarla o
  entrar de nuevo. El rechazo no cambió: sigue siendo un 403.
- **La ficha del centro de costo ya no pide coordenadas ni criterios de calidad
  (`LV-213`).** Salieron del formulario a pedido: esa información no va ahí. Los
  valores que ya estaban cargados **se conservan** — quitar un campo del
  formulario, y no sólo de la pantalla, es justamente lo que evita borrarlos. Con
  esto, las coordenadas de una faena nueva sólo se pueden cargar por importación,
  así que no aparecerá en el selector de clima del panel hasta que las tenga.
- **Las cifras de la tabla del panel quedan bajo su título (`LV-214`).** Iban
  pegadas al borde derecho de la celda, lejos de la palabra que las nombra.
- **Editar un centro de costo ya no borra lo que la pantalla no muestra
  (`LV-211`).** La ficha dibuja sus campos uno por uno, y cinco del formulario no
  estaban ahí: la casilla nueva de "en esta faena se vuela", las coordenadas del
  sitio —de las que sale su pronóstico— y los tres criterios de calidad del
  contrato. Un campo que no se dibuja no se envía, así que bastaba corregir un
  nombre para perderlos. Ahora están todos, y un test exige que la plantilla siga
  completa cuando alguien agregue el próximo.
- **La caja de borradores ya no aparece cuando no hay ninguno (`LV-210`).** Se
  dibujaba vacía, con el botón "Retomarlo" suelto: el arreglo anterior corregía
  el ocultar pero no el estado inicial.
- **"Vence pronto" tiene su propia columna en la tabla del panel (`LV-212`).**
  Iba pegado al total en la misma celda, y así la columna no se podía leer de un
  barrido.
- **El botón "Descartarlo" del borrador ya surte efecto (`LV-209`).** Borraba el
  borrador pero el aviso seguía en pantalla, así que parecía muerto. La causa era
  de estilos: el atributo que lo escondía perdía contra la clase de disposición
  del propio aviso, las dos con la misma prioridad y ganando la última. Ahora la
  visibilidad pasa por un solo lugar, y hay un test que vigila el orden de esas
  reglas — de él depende que el arreglo siga funcionando.
- **El panel muestra los permisos de vuelo faena por faena (`LV-206`).** Incluidas
  las que **no** tienen ninguno vigente, que son las que interesan mirar. Las
  faenas que sólo tienen equipos a cargo y no vuelan quedan fuera con una casilla
  en su ficha: listarlas ahí las declararía incumplidas por una operación que no
  les toca. La tabla ocupa el lugar del clima, que baja al final de la pantalla —
  no se quita, porque es desde donde se registra la revisión meteorológica que el
  expediente pide.
- **Archivar a un operador que se retira deja de dónde venía (`LV-205`).** Se
  cierra su asignación con la fecha y queda registrado de qué centro de costo
  venía, con esa faena guardada **en el movimiento** y no leída de la ficha: la
  ficha puede cambiar después, y entonces el registro contaría otra cosa. El aviso
  nombra la faena, para poder corregir en el momento si se archivó a la persona
  equivocada.
- **El alta del permiso ya no pide los datos que trae el plan (`LV-197`).** Región,
  comuna, nombre del área, latitud, longitud y radio salen del KMZ al elegir o
  vincular el plan, así que el formulario dejó de pedirlos a mano. La altitud
  máxima y la ubicación en palabras se siguen pidiendo: ningún KMZ trae altitud.
  La pantalla de edición los ofrece mientras estén vacíos, y `?ubicacion=manual`
  los devuelve cuando la resolución de la DGAC trae otra coordenada.
- **Los borradores se ven desde el listado de permisos (`LV-198`).** El aviso
  vivía al pie del formulario, así que un borrador sólo se descubría volviendo a
  esa pantalla. Ahora el listado dice cuántos hay y lleva a retomarlos — en este
  navegador, que es donde viven. De paso, el aviso ya no muestra un paréntesis
  vacío cuando el borrador no tiene fecha.
- **Un archivo repetido se reconoce al subirlo (`LV-200`, primer paso).** La huella
  del contenido se calculaba sólo al importar del repositorio, así que todo lo
  subido desde la app no la tenía. Ahora se calcula al subir y, si el archivo es
  idéntico a uno ya cargado, se avisa nombrándolo — sin impedir la subida, porque
  la misma carta cubriendo dos permisos es lo normal. Los documentos cargados
  antes no tienen huella todavía.
- **Un plan vinculado a un permiso se puede desvincular (`LV-199`).** Vincular no
  tenía inversa, así que un vínculo hecho por error sólo se deshacía por el admin
  de Django. La ubicación que el plan rellenó **se queda en el permiso** y el
  aviso lo dice: borrarla dejaría un permiso aprobado sin coordenadas. El
  desvínculo queda en la bitácora que ya registraba los cambios de ese vínculo.
- **Archivar un plan se puede hacer desde el listado (`LV-203`).** La acción
  existía —con su permiso propio y su confirmación con motivo escrito— pero la
  columna de acciones sólo ofrecía "Restaurar": la vuelta sin la ida. Ahora está
  el camino completo, y sigue pasando por la misma confirmación.
- **Toda entidad dice de qué faena es, incluida la que cuelga de otra
  (`LV-204`).** La alerta de una aeronave mostraba su centro de costo y la de un
  documento no mostraba ninguno. Faltaban tres caminos en la tabla de rutas
  —centro de costo, plan geoespacial y solicitud de vuelo—, y los dos últimos son
  los más probables al principio de una faena, cuando los papeles llegan antes
  que el permiso. Ahora el chip, el filtro por faena, el resumen por correo y el
  informe de cumplimiento los conocen todos.

### Security

- **La lista de vencimientos del panel respeta los permisos del usuario
  (`LV-191`).** Las cinco fuentes se listaban sin comprobar si el usuario podía
  ver ese tipo de registro, y cada fila nombra su sujeto: el folio de un permiso,
  la matrícula de una aeronave, **el nombre de una persona junto a su credencial
  DGAC por vencer**, el título de un documento. En una pantalla que se abre en
  cada inicio de sesión, lo veía cualquiera que pudiera entrar. Ahora cada fuente
  pide el permiso de lectura de su propio modelo — ninguno nuevo: quien puede ver
  la ficha de una aeronave puede ver que su seguro vence. Lo tapaba por accidente
  el guard de bienvenida, que escondía la sección entera cuando la base parecía
  vacía; en producción, donde no lo está, no tapaba nada.

### Fixed

- **Un documento pertenece a la faena del registro del que cuelga (`LV-188`).**
  La atribución conocía siete modelos y el filtro sólo dos, así que la Carta
  Permiso del panel salía con el chip `CC738` y **desaparecía al filtrar por
  `CC738`**: la fila afirmaba una faena y el filtro de esa misma faena la
  negaba. No era sólo esa pantalla: la misma función alimenta la tarjeta de
  alertas pendientes, el resumen diario por correo y el informe de cumplimiento
  por faena — y ahí no hay filtro de usuario de por medio, así que los
  documentos colgados de un permiso, de un mantenimiento, de una habilitación o
  de una revisión mensual **no contaban en el cumplimiento de ninguna faena**.
  Las dos mitades pasan ahora por un solo recorrido de la misma tabla, con un
  test que falla si alguien agrega un modelo y no su caso. **El informe y el
  histórico de `ComplianceSnapshot` van a mover sus números con este arreglo**:
  lo que cambia es el universo contado, no el cumplimiento real.
- **La tarjeta de bienvenida ya no esconde la operación (`LV-187`).** El panel
  envolvía todo su contenido en una condición de primera pantalla que miraba
  aeronaves, operadores y alertas — los tres respetan el filtro por faena y los
  vencimientos no entraban. Elegir una faena sin flota ni padrón reemplazaba el
  panel completo por "Comienza tu operación", con vencimientos reales de esa
  faena detrás. Ahora el guard mira también los vencimientos y **sólo aplica sin
  filtro**: con una faena elegida se ve el panel con sus vacíos propios, que
  dice la verdad sobre esa faena en vez de sobre la operación.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **El expediente operativo pierde los dos renglones que no podían cerrarse
  (`LV-194`).** "Solicitud SIGO de origen" y "Vuelos registrados contra este
  permiso" nacían en ámbar y no había forma de resolverlos — el módulo SIGO salió
  del menú en `LV-150` y la bitácora de vuelos se lleva contra la faena—, así que
  el encabezado decía "2 por confirmar" en todo permiso, para siempre, y ningún
  expediente podía leerse como completo. Retiro de pantalla, no de base:
  registrar un vuelo sigue en su propio módulo.
- **El mapa ya permite dibujar una circunferencia, con su centro (`LV-202`).** No
  había herramienta de círculo: el botón redondo de la barra es el de punto, así
  que apretarlo dejaba un marcador. Ahora se dibuja la circunferencia y, al
  terminar, queda también su pin central — que es lo que el backend usa para
  medir el radio y lo que se copia a la hoja de SIGO. Se guarda como anillo
  cerrado de 64 lados, la misma forma en que llegan los círculos de los KMZ de
  Trimble, así que dibujar y importar producen lo mismo.
- **Un espacio en una celda del manual ya no bloquea la carga completa
  (`LV-195`).** El Capítulo 1 Rev 17 trae dos números de serie partidos por un
  espacio, y el importador los comparaba en crudo contra los de la base, que se
  guardan sin espacios: las dos aeronaves salían como "serie nueva", y un
  conflicto detiene la corrida entera — así que un salto de línea en el Word
  impedía cargar también las 48 fichas de personal. Ahora la comparación usa la
  misma normalización que el resto de la app.
- **El importador del Capítulo 1 ya no puede duplicar una persona (`LV-190`).** El
  cruce iba sólo por número de empleado, así que una ficha dada de alta a mano
  —con otro número— no se reconocía y la persona se creaba de nuevo, sin que la
  base pudiera impedirlo. Ahora cruza también por RUT y se detiene con un
  conflicto que nombra la ficha existente, y guarda el RUT en su forma canónica.
- **El listado de permisos dice de qué faena es cada uno (`LV-192`).** El dato ya
  iba en el CSV y no en la tabla, así que el criterio con el que se agrupa el
  trabajo estaba en el archivo exportado y no en la pantalla donde se decide qué
  permiso abrir. Va segunda, después del folio y antes de Operadores, con el
  mismo chip de faena que la bandeja de alertas y el panel.
- **"Completado" ya no se ofrece al corregir el estado de un permiso
  (`LV-193`).** `LV-155` retiró ese estado del flujo — *"completado no debe salir
  luego de aprobado; es caducado y final se archiva"* — y el selector de
  corrección se quedó ofreciéndolo, que era la única pantalla capaz de volver a
  escribirlo. Los permisos que ya lo tienen se siguen encontrando con el filtro
  del listado y se pueden corregir hacia otro estado: es retiro de pantalla, no
  de base.
- **El vencimiento de un documento dice de qué cuelga (`LV-186`).** La fila del
  panel decía "Documento · Carta Permiso" y nada más, y hay una carta por
  permiso: para saber a cuál se refería había que abrirla, que es justo lo que
  una lista de vencimientos existe para evitar. Ahora la fila nombra el sujeto
  — "· JEJ-2026-004" — y con eso el chip de faena deja de ser el único camino
  para ubicarlo. Es el único de los cinco orígenes que lo necesitaba: en un
  seguro la etiqueta ya es la matrícula, y en una credencial el nombre de la
  persona. Un documento de empresa cuelga del tenant y no de un registro, y ahí
  la fila queda como estaba: no se le inventa un sujeto.
- **Los enlaces usan el color de la app y no el azul de Bootstrap (`LV-185`).**
  La app nunca había definido su color de enlace, así que todo enlace fuera de
  las columnas de listado salía en el azul por defecto, sin relación con el
  turquesa de la identidad. En claro se usa el paso oscuro (6.44 de contraste)
  porque el base roza el mínimo con 4.53; en oscuro, el base. Medido en ambos
  temas, con guardián contra la deriva entre el hex y su triplete RGB.
- **El encabezado del plan dice de qué tamaño es el área (`LV-183`).** El radio
  vivía sólo al final de la hoja de campo, que sigue el orden del formulario de
  SIGO. Ahora está arriba, junto a la faena y el permiso. Cuando es el círculo
  **envolvente** lo declara —el radio del círculo que cubre un área no es el
  radio del área— y con varias circunferencias dice cuántas en vez de elegir
  una. No se repite dentro de la hoja: hay dos radios en juego y copiar el que
  no era es el error que esa pantalla existe para evitar.
- **La configuración de correo pasa a `MAILERS` (`LV-182`).** Django 6.1 deprecó
  la familia `EMAIL_*` entera, con retiro en 7.0. Se migró **antes** de cargar
  las credenciales, para no configurar dos veces. **Los nombres de las variables
  de entorno no cambian**, así que el archivo de la VM sigue sirviendo tal cual.
- **Django 6.0.8 → 6.1 (`LV-181`).** Los mismos 2284 tests en verde, sin un solo
  cambio en nuestro código. El único bloqueo fue de terceros: Django 6.1 quitó
  `cc_delim_re` y el DRF instalado lo importaba, así que el piso sube a
  `djangorestframework>=3.18`. **El salto avisa que la familia `EMAIL_*` está
  deprecada en favor de `MAILERS`, con retiro en Django 7.0** — el correo
  saliente, que sigue pendiente de configurar, debe apuntar directamente a la
  API nueva.
- **«Geo source» pasa a llamarse «Archivo KMZ/KML de origen» (`LV-180`).** Era
  el único anglicismo entre tipos de documento que nombran papeles reales. Va
  con **migración de datos**: el nombre se fijaba en los `defaults` de un
  `get_or_create`, que sólo se usan al crear, así que la fila de producción se
  habría quedado con el nombre viejo mientras el código decía otro. No pisa un
  nombre puesto a mano. El código `GEO_SOURCE` no cambia.
- **El CI arranca por primera vez (`LV-180`).** Nunca estuvo verde porque
  `${{ runner.temp }}` no existe a nivel de `job`: el workflow abortaba antes de
  correr un solo test. También se limpiaron cuatro ramas viejas — dos mergeadas,
  dos borradas por superadas con su SHA anotado, y las dos que quedan
  documentadas junto al ítem del backlog que implementan.
- **La tipografía dice lo mismo en toda la app (`LV-174`).** La hoja declaraba
  **siete** pesos y el navegador dibujaba **cuatro**: `650` y `750` se dibujan
  exactamente como `700`, y `500` como `600` — medido con la fuente real. De ahí
  la sensación de que el engrosado estaba puesto al azar: lo estaba. Cada peso
  se reemplazó por el que ya se dibujaba, así que **no se movió un píxel**. Los
  tamaños del texto chico pasan de veintiséis valores a cuatro escalones; los
  títulos no se tocaron.
- **La ficha del operador muestra la habilitación como la escribe la DGAC
  (`LV-175`).** El bloque estructurado mostraba tres filas con emisión y
  vencimiento en guion —sembradas desde ese mismo texto libre, sin fechas—, o
  sea afirmaba tres habilitaciones sin respaldar ninguna. Ahora se ve el texto
  literal de la credencial. **No se borró nada**: el subsistema sigue entero y
  sigue alimentando el aviso de compatibilidad operador↔aeronave.
- **La hoja de campo de SIGO gana jerarquía (`LV-171`).** Eran once casillas
  idénticas en peso y color. Ahora el valor —que es lo que se transcribe— manda,
  el rótulo se achica y se aquieta, una casilla vacía deja de gritar, y cada
  tramo lleva un acento lateral con los mismos colores que ya usa el menú.
  Latitud y longitud comparten acento porque son una sola coordenada. **Ningún
  gris se aclaró**: el problema era jerarquía, no contraste.
- **El menú se reparte y se pliega (`LV-170`).** Padrón se llevaba nueve de las
  veinte entradas: se queda con lo que se da de alta una vez y el resto pasa a
  **Inventario y movimientos**, que es otra pregunta —dónde está y quién lo
  tiene— hecha por otra gente. El catastro y el reporte de cumplimiento se
  juntan en **Informes**: estaban separados y por eso se confundían. Los grupos
  ahora se pliegan y **recuerdan** su estado; el de la página actual se abre
  solo, y con la barra en modo icono se muestran siempre, para que un grupo
  plegado no quede inalcanzable. La barra pasa de 248 a 280 px: a 248 se
  cortaban cuatro filas, medido en el navegador.

### Fixed

- **El ID de empleado se deriva del RUT (`LV-169`).** El alta de operador pedía
  el mismo número dos veces: `RUT-141414143` arriba y `14141414-3` tres campos
  más abajo. Ahora se deja en blanco y se rellena solo, y sigue editable. El
  formato es el que el import del Capítulo 1 ya escribía —de hecho ese import
  pasa a usar la misma función, para que no puedan divergir y terminar
  duplicando fichas—. Sólo se rellena si está vacío, y sólo desde un RUT válido:
  de uno inválido saldría un ID inválido y único, basura en la llave del padrón.
  El RUT **no** se vuelve obligatorio. Un ID derivado que choque con otro avisa
  de quién es, en vez del 500 que devolvía antes. Migración `registry.0037`,
  que **no emite SQL**.
- **El guardián de i18n vuelve a coincidir con el extractor.** Exigía que
  estuvieran en el catálogo cadenas que viven dentro de un `{% comment %}`, de
  donde Django no extrae — así que pedía algo imposible. Estaba latente desde
  que `LV-150` retiró "Solicitudes SIGO" del menú comentándola, y sólo se veía
  al regenerar el catálogo, que es el flujo documentado.
- **Las preguntas que enumeran vuelven a leerse como enumeración (`LV-168`).**
  Regresión de `LV-163`: al colapsar los espacios para sacar los saltos que el
  PDF de la DGAC metía a mitad de frase se fueron también los que separaban
  `I.`, `II.`, `III.`, y seis preguntas quedaron como un párrafo corrido. Son
  justo aquellas cuyas opciones son «SÓLO I Y II» contra «SÓLO II Y III», donde
  no ver dónde empieza cada ítem convierte la pregunta en un ejercicio de
  rastreo visual. El corte es **de presentación**: no cambia el texto que se
  corrige ni la copia que el intento archiva, así que los intentos ya rendidos
  también se leen bien. Sigue sin tocarse una palabra ni la caja.
- **El enunciado de la prueba vuelve a estar dentro de su recuadro (`LV-168b`).**
  Un `<legend>` sin flotar se monta sobre el borde del `<fieldset>`: ignora su
  relleno y borra el borde por detrás, así que la pregunta se dibujaba fuera de
  la tarjeta. Con una línea apenas se notaba; con las seis de una pregunta
  enumerada quedaba a la vista. Medido: sin flotar arranca a 0 px del borde de
  la caja, flotado a los 21 que le corresponden. Se conservan el `<fieldset>` y
  el `<legend>` nativos —lo mejor para un lector de pantalla— mudando el flex
  del número a un envoltorio interno.
- **El catastro dice si los papeles están vigentes (`LV-167`).** Dos columnas
  nuevas: vigencia del seguro JAC en la flota y de la credencial DGAC en el
  personal, pintadas con **la misma escala de colores que el panel**. Una fecha
  sin cargar muestra un guion y no se pinta: un nulo es "nunca se ingresó", no
  "está vigente". Se fue la columna «ID de empleado», que repetía el RUT en otro
  formato — queda el RUT, que es lo que se pide cuando alguien pregunta por una
  persona. El PDF pasa a horizontal: con nueve columnas la vertical cortaba la
  matrícula y el número de serie. Con esto el catastro se puede entregar sin
  adjuntar además el reporte de cumplimiento.
- **El permiso deja de pedir lo que el plan ya provee (`LV-166`).** Al editar un
  permiso con un plan geoespacial vinculado, las casillas de región, comuna,
  nombre del área, latitud, longitud y radio desaparecen del formulario: el dato
  sale del KMZ y el formulario dice de qué plan. La ficha las sigue mostrando y
  ahora nombra el plan de origen, con enlace. **Se esconde una casilla sólo si el
  permiso ya tiene ese valor**, no por estar en una lista: un plan con varias
  circunferencias no aporta coordenadas y la altitud máxima no está en ningún
  KMZ, así que esos campos siguen a la vista porque siguen haciendo falta. Y
  queda la puerta para el papel: «Ajustar según la resolución DGAC» los devuelve,
  porque una resolución puede traer otra coordenada y tiene más autoridad que lo
  que se preparó antes de presentar.
- **El contraste de la paleta queda vigilado (`LV-165`).** Se midió el tema
  oscuro contra WCAG AA y **ya cumplía**: el peor par da 5.35:1 contra un mínimo
  de 4.5, y en las pantallas reales no hay un solo texto ni un solo icono por
  debajo del umbral. No se aclaró ningún gris — subirlos los acercaría entre sí
  y la pantalla quedaría **más** plana. Lo que faltaba era el guardián: una
  matriz de los cuatro tokens de texto contra las tres superficies en los dos
  temas, más un test que exige que los tres niveles de gris sigan separados,
  para que un futuro "subamos el contraste" no aplane la jerarquía. De paso
  quedó a la vista que en el tema **claro** el color primario sobre el fondo
  pasa por 0.03 (4.53:1), así que cualquier retoque lo habría roto en silencio.
- **En el catastro el personal arranca en hoja nueva (`LV-164`).** Flota y
  personal son dos padrones de cosas distintas, y en un documento que se entrega
  cada tabla se lee y se firma por separado. Y de paso lo que estaba mal de
  verdad: **ningún encabezado de sección puede quedar huérfano** al pie de una
  hoja con su tabla en la siguiente. Eso vale para los dos informes en PDF, no
  sólo para el catastro — un salto de página puesto a mano acierta con las filas
  de hoy y vuelve a fallar mañana.
- **La prueba de conocimientos se lee (`LV-163`).** Se veía plana porque **todo
  pesaba igual**: la pregunta y las cuatro opciones en negrita, en mayúsculas y a
  todo el ancho de la pantalla. Ahora el único elemento pesado es el número de
  la pregunta, el enunciado tiene ancho de lectura acotado e interlínea holgada,
  y cada opción es una fila clicable que se pinta al elegirla. Se agrega el
  avance —barra y "n / 25"— en un pie fijo junto al botón de enviar, y un aviso
  si quedan preguntas sin responder, que cuentan como incorrectas. Las tres
  reglas (25 preguntas, 80%, 12 meses) pasan de una frase gris a tres datos.
  **Las mayúsculas del banco no se tocan**: vienen del documento de la DGAC y
  llevan METAR, DAN 151, RPA — bajarles la caja cambiaría el sentido de una
  pregunta de examen. Lo único que se normaliza son los saltos de línea que el
  PDF de origen dejó a mitad de frase. Requiere `collectstatic` al desplegar.
- **En Operadores el encabezado "Centro de costo" se salía encima de
  "Habilitaciones" (`LV-162`).** La columna que absorbe el sobrante se le había
  dado al dato más corto —el código de la faena— así que se quedó con 93 px para
  un rótulo de 125, mientras la habilitación, que es texto libre de la DGAC, se
  truncaba en cuatro de cada diez filas. Ahora cada columna pide lo que su dato
  mide y la de texto libre absorbe el sobrante: pasa de 281 a 436 px. Además el
  encabezado de estas tablas envuelve en vez de desbordar, así que la colisión no
  vuelve al angostar la ventana. Requiere `collectstatic` al desplegar.
- **El catastro decía "1 aeronaves" (`LV-161`).** Lo encontró el padrón real el
  día que se desplegó: la flota tiene exactamente una aeronave sin faena, y los
  fixtures de los tests tenían dos o tres de cada cosa. Cada oración lleva dos
  conteos independientes y `ngettext` maneja uno, así que ahora las frases
  contadas se arman por separado y las oraciones las componen. El verbo se queda
  en plural aunque los dos conteos sean 1, que es lo correcto en español con dos
  sujetos unidos por "y".
- **El guardián de i18n no veía las comillas simples (`LV-160`).** Los dos tests
  que existen para que ninguna cadena salga en inglés dentro de la interfaz en
  español sólo miraban literales entre comillas **dobles**, así que las 72 formas
  `{% translate 'Texto' %}` que hay en las plantillas —casi todas dentro de un
  atributo HTML— podían faltar del catálogo sin que nada fallara. Ensanchado el
  escaneo del lado del código, dejando el del `.po` como estaba (gettext quota
  con `"` y nada más). **Resultado: cero cadenas ausentes** — ya estaban todas,
  lo que faltaba era poder comprobarlo. Con un guardián del guardián de 16 casos
  para que el arreglo no pueda regresar en silencio.
- **Un test de baterías fallaba todas las noches desde `R7.2`.** Comparaba la
  fecha de sincronización en UTC contra lo que la plantilla renderiza en hora de
  Santiago, así que entre las 20:00 y la medianoche eran dos días distintos.
  Sobrevivió meses porque el gate rara vez corre en esa ventana; lo delató el
  gate del 2026-08-26 a las 00:17 UTC. Es la misma trampa que
  `apps/compliance/test_reports.py` documenta en su encabezado.

### Added

- **Prueba interna de conocimientos por operador (`LV-158`).** Cada operador rinde
  desde su propia sesión —el resultado se archiva en su ficha, junto a la credencial
  y las habilitaciones— y la revisión dice **en qué se equivocó y cuál era la
  respuesta correcta**, que es lo que sirve para reforzar. 25 preguntas del banco
  propio de 100, 80% para aprobar, y el resultado vale 12 meses: al vencer entra en
  las alertas y en la lista de vencimientos del panel, igual que una credencial. Una
  prueba no se corrige, se rinde de nuevo: el historial de intentos es justamente lo
  que responde cómo está cada profesional. **Despliegue: correr `bootstrap_roles`.**
- **El permiso nuevo trae los datos del plan geoespacial (`LV-153`).** En el alta
  hay un selector "Traer los datos de un plan geoespacial": al guardar, las
  casillas que dejaste en blanco se llenan con lo que dice ese KMZ — punto centro,
  radio, comuna, región y aeródromo más cercano con su distancia— y lo que
  escribiste a mano no se toca. Antes eso sólo pasaba al vincular un plan **desde
  la ficha del permiso ya creado**, así que al darlo de alta las ocho casillas se
  tipeaban con el KMZ delante. Se elige un plan ya subido, no se sube un archivo.
- **Botón "Guardar borrador" en el permiso (`LV-154`).** El formulario más largo de
  la app ya no es todo o nada: se puede dejar a medio llenar, salir, y al volver un
  aviso ofrece recuperar lo tipeado (con su fecha y hora) o descartarlo. Guardar el
  permiso de verdad borra el borrador. **Queda en ese navegador y nadie más lo ve**,
  y la pantalla lo dice: un borrador de verdad en la base habría exigido admitir
  permisos sin centro de costo, sin propósito y sin tipo de área, y decidir qué
  hacen con ellos el panel, las alertas, el calendario y el informe.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **El clima del panel: ahora eliges la ubicación (`LV-147`).** Un desplegable en
  la tarjeta ofrece los permisos vigentes y las faenas con coordenadas en ficha;
  el automático sigue siendo el próximo vuelo. El título cambia con lo elegido, así
  que "el clima donde vuelas ahora" dice la verdad — antes también lo decía cuando
  el pronóstico venía de una faena y no de ningún vuelo. Elegir ubicación no pierde
  el filtro por centro de costo, ni al revés. Sigue siendo una sola consulta al
  proveedor por carga de página, y la tarjeta ya no desaparece cuando el proveedor
  no responde: ahí es donde está el selector para probar otra ubicación.
- **El panel se ordena por lo que hay que hacer (`LV-148`).** Primero "¿podemos
  operar hoy?", después el trabajo pendiente, después la lista de vencimientos, y
  el clima más abajo — donde se consulta antes de volar, no al abrir sesión. Se van
  "Aeronaves activas" y "Operadores activos": eran el denominador de la tira de
  abajo dicho dos veces, y sus enlaces siguen en las tarjetas de flota y
  credenciales. Y el mismo tramo de urgencia se pinta igual en las dos pantallas:
  "vence en 30 días" era azul en la bandeja y ámbar en el panel.

- **La línea del permiso es solicitado → aprobado → caducado → archivado
  (`LV-155`).** "Completar" sale de la ficha: un permiso aprobado ya no tiene un
  botón de siguiente paso, caduca solo cuando se cierra su vigencia y de ahí se
  archiva. **Nada se borra**: el estado sigue existiendo para las filas que ya lo
  tienen y el filtro del listado lo sigue ofreciendo, así que los permisos con el
  período ya terminado se encuentran igual. Un permiso completado de antes muestra
  en su ficha hasta dónde llegó, no un flujo sin empezar.

### Fixed

- **Subir la Resolución de la JAC ya arregla la póliza "vencida" (`LV-159`).** La
  ficha de una aeronave decía "Póliza en ficha vigente hasta el 2026-08-08 ·
  Vencida" teniendo adjunta, dos secciones más abajo, la Resolución Exenta que la
  aprueba hasta 2027-08-24: nadie llevaba la fecha del papel al campo. Ahora la
  resolución manda —es el verificador de que la aeronave está autorizada hoy— y
  al cargarla la ficha toma su vigencia y queda como póliza vigente, con el salto
  registrado en el historial del trámite. No tira la fecha hacia atrás con un
  papel viejo, no reacciona a otros documentos y no cruza aeronaves. **Despliegue:
  correr `manage.py sync_jac_insurance` (primero sin `--apply`)** para las
  resoluciones que ya están cargadas — la señal sólo actúa al guardar.
- **Cada fila dice a qué centro de costo pertenece, y la bandeja se puede filtrar
  por faena (`LV-146`).** En las alertas el código va como chip bajo el nombre de
  la entidad; en los vencimientos del panel, al principio de la fila, con un guion
  cuando el registro no tiene faena asignada. El selector de faena de la bandeja
  reusa el mismo resolvedor que el filtro del panel, así que la columna y el filtro
  no pueden contradecirse. El CSV de alertas, que exportaba un nombre de tabla y un
  UUID en vez del registro, pasa a doce columnas legibles que empiezan por faena y
  entidad. Los documentos ahora respetan el filtro por faena: antes elegir un
  centro de costo recortaba las otras cuatro fuentes y dejaba los documentos de las
  demás faenas en la lista. **Despliegue: correr `bootstrap_roles`** — Operations,
  Compliance y Maintenance necesitan leer el padrón de faenas para que el filtro les
  aparezca (el del calendario ya estaba vacío para ellos sin que nadie lo notara).
- **El panel ya no se cae con un filtro mal escrito en la URL (`LV-146`).**
  `?cost_center=abc` era un error 500: un valor que no es UUID revienta dentro de
  la consulta, y eso no lo cubría el "filtro que no resuelve es un no-op".
- **Un permiso no puede nacer aprobado sin la autorización de la DGAC
  (`LV-157`).** La regla existía desde `LV-64` pero sólo en el botón de aprobar,
  y `Estado` es un campo del formulario de alta: crear el permiso eligiendo
  "Aprobado" en el desplegable lo dejaba aprobado sin pasar nunca por la
  compuerta — y en el alta esa compuerta no se puede cumplir, porque no hay dónde
  adjuntar un documento a un permiso que todavía no existe. El alta ahora ofrece
  sólo "Solicitado" y "Denegado"; aprobar es siempre la transición guardada. Es la
  misma puerta trasera que `LV-101` cerró en la pantalla de edición.
- **Aprobar exige el número de la DGAC (`LV-156`).** La regla "un permiso aprobado
  necesita su número" vivía sólo en el formulario, y el botón que aprueba de verdad
  no la comprobaba: de ahí un permiso aprobado —y luego completado— que la lista
  mostraba como `DGAC: En proceso`. Ahora se rechaza con un mensaje que dice de
  dónde sale el número, y el campo explica que es el folio de la autorización
  firmada. No se lee del PDF: eso exigiría una dependencia de parseo que el
  proyecto no tiene, y con el papel en pantalla el número es un teclazo — lo que
  faltaba era que nadie pudiera saltárselo.
- **El roster del permiso se puede buscar, y ofrece sólo lo que puede volar
  (`LV-151`).** Los 41 operadores y las 16 aeronaves se ofrecían **en el orden en
  que la base devolvía las filas** —ni `Operator` ni `Aircraft` declaran orden— y
  sin filtrar lo archivado, así que un operador archivado y una aeronave retirada
  seguían apareciendo en un permiso nuevo. Ahora van en orden (nombre y matrícula),
  con un buscador que filtra las casillas en vivo, un contador de elegidas y un
  "sólo los elegidos" para verlas juntas. Busca sin tildes. Lo que el permiso ya
  eligió se conserva aunque hoy no calificaría: si una aeronave se retira después,
  sacarla del roster la habría borrado del permiso al guardar. El formulario, de
  paso, queda agrupado en cinco tramos en vez de diecisiete campos en una columna.
- **La columna "Habilitación" del padrón deja de decir "Vigente" para todos
  (`LV-152`).** Contaba como vigente toda habilitación con vencimiento vacío — o
  sea todas las que entraron por el import—, así que casi todo el padrón salía en
  verde con un dato que nadie había ingresado. Ahora la columna muestra la
  habilitación **tal como la dice la DGAC**, en texto libre, y ese campo subió en
  el formulario a donde se lo busca: justo después de la credencial. No se
  estandariza a propósito: la redacción varía.
- **Un duplicado avisa quién tiene el valor, en vez de devolver 500 (`LV-142`).**
  Tres caminos morían con `IntegrityError` y sin mensaje: el número de empleado de
  un operador, el código de un centro de costo —los dos porque su restricción de
  unicidad incluye el tenant, que no está en el formulario, y Django omite la
  restricción entera cuando alguno de sus campos falta— y el número de serie de una
  aeronave, que se normalizaba **después** de validar, así que `1581f5 fhc245`
  pasaba el formulario y reventaba contra `1581F5FHC245`. Ahora el error sale por
  el campo, nombra el registro que ya lo tiene, dice si está archivado y ofrece su
  ficha cuando quien mira puede leerla. La matrícula además se guarda y se compara
  en mayúsculas: `rpa-7126` y `RPA-7126` eran dos aeronaves distintas para la base.
  Sin migración: las 16 aeronaves de producción ya están en mayúsculas.
- **El RUT del operador se valida y se compara (`LV-143`).** Se guarda en una sola
  forma (`12345678-K`, sin puntos), se comprueba el dígito verificador y se avisa
  si otro operador de la misma organización ya lo tiene. Antes admitía cualquier
  texto y dos fichas de la misma persona con el RUT escrito distinto eran dos
  personas para la app. **Sin restricción de base de datos y sólo cuando el valor
  cambia**: en producción hay duplicados que vinieron del import del Capítulo 1, y
  exigir un RUT válido para guardar cualquier edición habría dejado esas fichas
  congeladas. Se resuelven con `find_duplicate_operators --apply`.

### Added

- **El KMZ entrega sus datos apenas se sube, sin separarlo (`R10.1`).** La
  ficha del plan geoespacial trae ahora **"Datos para SIGO"**: el punto centro
  en grados, minutos y segundos, el radio en metros, y el **aeródromo más
  cercano con su distancia en kilómetros**. Antes esa información sólo aparecía
  al **separar** el plan en solicitudes, así que un archivo con una sola
  circunferencia —el caso normal— tenía que pasar por una acción pensada para
  el excepcional. **Separar queda para lo que es**: el botón sólo aparece cuando
  hay más de una circunferencia, y dice cuántas.
- **Un plan ya subido se puede cruzar con su permiso (`R10.2`).** La ficha del
  permiso sólo dejaba **importar** un KMZ nuevo; ahora también se puede vincular
  uno que ya está en la app. Al vincularlo, **el plan rellena la ubicación del
  permiso** —coordenadas, radio y nombre del área— y dice exactamente qué
  rellenó. Nunca pisa lo que ya estuviera escrito: si el permiso trae una
  coordenada del papel DGAC, esa manda. Y el historial del vínculo ya registra
  **quién** lo hizo.
- **El Capítulo 1 del manual se puede cargar de nuevo sin duplicar nada
  (`LV-133`, `LV-134`).** La **Rev 17** dejó de numerar las fichas de dotación y
  el importador la leía como un archivo vacío — decía "no se extrajo ningún
  operador" sobre un documento con 48. Corregido, y verificado contra el archivo
  real: 17 aeronaves y 48 operadores. Y ahora **agrega sólo lo que falta**
  (`--skip-existing`): lo que ya está en la base se salta y se informa, sin
  tocarlo. Si una serie ya existe bajo otra matrícula, la corrida se detiene y lo
  nombra: eso no es un registro nuevo, es la misma aeronave con dos datos que no
  coinciden.
- **Una sola fila por circunferencia (`LV-132`).** `R10.8` mostraba la
  circunferencia envolvente **al lado** de la dibujada, y en un área casi
  circular eso se leía como el mismo dato dos veces — con el riesgo de mezclar el
  centro de una con el radio de la otra, que es la combinación que **no** cubre
  el área. Ahora la fila muestra directamente lo que se puede declarar, y el
  radio promedio de lo dibujado queda como referencia en chico.
- **El plan entrega la comuna, la provincia y la región del punto central
  (`LV-141`).** SIGO pide la comuna como casilla propia y hasta ahora se tipeaba a
  mano con el KMZ delante. Sale de los **límites oficiales de la Biblioteca del
  Congreso Nacional**, que viajan con la app (no se consulta ningún servicio
  externo). Verificado contra las faenas reales: los siete KMZ de CC 738 dan
  Salamanca / Choapa / Coquimbo, El Mauro da Los Vilos, Talabre da **Calama**.
  Como el aeródromo más cercano, **se propone y se confirma**: la BCN publica su
  cartografía como referencial, así que cerca de un límite la respuesta puede ser
  la comuna vecina, y la pantalla lo dice.
- **Cada plan geoespacial tiene su número: `PG-2026-001` (`LV-138`).** El título
  hacía de identificador y venía en dos formas distintas según cómo se hubiera
  importado el plan, así que no se podía citar ni ordenar. Ahora el número va en
  su **propia columna** —correlativo anual, como el folio del permiso— y el título
  vuelve a ser el comentario: el código del centro de costo y el nombre del KMZ.
  Los planes que ya existían reciben su número en orden de creación. Requiere la
  migración `geo/0005`.
- **El permiso guarda el aeródromo más cercano y su distancia (`LV-137`).** El plan
  geoespacial los calcula y la solicitud SIGO los guardaba, pero el permiso —la
  ficha donde uno consulta el trámite— los perdía en el camino: había que volver
  al plan para saber qué se declaró. Al vincular un plan, ahora también llegan
  esos dos datos. Y el expediente **ya no manda a importar un KMZ nuevo**: ofrece
  vincular el plan que ya existe en la app, que es el que trae la información —
  importar queda para cuando de verdad no hay ninguno en esa faena. Requiere la
  migración `operations/0021`.
- **La pestaña Flota dice qué aeronave es (`LV-139`).** Mostraba la matrícula pero
  no el modelo ni el número de serie, y con cuatro Matrice 4 Enterprise en la
  flota eso no identifica el equipo que está en faena.
- **Se puede archivar un plan o un permiso, con doble verificador (`LV-135`).**
  No había ninguna forma de sacar un plan o un permiso de la lista: la única
  salida era el admin de Django. Ahora se **archivan** —no se borran: la fila
  sigue ahí y vuelve con "Restaurar"— y antes de hacerlo la app muestra **qué
  cuelga**: para un plan, las solicitudes SIGO nacidas de él y cuántas ya están
  presentadas; para un permiso, sus vuelos, planes, documentos y solicitudes.
  Nada se archiva en cascada. Y un permiso **ya aprobado por la autoridad** exige
  un motivo escrito que queda en la auditoría con tu nombre y la fecha.
- **El mapa usa la pantalla que tiene, y se puede ampliar (`LV-136`).** Medía 480
  píxeles fijos, así que en un monitor grande sobraba la mitad del alto y dibujar
  era arrastrar el lienzo en vez de mirarlo. Ahora **crece con la ventana**, y el
  botón **"Ampliar"** le da la pantalla completa para trabajar — con `Escape` para
  volver. Es la misma tarjeta ocupando todo, no un mapa aparte: los controles de
  dibujo, las capas y "Guardar" son los mismos, así que no hay dos editores que
  puedan quedar diciendo cosas distintas.
- **El listado de planes gana filtros (`LV-135`).** Era la única lista de la app
  sin ninguno: ahora busca por título y centro de costo, filtra por estado y deja
  ver lo archivado. Los dos listados muestran **lo vigente por defecto**.
- **Un área que no es circunferencia ya trae la que hay que declarar (`R10.8`).**
  SIGO acepta una circunferencia con su punto central por solicitud, y la mayoría
  de las áreas reales son polígonos a mano alzada: la app avisaba y dejaba el
  trabajo de sacar centro y radio en Google Earth. La ficha del plan agrega ahora
  una fila **"↳ la circunferencia más chica que la encierra"**, con sus mismas
  cinco casillas y **su propio aeródromo más cercano** —porque la distancia se
  mide desde el centro que se va a declarar—. Es la circunferencia **mínima**, no
  una aproximación: un radio de más pide espacio aéreo que después hay que
  justificar. Sobre un círculo no aparece nada, y la solicitud sigue naciendo con
  lo dibujado: cambiar lo que se presenta al Estado es decisión tuya.
- **El aeródromo más cercano se calcula sobre 15 posiciones, no 6 (`R10.7`).** El
  catálogo copiado del selector de SIGO traía los nombres pero casi ninguna
  coordenada, así que "el más cercano" se elegía entre seis. Las posiciones ahora
  vienen del **AIP de la DGAC**, cruzadas por designador OACI, y de paso
  corrigieron dos que estaban movidas (`SCEL` 737 m, `SCBA` 417 m). **No se
  agregaron aeródromos nuevos**: la casilla de SIGO sólo acepta lo que su propio
  selector ofrece, así que el AMC que la app propone es el más cercano **entre
  esos**, y para mejorarlo hay que capturar el resto del selector. Requiere
  correr `manage.py import_aip_aerodromes` una vez.
- **El plan geoespacial y la solicitud SIGO reciben documentos (`R10.5`).** Los
  papeles llegan **antes** que el permiso —el KMZ del cliente, el correo que pide
  el vuelo, la carta AIP con la que se confirmó el aeródromo, la constancia de lo
  presentado en SIGO— y hasta ahora el único registro del que se podían colgar
  era el permiso, que en esa etapa todavía no existe. Es la misma sección de
  documentos que ya llevan la aeronave, el operador, el centro de costo y el
  permiso: agrupada por categoría, con **Ver** sin salir de la ficha. Sin
  migración.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **Los iconos del menú dejan de repetirse (`R10.3`).** Cuatro pares se veían
  iguales — *Operadores* con *Asignaciones de operador*, *Aeronaves* con
  *Asignaciones de aeronave*, *Permisos* con *Mantenciones*, y las dos entradas
  de administración. Las asignaciones conservan su sujeto (la persona, el dron)
  y ganan una **flecha** común que las identifica como asignación; Mantención
  pasa a una llave inglesa y el centro de administración a un medidor.
- **Los documentos del permiso se ven como en el resto de la app (`R10.6`).** La
  ficha del permiso de vuelo armaba su bloque "Documentos" con marcado propio,
  anterior a la sección compartida que usan la aeronave, el operador y el centro
  de costo — y por eso era la única que se había quedado sin la **agrupación por
  categoría**, sin **"Subir varios"** y sin el **"Ver"** que abre el PDF sobre la
  ficha en vez de bajarlo al disco. Justamente la ficha donde más papeles se
  juntan: carta a la DGAC, autorización de operación, resolución de la JAC,
  correspondencia. Ahora es la misma sección, una sola vez.
- **La bandeja de alertas abre en lo que hay que hacer (`LV-118`).** Abría
  mostrando **todo**, resuelto incluido, así que la pantalla de trabajo diario
  mezclaba los pendientes con el historial. Ahora abre en **"Sin resolver"** y
  ordena por urgencia —lo vencido hace meses arriba, no lo que vence en 30
  días—, con el color de cada fila bajando de intensidad según el tramo. Lo
  resuelto **no se borró ni se escondió**: sigue a un clic en el filtro, que es
  donde corresponde para una evidencia de auditoría.

### Fixed

- **El expediente del permiso ahora lleva a resolver lo que falta (`LV-130`).**
  Decía "faltan cuatro cosas" y ahí terminaba: cerrar cada una exigía saber dónde
  se cierra. Cada renglón pendiente trae ahora **el atajo que lo cierra** — el
  formulario de carga con el tipo de documento ya elegido, la ficha de la
  aeronave o del operador cuya vigencia falta, la del plan al que le falta la
  revisión meteorológica, el formulario de vuelo con el permiso puesto. Si son
  varios los registros que fallan, el atajo lleva al listado y no al primero, y
  no se ofrece nunca un atajo que tu usuario no pueda ejecutar.
- **"Solicitudes SIGO" ya no te manda al listado de planes (`LV-131`).** El botón
  "Separar un plan" del encabezado no separaba nada: era navegación con cara de
  acción, y desde que el KMZ entrega sus datos solo, separar sirve únicamente
  cuando el archivo trae más de una circunferencia. En su lugar la pantalla dice
  para qué es —**lo presentado en SIGO y cuánto lleva esperando**— y el estado
  vacío explica de dónde nacen las solicitudes, con el enlace ahí.
- **Un KMZ de Trimble ya no se lee como "sin círculo" (`R10.4`).** Los archivos
  que exporta **Trimble Business Center** dibujan la circunferencia como un
  trazado cerrado y no como un polígono, y la app sólo miraba polígonos: siete
  KMZ reales de una faena —con su círculo perfectamente dibujado— salían **sin
  radio y con un aviso de "sin círculo" que era falso**, así que no había nada
  que llevar a SIGO. Ahora cuenta como circunferencia cualquier anillo cerrado,
  venga como polígono o como trazado. Un trazado **abierto** se sigue ignorando a
  propósito: es un camino, no un área, y tomarlo por área convertiría una ruta en
  una circunferencia de vuelo. La comprobación de que el anillo sea realmente
  redondo no cambió.
- **El panel deja de dar cinco respuestas a la misma pregunta (`LV-129`).**
  Seis lugares hablaban de vigencias con números que no cuadraban entre sí.
  Ahora **"vencidos" quiere decir lo mismo en todas partes**: los que aparecen
  en seguros y credenciales suman exactamente los de la tarjeta de
  vencimientos. Lo que antes iba sumado como *"faltantes o vencidos"* se separa
  en **vencidos** y **sin fecha cargada**, que son dos trabajos distintos — y el
  segundo es el que ninguna alerta va a recordarte, porque una vigencia que
  nadie cargó no vence. Las dos tarjetas de vencimientos se funden en una, con
  el desglose debajo, y la sección enlaza a la bandeja de alertas en vez de
  traerse su filtro: ahí es donde se resuelve con motivo y queda historial.
  Además, **"Alertas pendientes" ya respeta el filtro por centro de costo** —
  antes elegir una faena cambiaba todas las tarjetas menos ésa.
- **El registro DGAC de una aeronave ya se puede subir (`LV-121`).** El tipo
  "Registro / matrícula de aeronave" exigía una fecha de vencimiento, pero el
  certificado que emite la DGAC **no la trae** — es una inscripción, no una
  vigencia. Había que inventar un vencimiento para poder adjuntar el PDF, y esa
  fecha inventada terminaba generando una alerta por algo que no caduca. Ahora
  el tipo no la pide. Los tipos que sí vencen (seguros, credenciales,
  resoluciones) la siguen exigiendo igual.
- **El panel ya no arrastra lo que se resolvió (`LV-122`).** Al empezar a
  mostrar lo vencido, empezó también a mostrar lo vencido **que alguien ya
  revisó y cerró** — como una credencial resuelta con el motivo "fuera de CC con
  operación RPA", que se quedaba ahí para siempre porque esa fecha ya no cambia.
  La lista sólo podía crecer. Ahora una fila desaparece del panel cuando su
  alerta se resuelve, y **vuelve sola si el documento se renueva**: la
  vigencia siguiente es un caso nuevo, no el mismo resuelto otra vez.
- **El panel escondía lo ya vencido (`LV-120`).** La sección de vencimientos
  listaba sólo lo que está por vencer, así que un seguro que caducó hace un mes
  —o tres— no aparecía en ninguna parte del Panel de operaciones, aunque su
  alerta sí estuviera en la bandeja. Ahora **lo vencido va primero**, en rojo, y
  tiene su propia tarjeta de conteo al lado de "Vence en 30 días", que sigue
  contando sólo el futuro. La sección pasa a llamarse **Vencimientos**: seguía
  diciendo "próximos" mientras mostraba el pasado. Lo que ya no aparece es lo
  que tampoco genera alerta —una aeronave dada de baja, un permiso caducado y
  cerrado—, con la misma regla que usa el motor de alertas, para que el panel y
  la bandeja no puedan contradecirse.
- **Una alerta resuelta decía mal por qué se había levantado (`LV-118`).**
  Mostraba el vencimiento que el registro tiene **hoy**, no el que la disparó:
  dos alertas de una aeronave, levantadas porque su póliza había vencido en
  agosto, aparecían diciendo "vencimiento 2027-08-04" después de que alguien
  renovara el seguro. Para un auditor eso es una alerta levantada por una
  vigencia del año siguiente, o sea nada. Ahora cada fila conserva la fecha que
  la originó.
- **El trabajo diario avisa si quedan alertas repetidas (`LV-118`).** Desde
  `LV-111` el sistema ya no crea dos alertas del mismo caso, pero no decía nada
  de las que habían quedado escritas antes — se descubrieron mirando la
  pantalla. Ahora la corrida de las 06:00 las nombra. No borra ni resuelve
  ninguna: sólo deja de depender de que alguien las vea.

### Added

- **La solicitud de seguro a la JAC tiene dónde guardarse (`LV-121`).** Faltaba
  la mitad que **va**: el formulario que se manda a la JAC pidiendo la
  aprobación del seguro. Con sólo la resolución que vuelve, la carpeta de una
  aeronave no podía mostrar que un trámite está **presentado y esperando** —
  que es justamente uno de los cuatro estados que el seguro tiene en la ficha.
  Mismo par que ya existe para la DGAC: la carta que va, la autorización que
  vuelve.
- **La Resolución Exenta de la JAC ya tiene dónde guardarse (`LV-117`).** El
  catálogo tenía la póliza y su certificado, pero no **el papel con que la JAC
  aprueba el seguro** —el que deja a la aeronave como *autorizada*—, así que no
  había forma de adjuntarlo al historial de la aeronave. Nuevo tipo
  **"Resolución Exenta JAC (aprueba seguro RPA)"**, en el grupo *Documentos de
  la aeronave* (al lado del seguro, que es de lo que habla, y no entre las
  presentaciones DGAC: la JAC es otro organismo) y **con vencimiento**, porque
  la resolución trae término de vigencia y caduca con la póliza — la alerta de
  documentos por vencer la vigila sin configurar nada. **No** reemplaza la
  vigencia del seguro de la ficha: esa fecha sigue siendo la de la aeronave, y
  cargar el PDF no la actualiza sola.

- **Los documentos se ven y se cargan mejor (`LV-84`, `LV-85`, `LV-86`).** El
  listado de una ficha ahora dice emisión, vencimiento (con aviso si ya venció) y
  si esa versión fue reemplazada, y cada fila lleva **Ver** y **Descargar** al
  lado. **Ver abre el documento dentro de la página** —PDF e imágenes— con el
  visor del propio navegador, sin traer nada de afuera. Y se pueden **subir
  varios archivos de una vez** contra el mismo registro: si uno no sirve, el
  aviso dice cuál y no se carga ninguno a medias.
- **Los permisos vencidos se cierran solos (`LV-83`).** Un trabajo diario marca
  como **Caducado** todo permiso cuya vigencia terminó y que seguía en
  *Solicitado* o *Aprobado*, conservando entero su historial. **Caducado no es
  Completado**: completar significa que se voló lo autorizado y que está el PDF
  firmado de la DGAC, mientras que caducar sólo significa que se acabó el plazo
  — y un permiso puede caducar sin haber volado nunca. La barra de estado
  muestra hasta dónde llegó antes de cerrarse, así que un permiso caducado que
  había sido aprobado sigue mostrando que la DGAC lo autorizó.
- **Trazabilidad visible en mantención (`LV-82`).** La ficha de una mantención
  muestra ahora la misma barra de estado que el permiso y el seguro, **con el
  camino que ese registro realmente tomó**: el corto cuando se resuelve en casa,
  y la cadena completa de taller cuando el equipo sale. El historial pasa a
  decir los estados **en español** (antes mostraba los códigos internos como
  `at_workshop`) y **en qué rol** actuó cada persona.
- **El seguro JAC con su ciclo real y su trazabilidad (`LV-81`).** El estado del
  seguro deja de ser "en trámite o vigente" y pasa a los cuatro pasos que existen
  de verdad: **faltante o por renovar → en trámite → presentado en SIGO,
  esperando la JAC → póliza vigente**, con la **misma barra de estado y el mismo
  historial** que ya tiene el permiso de vuelo (quién movió cada paso, en qué
  rol y cuándo). Con esto, un seguro comprado y esperando la autorización de la
  JAC deja de verse igual que una aeronave sin seguro — en la ficha y en la
  lista de aeronaves. **Se puede registrar una renovación** sin perder la
  vigencia de la póliza actual, que antes era imposible. Marcar "la JAC lo
  autorizó" ahora **exige la fecha de vigencia**, para que el estado de la app no
  se adelante al papel. Las aeronaves que decían "vigente" sin ninguna fecha
  quedan corregidas a "faltante" al migrar.
- **El clima, en el panel y con temperatura (`R8.4`).** El pronóstico deja de
  estar sólo en la ficha de un plan geoespacial: el panel muestra el clima del
  **próximo vuelo**, tomando las coordenadas del propio permiso. Ahora incluye
  **temperatura** máxima y mínima y un **icono de la condición real del día**
  (despejado, nublado, lluvia, nieve…), y el **viento va en m/s**, la misma
  unidad en que el fabricante publica la resistencia al viento del equipo. El
  filtro por centro de costo que ya tenía el panel **cambia la ubicación** del
  pronóstico, para lo cual el centro de costo pasa a tener coordenadas de faena
  (opcionales). Sigue siendo **una sola llamada cacheada por página**, y la
  tarjeta simplemente no aparece cuando no hay ubicación en ficha o el proveedor
  no responde.
- **Ubicación estructurada en el permiso de vuelo (`OPS-4`, diferido en su
  momento).** Región, comuna y nombre del área, más un par de coordenadas
  opcional con radio y altitud máxima. **Complementa** el campo de texto libre,
  que conserva la redacción exacta de la autorización DGAC; todo opcional, así
  que un permiso antiguo cuyo papel sólo decía "Chuquicamata" no queda
  retroactivamente incompleto. Un punto a medio ingresar (latitud sin longitud)
  se rechaza: no se puede dibujar en un mapa y fallaría en silencio.
- **Iconos en el pronóstico meteorológico (`R8.3`).** Viento, ráfagas,
  precipitación y probabilidad de lluvia se distinguen de un vistazo.
- **La unión con AeroLink funciona de punta a punta (`X.4d`).** El endpoint que
  faltaba está implementado en el repo de AeroLink (pendiente de PR) y verificado:
  AeroControl sincroniza las baterías **contra el servicio real**, enlazándolas a
  su aeronave por número de serie.
- **Sincronización del inventario de baterías desde AeroLink (`X.4b`).** El
  comando `sync_batteries` llena la tabla de baterías (ciclos, salud, firmware)
  que hasta ahora estaba vacía a propósito, enlazando cada una a su aeronave por
  número de serie. Se puede probar hoy con `--from-file`, antes de que AeroLink
  publique su endpoint; el contrato quedó escrito en el ADR-0002.
- **Trazabilidad también en el plan geoespacial (`LV-72`).** El mismo bloque que
  el permiso, porque un plan también avanza por revisión. La ficha de aeronave
  no lo lleva: su estado va y vuelve entre activa y mantención, que no es un
  avance.
- **Trazabilidad del permiso al estilo SIGO (`LV-72`).** La ficha del permiso
  abre con el avance del trámite en pasos y, debajo, el historial numerado con
  **acción, usuario, rol, fecha y notas** — la misma forma que los operadores ya
  leen en el sistema de la DGAC, y el orden en que un auditor pide la evidencia.
  Sin datos nuevos: el historial ya se registraba, faltaba mostrarlo así.
- **Los 5 indicadores operacionales que pide la guía ISO (`R7.7b`).** A los dos
  que ya estaban se suman precisión de los levantamientos, tasa de re-vuelos y
  horas de vuelo sin incidentes, que dependían de las dos funciones nuevas de
  esta misma tanda.
- **No conformidades (`R7.6b`, ISO 10.2).** Registro de re-vuelos, entregables
  rechazados, incidentes y hallazgos de auditoría, con causa raíz, acción
  correctiva y verificación de eficacia a los 30 días. **Cerrar exige la causa y
  la acción**; y **rechazar un entregable abre la no conformidad solo**, que era
  el disparador que faltaba. Incluye el reporte a la DGAC (fecha y folio) para
  los eventos que exigen notificar a la autoridad.
- **Control de calidad del entregable (`R7.4`, ISO 9001 8.5.1/8.6).** Registro de
  GSD y RMSE logrados **contra los requeridos por el contrato**, con validación
  interna firmada antes de liberar. Liberar por debajo del criterio acordado
  exige un motivo escrito, que queda visible. Los umbrales se cargan en la ficha
  del centro de costo: **un contrato sin umbrales no impone ningún control**, y
  sus entregables quedan "sin evaluar" en vez de juzgarse contra un número
  inventado.
- **Indicadores operacionales en el reporte (`R7.7a`, ISO 9001 9.1.1).**
  Disponibilidad de flota (meta 90%) y cumplimiento de plazos, con valor, meta y
  estado. Sin datos nuevos.
- **Límite de jornada de vuelo (`R7.5a`, ISO 45001).** Aviso al registrar un
  vuelo que lleva al piloto sobre las **8 horas** del día, y un reporte diario de
  los excesos de la jornada anterior. Avisa, nunca rechaza: el registro se
  escribe después del vuelo, y negarlo sólo perdería la evidencia.
- **Verificación de eficacia de las acciones correctivas (`R7.6a`, ISO 10.2).**
  Resolver una alerta dejaba de ser el final: a los **30 días** el sistema
  pregunta si la acción realmente sirvió, y escala a Dirección lo que nadie
  confirmó. La confirmación la hace una persona; el trabajo programado sólo
  persigue lo pendiente.
- **La revisión meteorológica queda registrada como evidencia (`R8.2`, ISO 8.1).**
  Hasta ahora el pronóstico se mostraba y se perdía: no había forma de acreditar
  que se revisó el clima antes de volar, y un pronóstico **no se puede consultar
  de nuevo después** (el proveedor responde otra corrida del modelo, o rechaza la
  fecha pasada). Ahora se guardan los valores tal como se leyeron, con sus
  unidades, por acción explícita de una persona.
- **Filtro por tipo de entidad en la lista de alertas (`LV-76`).** La vista ya
  filtraba por tipo, pero no había forma de usarlo desde la pantalla.
- **Exportación CSV donde faltaba.** Log de auditoría, usuarios y roles, planes
  geoespaciales, documentos de la empresa y registros operacionales. El log de
  movimientos exporta la **etiqueta** del recurso, no el UUID crudo.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **El logo pasa a ser de la misma familia que AeroLink y AeroPlanner.** Las tres
  aplicaciones hermanas ya compartían un mismo dron dibujado igual —mismos
  brazos, mismos cuatro rotores, mismo fuselaje— y cambiaban sólo el motivo de
  abajo, que dice a qué se dedica cada una. El de AeroControl era otro dron: más
  grande, con otra geometría, ocupando todo el lienzo, y por eso desentonaba
  puesto al lado de los otros dos. Ahora usa el dron común y su motivo propio es
  **un escudo con un visto bueno**, que es de lo que trata la aplicación:
  conformidad y control. **El color no cambia**: sigue siendo el turquesa
  `#2EC4B6` de siempre.
- **El README dice en qué versión estamos y con quién convive.** Declaraba
  `v0.4.0-beta` y 709 pruebas cuando ya se había cerrado `0.5.0-beta` y hay
  1440; ambos números quedan corregidos. Además incorpora la sección
  **Aplicaciones hermanas**, que hasta ahora no existía en ninguna parte del
  README: qué hace AeroPlanner, qué hace AeroLink, por dónde se comunican con
  AeroControl y —sobre todo— que **son independientes y no comparten base de
  datos**.
- **La pantalla para subir documentos, ordenada (`LV-95`).** El selector de tipo
  de documento deja de ser una lista plana de dieciocho nombres y queda
  **agrupado**: documentos del personal, de la aeronave, presentaciones y
  autorizaciones DGAC, registros operacionales, mantención y calibración, y
  documentos de la empresa. El orden anterior no era orden — era el orden en que
  se habían creado. El formulario, además, pregunta en el orden en que se
  trabaja: **a qué pertenece → qué documento es → el archivo → su vigencia**, y
  recién al final lo opcional; el **título pasó al final**, porque se genera solo
  a partir de las tres primeras respuestas y antes abría la pantalla pidiendo
  algo que todavía no se podía contestar. Los tipos que ya existían quedan
  clasificados solos al actualizar; al crear un tipo nuevo, la categoría se elige
  ahí mismo.
- **El panel responde "¿puedo operar hoy?" (`LV-89`).** Los dos gráficos que
  ocupaban un tercio de la pantalla para repetir números que ya estaban arriba
  se reemplazan por **tres indicadores**: flota disponible (con su meta del 90%),
  seguros al día y credenciales al día — cada uno con **cuántos faltan**, no sólo
  el porcentaje, y cada uno clickeable hacia la lista que hay que arreglar. El
  encabezado queda con un solo botón, "+ Nuevo permiso": los otros dos repetían
  el menú lateral, y uno de ellos decía "Abrir registro" y llevaba a centros de
  costo. La tarjeta de clima suma la **ventana de luz diurna** y el índice UV,
  que no cuestan una consulta extra y sí importan: tu póliza cubre **jornada
  diurna**.
- **El tablero Kanban dejó de aparecer donde todavía asomaba (`LV-78`).** Se dio
  de baja el 2026-08-12, pero seguía dibujándose en el **panel** (un gráfico de
  sus etapas, todos los días), en el **calendario**, en el **buscador** y en el
  **centro de administración**. Ninguna de esas pantallas llevaba a ningún lado,
  porque el tablero ya no está en el menú. Además se quitaron las dos formas de
  **reencenderlo sin querer**: el formulario de reglas de alerta ya no ofrece
  crear tarjetas automáticas, y el procedimiento de despliegue ya no incluye el
  comando que recrea el tablero. **No se borró nada**: el tablero y sus datos
  siguen ahí, sólo dejó de mostrarse y de poder encenderse solo.
- **Dos listas más fáciles de barrer (`LV-87`, `LV-88`).** En **operadores**, si
  la credencial está adjunta pasa a ser **su propia columna** con una figura de
  sí/no, en vez de una insignia metida en la celda de la fecha (que parecía
  calificar a la fecha). En **movimientos de recursos**, la página muestra por
  defecto **los últimos 30 días** —con un selector visible que llega hasta "todo
  el registro"—, junta "desde/hasta" en una sola columna de **trayecto**, y cada
  recurso enlaza a su ficha.
- **Una alerta, una fila (`LV-75`).** Se eliminó el agrupado por regla + fecha:
  su premisa ("misma fecha ⇒ misma causa") ya se había mostrado falsa contra
  datos reales, y la fila agrupada seguía afirmándola además de dejar su columna
  de acciones sin botón. El **motivo de cierre ahora se lee en la lista** en vez
  de vivir escondido en un tooltip.

### Fixed

- **El CI vuelve a arrancar: nunca había corrido una sola vez.** Desde que el
  workflow nació (`8cfbd75`, 2026-07-22) las rutas de trabajo se definían con
  `${{ runner.temp }}` en el bloque `env:` **del job**, donde ese contexto no
  existe — sólo se permiten `github`, `needs`, `strategy`, `matrix`, `vars`,
  `secrets` e `inputs`. GitHub abortaba el workflow al evaluarlo: fallo en 0 s,
  sin jobs y sin log, con el mensaje genérico *"This run likely failed because
  of a workflow file issue"*. Las **100 corridas** que devuelve el historial
  están en `failure` por esta causa. Las rutas se exportan ahora vía
  `$GITHUB_ENV` en un paso, donde `$RUNNER_TEMP` sí existe, y los directorios se
  crean explícitamente. De paso, el *preflight* de staging llamaba a
  `verify_backup` con comillas escapadas (`\"$BACKUPS_DIR\"`) dentro de un
  bloque `run: |`, donde YAML no procesa escapes: bash recibía las barras
  invertidas literales, el `ls` no encontraba nada y el comando se ejecutaba
  **con la ruta vacía** sin que el paso fallara. Con esto, *"un PR por bloque,
  con CI verde"* (`AGENTS.md`) deja de ser inalcanzable y la promesa del README
  sobre Ruff, Bandit y pip-audit en CI pasa a ser cierta.
- **Editar un permiso ya no permite cambiarle el estado por la puerta de atrás
  (`LV-101`).** El formulario de edición ofrecía el estado como un desplegable
  cualquiera: por ahí se podía marcar **Aprobado sin la autorización firmada de
  la DGAC**, retroceder en el flujo, y el historial quedaba atribuido a
  `system` en vez de a la persona. En su lugar hay un botón **"Corregir
  estado"** que **exige un motivo escrito**, deja quién y por qué en el
  historial, y **mantiene la exigencia del PDF firmado** — corregir no es un
  atajo para saltarse el papeleo, es dejar claro que lo anotado estaba mal.
- **Documentos agrupados y filtrables por categoría (`LV-104`).** En la ficha de
  una aeronave, un operador o un permiso, los documentos aparecen **agrupados**
  (documentos de la aeronave, del personal, autorizaciones DGAC…) en vez de una
  sola lista por fecha. Y en **Documentos de la empresa** se puede filtrar por
  categoría, que ofrece sólo las que realmente tienen documentos. Pensado para
  cuando entren los cientos de archivos del repositorio `Z:`.
- **Expediente operativo del permiso (`LV-107`).** La ficha de un permiso abre
  ahora con la respuesta a **"¿esta operación está completa y documentada?"**:
  autorización DGAC firmada, carta de permiso, seguro de cada aeronave,
  credencial de cada operador, plan geoespacial, revisión meteorológica y vuelos
  registrados — todo en una lista, sin abrir cinco pantallas. **Lo que falta se
  nombra**: no dice "faltan vigencias", dice qué aeronave y por qué. Y distingue
  *vencido* (rojo) de *sin dato cargado* (ámbar), que son problemas distintos.
- **El calendario sale del menú (`LV-103`).** Decisión tomada: la mitad de lo
  que mostraba eran vencimientos, que ya llegan a **Alertas** — donde además se
  resuelven y queda registrado el motivo. **No se borró nada**: la pantalla
  sigue existiendo para quien tenga el enlace, y devolverla al menú es revertir
  un comentario. Si dentro de unas semanas nadie la echa de menos, se retira del
  todo.
- **La bandeja de alertas, mejor repartida (`LV-110`).** El motivo con que se
  resolvió una alerta tiene ahora **columna propia** ("Resolución"), junto a su
  estado, en vez de ir apretado en letra chica debajo de los botones. Y los
  botones de acción miden todos lo mismo, así que la columna deja de verse
  dentada.
- **Ver un documento sin salir de la ficha (`LV-92`).** "Ver" abre el PDF o la
  imagen **encima** de la página que estabas mirando, así que revisar la carpeta
  de una aeronave antes de una auditoría deja de ser entrar y volver por cada
  archivo. También se agregó "Ver" en **Documentos de la empresa** y en
  **Registros operacionales**, donde antes había que descargar para mirar.
- **Los dos gráficos del panel vuelven a dibujarse (`LV-109`).** Estaban vacíos:
  el panel intentaba construir dos gráficos que ya se habían retirado de la
  página, y ese error impedía que se dibujaran los que sí quedaban.
- **Cancelar una carga de documento ya no te deja tirado (`LV-99`).** Volvía a
  la lista general de documentos, que no está en el menú: desde ahí no había
  cómo seguir. Ahora vuelve **a la ficha desde la que empezaste**, igual que si
  hubieras guardado.
- **La pantalla de reemplazo dejó de ofrecer dos campos que ignoraba
  (`LV-100`).** "Tipo de entidad" y "Registro asociado" se veían editables, pero
  reemplazar un documento nunca lo mueve de registro. Ahora el registro se
  **muestra**, en vez de fingir que se elige.
- **El botón "Filtrar" de Documentos de la empresa vuelve a su tamaño
  (`LV-105`).** Se estiraba a lo alto de dos filas de controles.
- **La bandeja de alertas deja de hacerse más lenta con cada alerta
  (`LV-106`).** Consultaba la base **una vez por fila** para resolver de qué
  registro hablaba cada alerta, así que la pantalla se degradaba justo con lo
  que la hace útil: medido, pasaba de 24 consultas con 5 alertas a 84 con 25.
  Ahora el número no crece con las filas. No cambia nada de lo que se ve.
- **Los errores de los formularios en ventana emergente ahora se ven
  (`LV-108`).** Al guardar un formulario inválido dentro de un modal —crear,
  editar, resolver una alerta— el servidor respondía diciendo qué estaba mal y
  **la pantalla no mostraba nada**: la ventana se quedaba quieta, sin error y
  sin cerrarse. Afectaba a todos los modales de la app.
- **Un antivirus que no puede revisar ya no acusa al archivo (`LV-96`).** Si el
  escáner no logra dar un veredicto —típico en un ClamAV recién instalado,
  mientras baja su base de firmas— la subida se sigue rechazando (nada se guarda
  sin revisar), pero **el mensaje dice que es un problema del servidor**, no que
  tu archivo tenga una amenaza. Antes los dos casos se veían idénticos, así que
  la salida era reintentar con otro archivo para siempre. Los mensajes además
  aparecen **en español**, y el fallo del escáner queda registrado con su código
  de salida para poder responder "¿fue el antivirus?" mirando el log.
- **`sqlparse` al día (dos CVE).** Dependencia interna de Django: 0.5.5 → 0.6.0.
  Lo detectó el gate de seguridad del proyecto, no un incidente.
- **Las tablas se leen bien con lector de pantalla (`T5.8`).** Los encabezados de
  las 33 pantallas con tabla ahora declaran si encabezan una columna o una fila.
  No cambia nada de lo que ves; cambia lo que oye quien usa la app sin mirarla.
- **El respaldo se toma de forma consistente aunque estés usando la app
  (`LV-116`).** Antes se copiaba el archivo de la base tal cual, y si alguien
  guardaba algo mientras la copia avanzaba podía quedar a medio camino entre dos
  estados. Importa porque el respaldo "de las 22:00" corre en realidad a las
  **18:00 hora de Chile**, en plena jornada. Ahora se toma con el mecanismo
  propio de SQLite, que garantiza un punto consistente.
- **El respaldo se comprueba solo, todos los días (`LV-115`).** Hasta ahora nadie
  miraba un respaldo hasta el día que hacía falta. Ahora el último se **abre como
  base de datos** y se consulta: si no serviría para restaurar, llega un correo
  con los pasos a seguir. Verificar la suma de control no bastaba — una copia
  tomada mientras la aplicación escribía puede estar rota **y tener la suma
  correcta**. No reemplaza el ensayo completo de restauración.
- **Aviso cuando un trabajo programado deja de correr (`LV-114`).** Si el
  respaldo, el motor de alertas o el resumen diario se atrasan o fallan, ahora
  llega un correo a Dirección diciendo cuál y desde cuándo — antes había que
  entrar al centro de administración a mirarlo, que es lo que nadie hace cuando
  todo parece estar bien. **Si todo está al día no escribe nada.**
- **Las alertas dejan de perseguir aeronaves dadas de baja (`LV-113`).** Una
  aeronave retirada de la flota con el seguro vencido mantenía su alerta para
  siempre, y no había nada que hacer con ella. Ahora los registros que ya no
  operan quedan fuera de todas las reglas, no sólo de algunas.
- **La bandeja de alertas tiene un orden (`LV-112`).** Lo abierto primero y lo
  más antiguo arriba, en vez del orden que quisiera la base de datos. De paso
  esto hace fiable el paginado: sin un orden declarado, pasar de página podía
  repetir o saltarse filas.
- **Una póliza vencida ya no se dibuja como vigente (`LV-81b`).** En la ficha de
  la aeronave, la insignia decía "Vencida" pero la barra de estado seguía
  mostrando **"Póliza vigente"** como alcanzado — dos cosas incompatibles en la
  misma pantalla. Ahora ese paso dice **"Póliza vencida"**, y los pasos
  anteriores siguen en verde: que la póliza haya vencido no borra que el trámite
  se hizo.
- **Una alerta resuelta ya no vuelve a aparecer (`LV-111`).** Si resolvías una
  alerta, el trabajo nocturno la creaba de nuevo esa misma noche —el dato seguía
  vencido— y la bandeja mostraba dos filas del mismo caso, una resuelta y otra
  abierta. Ahora se queda resuelta. **Con una excepción a propósito**: si el
  documento o la credencial se renueva, el vencimiento siguiente **sí** genera
  una alerta nueva, porque es un caso nuevo y esconderlo sería peor.
- **No se podía subir un documento desde "Nuevo documento" (`LV-94`).** Al elegir
  el tipo de entidad, la lista de **"Registro asociado" no se llenaba nunca**, y
  sin registro no hay documento que guardar. Pasaba en la pantalla de carga, en
  la de reemplazo y en la de carga por lote; **no** pasaba al entrar desde la
  ficha de una aeronave u operador, porque ahí los dos datos vienen en el enlace
  — por eso el problema podía convivir con un uso diario normal. La carga por
  lote, además, ahora también permite elegir el registro cuando se llega a ella
  directamente.
- **Pantallas que salían en inglés dentro de la interfaz en español (`LV-80`).**
  Los títulos de crear/listar ("New Document") y el nombre de la pestaña del
  navegador. Afectaba a 6 módulos.
- **Alertas que no se callaban (`LV-90`).** Una regla que vigilara el estado de
  una aeronave seguía alertando sobre aeronaves **dadas de baja**, para siempre.
  Ahora cada modelo declara dónde termina su ciclo, en vez de que el motor de
  alertas lleve una lista aparte que alguien tenía que acordarse de actualizar.
- **Los números de serie se normalizan a mayúsculas (`X.4c`).** El contrato con
  AeroLink lo exigía desde el principio y sólo se aplicaba la parte de los
  espacios. Sin esto, una batería no habría encontrado su aeronave —y una
  cargada a mano se habría duplicado— **sin ningún error visible**.
- **Subir la autorización DGAC ya no obliga a repetir las fechas del permiso
  (`LV-79`).** El formulario las propone desde el registro enlazado —permiso de
  vuelo y habilitación— y avisa de dónde salieron, para corregirlas si el
  documento dice otra cosa.
- **18 etiquetas de formulario que se veían en inglés** dentro de la interfaz en
  español (alertas, reglas de alerta, tipos de documento, historial de
  mantención y los cuatro formularios del tablero). Se agregó además el test que
  las caza: una etiqueta derivada por Django no es un literal del código, así
  que nada la comparaba contra el catálogo.

## [0.5.0-beta] - 2026-08-11

Trabajo acumulado desde `v0.4.0-beta` (2026-08-04), desplegado y verificado en
producción (`p340`) el mismo día.
Cierra completos los **BLOQUE R1, R2, R3, R5 y R6** de la revisión post-auditoría,
más `R4` parcial, la base ISO de `R7`, `R8.1` y las fases 1-2 del contrato con
AeroLink (`X.1`–`X.3`).

> **Nota sobre el alcance de la beta.** `v0.4.0-beta` declaró que de ahí en
> adelante el foco era *estabilizar lo que ya existe, no agregar módulos nuevos*.
> Esta tanda **sí agrega capacidad nueva** (baterías, API del padrón, clima,
> exportación PDF), porque salió de los bloques post-auditoría que el usuario
> priorizó explícitamente el 2026-08-07. No es una desviación silenciosa: es un
> cambio de prioridad decidido, y queda anotado acá para que la próxima
> definición de alcance no herede una premisa vencida.

### Added

- **Inventario de baterías con ciclos y salud (`R7.2`, ISO 7.1.3).**
  `registry.Battery` con serial como llave de cruce, ciclos, salud, firmware y
  —clave— `source`/`synced_at` para saber de dónde vino el dato y qué tan fresco
  es. **Es un espejo de solo lectura, no el maestro**: el ADR-0002 asigna el
  inventario de baterías a AeroLink porque DJI reporta los ciclos de forma nativa
  y un conteo llevado a mano se desvía de inmediato. Queda **vacío a propósito**
  hasta que aterrice `X.4`, y el estado vacío lo explica en pantalla para que no
  se lea como un error.
- **API de solo lectura del padrón para AeroLink (`X.3`, ADR-0002 Fase 1).**
  Aeronaves, operadores y centros de costo expuestos para que AeroLink resuelva
  seriales sin duplicar el inventario. Scope nuevo sobre el DRF que ya existía,
  no una aplicación nueva.
- **Pronóstico de viento y ráfagas sobre el área de vuelo (`R8.1`, ISO 8.1).**
  En la ficha del plan geoespacial, para el día en que empieza el permiso
  vinculado (no "hoy", que sería peor que nada para un plan del mes que viene).
  **La llamada se hace del lado del servidor**, así que la CSP no cambia; se
  eligió Open-Meteo porque no requiere API key; y **está apagado por defecto**
  (`WEATHER_ENABLED`), de modo que un despliegue que no lo active conserva la
  propiedad de cero llamadas salientes.
- **Exportación PDF del reporte de cumplimiento (`R6.4`).** Con `reportlab`
  (puro Python, sin paquete de sistema que instalar en la VM). Junto a
  CSV/XLSX/DOCX, que ya existían.
- **Comparación contra el período anterior en el reporte web (`R6.4`).** Ya
  existía en el correo ejecutivo; ahora la web y el correo leen la **misma**
  función en vez de dos copias.
- **Agrupar alertas del mismo origen y resolverlas juntas (`R6.3`).** Una póliza
  de flota que vence en una fecha y cubre varias aeronaves se ve como una fila,
  con un botón que pide **un motivo compartido** — antes había que escribir el
  mismo motivo N veces.
- **Resolver una alerta exige un motivo / causa raíz (`R6.2`, ISO 10.2).**
  `Alert.resolution_reason`. Los llamadores automáticos siguen sin motivo a
  propósito: no hay humano a quien preguntarle.
- **Recordatorio del día 15 de revisiones mensuales pendientes (`R6.5`).**
  Comando nuevo que escala a Dirección lo que nadie firmó. **Nunca crea ni
  modifica una revisión**, solo reporta — así un fallo del cierre de fin de mes
  no queda enmascarado como "todo en orden".
- **"Documentos de la empresa" como repositorio real (`R4.6`).** Búsqueda por
  título, filtro por categoría y exportación CSV, donde antes había un listado
  plano sin filtros.
- **Cuatro tipos de documento nuevos (`R7.3`, `R4.8`).** Certificado de
  calibración GNSS/RTK (vigencia vigilada, ISO 7.1.5), Certificado AOC,
  Procedimiento o manual de la empresa, y Aviso Mensual de No Operación.
- **Habilitaciones en la ficha del operador (`R5.8`).** Con tipo, fechas e
  insignia de vencido, reemplazando el texto libre que decía lo mismo sin fecha.
  La sección del menú se ocultó (la vista sigue viva).
- **Flujo real de mantención con taller externo (`R5.1`).** Camino largo
  `enviado → en taller → terminado → en tránsito → completado` junto al corto
  original, ligado al historial del equipo: la aeronave se marca "en mantención"
  y vuelve a "casa matriz" sola, reusando la señal que ya generaba el rastro de
  movimientos.
- **Ficha de aeronave como expediente (`R5.4`, `R7.1`).** Historial de
  mantenciones completadas y **horas de vuelo acumuladas** (ISO 7.1.3).
- **Asignación múltiple de aeronaves y selectores con modelo y serie
  (`R5.5`/`R5.6`).**
- **Seguimiento del trámite del seguro JAC (`R5.7`).** Distingue "en trámite" de
  "sin seguro pedido", que antes se veían igual.
- **Importador del repositorio documental de `Z:` (`R4.1`/`R4.3`/`R4.5`).** Con
  modo informe obligatorio antes de `--apply`, y campos de procedencia
  (`content_sha256`, `source_reference`, `R4.2`) para que una reimportación no
  duplique.
- **Columna, búsqueda y CSV del registro de movimientos (`R5.3`).**
- **Diseño de las 4 cláusulas ISO que quedaban (`R7.4`–`R7.7`).**
  [docs/dev/iso-r7-design-plan.md](docs/dev/iso-r7-design-plan.md) — entregable
  de diseño, no implementación, que es lo que el bloque pedía.

### Changed

- **Alertas: lo terminado o reemplazado deja de ser pendiente (LV-476).** Un permiso caducado, rechazado, de una faena sin operación o reemplazado por otro vigente de la misma faena, y los documentos que cuelgan de él, ya no cuentan como alerta pendiente: el motor no los crea, `generate_alerts` y `expire_permissions` resuelven (no borran) las que ya estaban abiertas, y la lista de vencimientos del panel no los muestra. La carta o autorización que repite la fecha de su permiso tampoco genera aviso propio: el aviso es el del permiso. Sin migración.

- **`Aircraft.serial_number` es único y normalizado (`X.1`).** Es la llave de
  cruce con AeroLink y con las carpetas de `Z:`. Las 4 discrepancias contra el
  repositorio se resolvieron **contra el registro físico, no adivinando**: 2 eran
  espacios espurios, y en las otras 2 el valor correcto era el que ya tenía la
  app (las carpetas de `Z:` son las que están mal).
- **Insignia "Sin PDF" en la lista de operadores (`R4.7`).** La fecha de vigencia
  DGAC se tipea a mano y no decía nada sobre si el PDF de la credencial estaba
  cargado; ahora sí.
- Dependencia nueva: `reportlab>=4.2,<5`. **Requiere `uv sync` al desplegar.**

### Fixed

- **Completar la tarjeta del tablero ahora sí resuelve su alerta (`R6.1`).** El
  cierre era unidireccional, así que una acción correctiva podía quedar
  inconsistente entre las dos vistas. Detalle no obvio: tuvo que ser `post_save`,
  no `pre_save`, o la segunda escritura de `Alert.resolve()` se perdía.
- **Los movimientos de recursos registran quién los hizo (`R5.2`).** Un registro
  de movimientos sin autor no sirve como evidencia ante un auditor. Cubrió
  también un tercer caso que el plan no listaba: editar la ubicación de una
  aeronave.
- **Orden de operaciones de la migración `0028` (`X.1`).** Reventaba con
  aeronaves de serial en blanco. Se descubrió corriendo contra el demo: la copia
  del respaldo con que se probó primero no tenía ninguna, así que ahí el error
  era silencioso.
- **Paginación desactualizada tras buscar en la lista de documentos.** La página
  completa no renderizaba el contenedor que el intercambio htmx necesita, así que
  el paginador quedaba obsoleto en silencio.

### Security

- **La descarga de documentos tiene test de aislamiento entre organizaciones
  (`V.3`/F-05).** El control ya estaba en el código; lo que faltaba era la
  prueba, y un control de seguridad sin prueba está a un refactor de regresar en
  silencio. **Con esto se cierra uno de los dos pendientes que `v0.4.0-beta`
  declaró para la 1.0** (el otro, `T2.1`, ya estaba cerrado).
- **Validación de esquema en la llamada de clima (`R8.1`).** `urlopen` acepta
  `file://`, así que una URL mal configurada habría sido una lectura de archivo
  local. Lo detectó `bandit` y se corrigió validando el esquema, no silenciando
  el aviso.

### Revisión en vivo sobre producción, el mismo día (LV-66 a LV-73)

El usuario revisó `p340` con datos reales inmediatamente después del despliegue.
Lo encontrado ahí:

- **[P0] Se arregló una pérdida de datos silenciosa en todas las fechas
  (`LV-73`).** Cada `<input type="date">`/`time`/`datetime-local` se mostraba
  **vacío aunque la base tuviera el dato**, y guardar el formulario **lo
  borraba**: el valor se emitía en formato chileno (`21/08/2026`) y esos campos
  sólo aceptan ISO, así que el navegador lo descartaba. Editar cualquier dato de
  una aeronave borraba la vigencia del seguro JAC, y con ella su alerta, su fila
  del calendario y su aporte al reporte. Afectaba a **todos** los formularios de
  escritura. Se encontró abriendo el navegador para verificar otra cosa — ningún
  test lo habría visto, porque el HTML *contenía* el valor.
- **Renovar una vigencia ahora cierra su alerta sola (`LV-71`)**, dejando el
  motivo *"Vigencia renovada al AAAA-MM-DD (cierre automático)"*. Antes había que
  renovar **y** resolver a mano, y eso aplicaba a la mayoría de las alertas
  reales. El cierre queda trazable para ISO 10.2 sin que nadie lo escriba.
- **Se quitó el "Resolver" conjunto de las alertas agrupadas (`LV-68`).**
  Agrupar por (regla + fecha) asumía que una fecha compartida implica una causa
  compartida; los datos reales mostraron dos aeronaves con pólizas distintas
  venciendo el mismo día, y un motivo único firmado sobre hechos independientes
  es evidencia falsa. El agrupado visual se mantiene; cada alerta se resuelve por
  separado.
- **"Seguimiento de alertas" salió del menú (`LV-69`/`LV-69b`)** por decisión del
  usuario, junto con los botones que mandaban trabajo ahí. La lista de alertas
  quedó autocontenida. La vista sigue viva por URL.
- **Comando `refresh_geoplan_titles` (`LV-70`)** para los títulos de planes
  geoespaciales congelados con el formato de permiso anterior a `R2.2`.

### Interno

- `HANDOFF.md` pasó de ~900 a 72 líneas: había derivado a bitácora de sesiones,
  que su propio encabezado prohíbe. El contenido operativo se movió a
  `docs/compliance-setup.md` y los gotchas acumulados a una sección
  **"Lecciones operativas"** en `AGENTS.md`.
- El runbook de la VM se corrigió con el despliegue real: **`set -a` no es
  opcional** al cargar el entorno (sin él `manage.py` cae a `dev`), y el usuario
  de systemd es `example`, no `aero`.

## [0.4.0-beta] - 2026-08-04

Primera versión **beta**: de aquí en adelante el foco es estabilizar lo que ya
existe, no seguir agregando módulos nuevos. Cubre el bloque de planificación
geoespacial (KMZ/KML) y el de seguimiento operativo completos (BLOQUE
GEO/OPS), más ~30 hallazgos de una revisión en vivo con datos reales de la
DGAC (12 centros de costo, 41 operadores, 15 aeronaves). Pendiente,
deliberadamente, de una versión 1.0: **V.3** (aislamiento de `Document` entre
organizaciones, bloqueado por la migración de tenancy T3.2) y **T2.1**
(cerrar el IDOR de checklist/etapa en el tablero) — sin efecto mientras haya
una sola organización, que es el caso actual; ver `MASTER_PLAN.md`.

### Added
- **Seguimiento de alertas: degradado de urgencia y contador de vencidas
  (B3.3/B3.4).** Cada tarjeta muestra ahora si vence en 7/15/30 días o si ya
  está atrasada — con color, peso y una etiqueta propia (no solo color, para
  quien no lo distingue), usando los mismos límites que el reporte de
  cumplimiento. Cada columna suma, junto al total, cuántas de sus tareas están
  atrasadas.
- **El centro de costo puede tener un contacto del día a día distinto del
  administrador (LV-58).** La lista ya mostraba el administrador de contrato;
  ahora, cuando el responsable directo es un operador del padrón o un contacto
  externo, aparece como subtítulo — antes esa información no se veía en
  ningún lado.
- **"Reportar accidente / daño" en la ficha de la aeronave (LV-46).** Un botón
  marca la aeronave como "Mal estado" y abre de inmediato una mantención de
  emergencia, sin tener que llenar un formulario antes — la alerta de
  "Mantenciones abiertas" ya existente la recoge sola.
- **Importar un plan geoespacial (KMZ/KML) desde el permiso, con un clic
  (LV-50/LV-60).** La ficha del permiso ganó un botón "+ Importar plan"; y al
  llegar desde ahí, el plan **hereda el título y el centro de costo del
  permiso** en vez de pedirlos de nuevo — un plan vinculado a un permiso es su
  área de vuelo, no un registro aparte. De paso se cerró un hueco real: nada
  impedía antes que un plan quedara en un centro de costo distinto al del
  permiso que dice cubrir; ahora se rechaza.
- **Aprobar un permiso de vuelo exige el PDF de la DGAC (LV-51).** No se puede
  pasar a "Aprobado" sin tener adjunta la autorización real que emite el SIGO
  — evita que el estado en el sistema se adelante al papeleo.

### Changed
- **El menú lateral sigue el flujo de trabajo, no la estructura de datos
  (LV-61).** Antes lo que se configura una vez (padrón, asignaciones) ocupaba
  los primeros dos grupos y lo que se usa a diario (permisos, alertas) quedaba
  abajo. Ahora: **Vuelo** (Permisos → Planificación geoespacial → Vuelos →
  Calendario, en el orden en que ocurre) · **Cumplimiento** ·
  **Mantenimiento** (renombrado "Mantenciones", ya no colisiona de nombre con
  "Registros operacionales") · **Padrón** al final.
- **El tablero "Plan de acción" pasa a ser "Seguimiento de alertas" (LV-48),
  con su propio enlace en el menú (LV-55).** Ya no es un Kanban genérico: es
  donde se le hace seguimiento a la acción correctiva de cada alerta —el
  botón "Crear tarea" de una alerta y el reporte de aeronaves dañadas
  desembocan ahí. Se le quitó además la pestaña "Vista de calendario", que
  duplicaba el calendario general de la app.
- **El nombre del administrador de contrato es obligatorio en Centros de
  costo (LV-56).** Era el único de los tres tipos de responsable sin esa
  validación (Operador y Contacto externo ya la tenían).
- **Columnas normalizadas en Centros de costo, Aeronaves, Operadores y
  Habilitaciones (LV-57), y en Permisos de vuelo (LV-53).** Las cuatro listas
  del padrón y la de permisos ya siguen la misma distribución que el resto de
  la app (búsqueda en vivo, columna de identidad con subtítulo, acciones
  consistentes) en vez de una plantilla plana propia sin filtros.
- **El calendario ya no tiene tres sistemas de navegación superpuestos y
  desconectados (LV-47).** Los botones "← Anterior / Siguiente →" no movían
  el calendario real (FullCalendar los ignoraba); se quitaron, y el respaldo
  para cuando falla el JavaScript ahora sí funciona cuando realmente se
  necesita, en vez de estar oculto siempre.
- **Ficha del centro de costo en secciones agrupadas (LV-36)** y **textareas
  que empiezan en 3 filas, no en un bloque enorme (LV-35)**, consistente en
  todas las fichas.
- La pestaña "Equipo" del centro de costo pasa a llamarse **"Operadores"**
  (confundía con equipamiento/drones; "Equipos habilitados" sigue siendo la
  flota) (LV-37).

### Fixed
- **El reporte de cumplimiento mostraba 0% aunque hubiera vencimientos reales
  (LV-49).** Las vigencias DGAC (credencial del operador, seguro de la
  aeronave) ya disparaban alertas reales, pero el reporte solo contaba
  documentos — ahora las suma con los mismos rangos de urgencia.
- **Cinco lugares donde un permiso sin folio mostraba "None" como título
  (LV-52).** La ficha, la lista, el registro de vuelo, la pestaña de permisos
  del centro de costo y el respaldo sin-JS del calendario usaban el campo
  crudo en vez del texto ya resuelto (con su alternativa correcta cuando no
  hay folio).
- **Un `?doc_type=` o `?cost_center=` con un valor inválido en la URL del
  reporte rompía la página con un error (LV-54).** Ahora se ignora, como
  cualquier otro filtro que no coincide con nada.
- **El botón "Crear tarea" de una alerta no funcionaba (LV-45).** Faltaba
  sembrar el tablero de cumplimiento en el entorno — quedó documentado en el
  procedimiento de despliegue para que no vuelva a faltar.
- **Seis títulos de lista en inglés o mal capitalizados (LV-62)**, entre
  ellos "Flight Records" en Vuelos, "Alert Rules" y "Kanban Boards" —
  encontrados con una auditoría de las 21 páginas de lista de la app.
- Un comentario multilínea `{# ... #}` se renderizaba literal sobre la barra
  del calendario, en vez de ocultarse (LV-41); y las pastillas grises se
  fundían con la tarjeta en tema oscuro por bajo contraste de borde (LV-42).
- Las tareas programadas de vigencias DGAC y cumplimiento mensual ya quedan
  cableadas al calendario de tareas de Windows, no solo documentadas (LV-43).
- **Cargar un documento desde una ficha te sacaba de ella.** Subir un documento
  desde un centro de costo (u operador/aeronave/permiso) redirigía a la lista
  general de Documentos —que además ya no está en el menú—; ahora vuelve a la
  **ficha de origen, a su pestaña Documentos**.
- **Contraste malo de las pastillas en tema claro y oscuro.** Las clases
  `*-subtle` de Bootstrap traen `!important` y colores que no siguen el tema de
  la app, así que muchas etiquetas (chips de habilitaciones, tipos de entidad,
  estados) fallaban de contraste en uno u otro modo. Se define una **paleta de
  pastillas propia por familia** (azul/verde/cian/ámbar/rojo/gris) con tonos
  elegidos para leer bien —contraste AA texto/fondo— en **ambos temas**.
- **Textos que salían en inglés en producción.** El catálogo compilado
  (`django.mo`) estaba desfasado del `.po` y el despliegue no lo recompila, así
  que los textos nuevos (registros operacionales, cumplimiento mensual,
  vigencias DGAC, etc.) se veían en inglés. Se recompiló el `.mo`; al tocar el
  `.po` hay que recompilarlo (con `polib`, la VM no tiene `gettext`).

### Changed
- **Responsable del centro de costo por tipo (LV-34).** Un selector
  **Administrador / Operador / Contacto externo** muestra solo el campo que
  corresponde (y limpia los demás), en vez de tres campos paralelos que había
  que saber cuál llenar.
- **Formulario de permiso de vuelo más práctico (LV-38/LV-39).** Los operadores
  (~40) y la flota (~14) se muestran en una **grilla de varias columnas con
  scroll** en vez de una lista vertical larga (mantiene la selección múltiple), y
  el **Estado** va al inicio con el **número de permiso opcional** hasta que esté
  aprobado, para armar el permiso antes de tener el folio DGAC.
- **Pasada de diseño de la revisión en vivo (legibilidad + panel).** Las
  etiquetas y pastillas (chips de habilitaciones, tipos de entidad, estados) se
  leen ahora como pastillas en tema **oscuro y claro** —contorno, cuerpo y más
  peso de fuente— en lugar de fundirse con el fondo. Botones y cabeceras de
  tabla ganan contraste en oscuro y las filas quedan parejas. En **Aeronaves** se
  fusionó *Fabricante* dentro de *Modelo*, el centro de costo muestra su código
  (nombre en tooltip) y se compactó la columna de seguro, para que la tabla
  quepa sin scroll. El **panel** se
  reordenó: KPIs con el **número protagonista** repartidos en una grilla pareja
  (sin que una tarjeta quede suelta), pastillas de tipo/estado con más presencia
  en oscuro (menos opacas), la activación de cumplimiento
  pasó a una **franja compacta con estados**, los vencimientos suben arriba y
  los gráficos sin datos se ocultan (sin recuadros vacíos ni el duplicado
  "Tareas por etapa"). El buscador dice **"Buscar en AeroControl"**, el
  calendario deja de repetir el mes, y la lista general de **Documentos** sale
  del menú (la carga ya vive en cada ficha/sección).

### Added
- **Listas de asignaciones con columnas reales + calendario más limpio + VLOS/
  paracaídas como lista (LV-31/LV-25).** Las **asignaciones de operador y de
  aeronave** dejan la tabla genérica y muestran columnas propias (Operador/
  Aeronave, Centro de costo, Estado, Propósito, Desde). En el **calendario**, un
  permiso de varios días ya no se pinta en cada casilla: aparece como un solo
  marcador en su inicio con "→ hasta DD-MM". Y en la ficha de aeronave, **VLOS**
  y **Paracaídas** pasan de texto libre a una **lista** con los valores en uso
  (normalización suave: editar una fila antigua nunca rechaza su valor).
- **Registros operacionales por vuelo + cierre de cumplimiento mensual (LV-30).**
  Nueva sección **"Registros operacionales"** (*Cumplimiento*) para la bitácora
  (REG-015), el checklist RPA (LVE-003) y la inspección de dron (LVE-002):
  documentos por vuelo colgados de un centro de costo, filtrables por CC, mes y
  tipo, con subida prellenada. Y una **"Cumplimiento mensual"**: a fin de mes el
  comando `check_monthly_records` crea una revisión pendiente por cada CC que
  voló (vuelos vs registros del mes) y avisa a Dirección; cada pendiente queda
  como **alerta viva** hasta que Dirección la marca **Cumple/No cumple** (con
  notas y export CSV). El panel muestra "Registros del mes: X/Y centros al día".
- **Vigencias DGAC en las fichas: credencial del operador y seguro JAC de la
  aeronave (LV-29).** Ahora se registra en la ficha la fecha de *Vigencia* de la
  credencial DGAC de cada operador y la del *Seguro JAC* de cada aeronave (datos
  del SIGO). Aparecen como **columna** en las listas (badge Vencida/Por vencer),
  suman al panel de **próximos vencimientos**, generan **alerta** con las dos
  reglas opcionales nuevas (`seed_alert_rules --with-optional`) y salen en el
  **calendario** dentro del carril "Vencimientos". Para cargarlas en lote está
  `load_dgac_vigencias` (idempotente, `--dry-run`, `--file` CSV, reporta los no
  coincidentes) y para avisar a cada operador de sus vigencias por vencer o ya
  vencidas, `notify_expiring_credentials` (email al operador; timer opcional).
- **Enviar una aeronave a mantenimiento, y que quede como alerta hasta
  resolverse.** La ficha de la aeronave muestra sus mantenciones abiertas y tiene
  un botón "Enviar a mantenimiento"; con la regla de alerta de mantenciones
  abiertas, esa aeronave queda marcada en Alertas y el panel hasta que la
  mantención se completa, momento en que la alerta se cierra sola.
- **Cada ficha guarda sus documentos, y la empresa tiene su repositorio.** Las
  fichas de aeronave y operador ahora muestran y permiten subir sus documentos
  (resolución JAC, aeronavegabilidad, seguro, credenciales…), igual que ya hacía
  la del permiso; el centro de costo también. Renovar una credencial que vence
  guarda el histórico (reemplazo versionado). La ficha del permiso lista además
  sus planes geoespaciales (KMZ), así que carta y área quedan juntas. Y hay una
  nueva sección **"Documentos de la empresa"** (accesible desde el panel) para el
  AOC, los procedimientos y los formularios, con descarga y control de
  vencimiento.
- **Dashboard más accionable y con vencimientos reales (T5.4).** Los indicadores
  de aeronaves, operadores y alertas ahora son enlaces a sus listas, y el panel
  de próximos vencimientos ya no muestra solo habilitaciones: suma **documentos
  y permisos de vuelo** por vencer, cada uno con enlace directo a su ficha.
- **Registrar un vuelo desde su permiso es más rápido (T5.5).** Al crear un
  registro de vuelo desde la ficha del permiso, este queda prellenado y los
  selectores de piloto y aeronave se acotan al roster de ese permiso —sin tener
  que buscar entre todo el padrón ni arriesgar una combinación inválida.
- **Búsqueda global accesible y que lleva al detalle (T5.2/T5.3).** La búsqueda
  global existía pero no había forma de llegar a ella; ahora hay una caja en la
  barra superior. Y sus resultados de centros de costo, aeronaves y operadores
  abren la ficha del registro en vez de la lista, así que encontrar algo es un
  clic hasta el detalle.
- **Seguimiento de contratos, recursos y permisos (BLOQUE OPS, OPS-0..OPS-8).**
  Asignaciones por recurso (`OperatorAssignment`/`AircraftAssignment`, un
  operador o aeronave por centro de costo y período, con validación de
  solape) reemplazan aditivamente el antiguo par `Assignment` (que sigue
  intacto). Un log de movimientos append-only (`ResourceMovementLog`) registra
  cada asignación, reasignación, liberación y cambio de ubicación física de
  aeronave (casa matriz/faena/mantenimiento). Ficha del contrato
  (`CostCenterDetail`) con seis pestañas separadas (Resumen/Equipo/Flota/
  Permisos/Documentos/Historial, cada una acotada por su propio permiso) y
  timeline propio en la ficha de Operador y Aeronave. `FlightPermission` ahora
  espeja la autorización DGAC real: varios operadores y aeronaves (M2M) y un
  rango de vigencia (`valid_from`/`valid_until`) en vez de uno de cada uno en
  un solo día, con adjuntos (cartas) sobre el pipeline de documentos existente
  y un log de cuándo se vincula a un plan geoespacial. Filtro global por
  centro de costo en el dashboard. Diseño en
  `docs/dev/ops-contract-tracking-plan.md`.
- **Editor geoespacial KMZ/KML (BLOQUE GEO, MVP GEO-0..GEO-10).** Importar un
  KMZ/KML crea un plan versionado (documento canónico "AeroKML JSON" inmutable
  por versión); un mapa Leaflet (vendorizado con SRI, sin CDN) lo visualiza por
  carpetas con mediciones; con permiso de edición, Leaflet-Geoman permite
  dibujar/editar geometrías y guardar como nueva versión (API de commit con
  concurrencia optimista y dedupe). Workflow por rol
  (borrador→edición→revisión→aprobado/rechazado) y export KML/KMZ que reabre en
  Google Earth, copiando los recursos embebidos del original. Todo el parseo,
  validación y versionado vive en el servidor; la isla JS es una vista
  reemplazable. Diseño en `docs/dev/geo-editor-plan.md`.
- Centro de costo acepta un **contacto externo** (nombre y correo) como
  alternativa al **Operador responsable** para el resumen de vencimientos.
  Antes, el único destinatario posible era alguien del padrón de operadores
  RPAS; en la práctica el responsable puede ser un administrador, secretaría
  o un SSO ajeno al sistema. Si ambos están configurados, se prefiere el
  operador; el contacto externo se usa cuando el operador no tiene correo o
  quedó archivado.
- **Comando `seed_alert_rules`**: siembra idempotente del conjunto de reglas de
  alerta recomendado para una operación RPAS bajo DGAC (documentos y permisos de
  vuelo por vencer a 30 días), con `--with-optional` para habilitaciones y
  mantenimiento. Espeja a `seed_document_types` y convierte el paso "crear las
  reglas a mano" de `docs/compliance-setup.md` en un comando repetible.
- **Asignación masiva de operadores a un centro de costo**: el botón "+ Nuevo"
  de *Asignaciones de operador* ahora toma varios operadores a la vez y los
  lleva al mismo centro de costo en una sola acción, en vez de uno por uno. Un
  operador ya asignado en otro centro de costo se **mueve** (cierra la
  asignación previa y abre la nueva), integrado con el log de movimientos.
- **Chips de "Equipos habilitados" con color por tipo** en la lista de
  Habilitaciones: un color estable por `QualificationType` para diferenciar cada
  familia (Mavic/Matrice/Phantom/…) de un vistazo; las vencidas siguen en rojo.

### Changed
- **Dependencias:** `django-crispy-forms` 2.6 → 2.7 (pack de render de
  formularios, suite completa verde) y `gunicorn` amplía su rango a `>=23,<27`.
  `ruff` se mantiene en 0.15.22 a propósito: 0.16.0 cambia su set de reglas por
  defecto (224 issues nuevos de orden de imports), un cleanup aparte, no un
  drop-in. El resto de PRs de dependabot ya estaban en `main`.
- **Los formularios Kanban ya no muestran el campo técnico "Orden"**: la
  posición de columnas, tarjetas, etiquetas e ítems de checklist se maneja con
  arrastrar y soltar y se asigna en el servidor (las nuevas se agregan al final),
  así que el input numérico de orden — que el usuario nunca escribía a mano —
  sale de los cuatro formularios. (Refactor rescatado de una rama paralela que
  había quedado sin fusionar.)
- **El formulario de asignación de operador ya no pide fechas**: lo relevante es
  el centro de costo y el estado, así que la fecha de inicio se autollena con hoy
  y las fechas salen del formulario.
- **El nombre del centro de costo vuelve a ser editable** desde el formulario
  (opcional). Se había quitado en la simplificación anterior, lo que dejaba
  congelado el nombre que muestra la lista y obligaba a usar el admin técnico
  para crear o corregir un nombre como "Casa Matriz".

### Security
- **Aislamiento por objeto entre organizaciones (F-03/F-06).** Las listas ya se
  acotaban por organización; ahora también la **ficha, la edición y el
  archivar/restaurar** de centros de costo, aeronaves y operadores: abrir por URL
  el registro de otra organización devuelve 404. Sin efecto con una sola
  organización (el caso actual), correcto al centralizar varias.

### Fixed
- **La búsqueda en vivo y la paginación ya funcionan bien en todas las listas
  (F-13).** Dos problemas resueltos: los controles de paginación quedaban con el
  número de páginas anterior tras buscar (ahora se actualizan en la misma
  respuesta, *out-of-band*); y las listas con columnas propias (centros de
  costo, aeronaves, operadores, habilitaciones, asignaciones) mostraban las
  columnas genéricas al buscar en vivo (ahora cada una conserva sus columnas).

## [0.3.0-alpha] - 2026-07-27

Revisión completa V.1-V.39 (`AUDIT_CLAUDE.md`) sobre seguridad, estabilidad,
desempeño y experiencia de uso, más el cierre de T2.3/T2.4/T2.5 y R.10/T5.1.
Pendiente de esa revisión, y a propósito: V.3 (⛔ depende de T3.2, la migración
de tenancy) y V.10-V.12 (⬜ requieren una decisión de política, no son un bug).

### Fixed (revisión 2026-07-25: seguridad y estabilidad)
- El export CSV del tablero de trabajo devolvía todas las tareas de todos los
  tenants; la edición de tareas no comprobaba el acceso de edición al tablero y
  permitía moverlas a tableros ajenos; `/api-token/` aceptaba intentos de
  contraseña ilimitados. Todo acotado, con throttling anon de 10/min.
- SQLite ahora abre con WAL y timeout de 20 s: el middleware de auditoría
  estaba perdiendo eventos en silencio cada vez que un job nocturno retenía el
  lock de escritura.
- Un job interrumpido ya no queda registrado como éxito: `JobRun` nace "en
  ejecución" y solo pasa a ok/error al terminar.
- Alerta y tarea de seguimiento se escriben en una transacción; resolver o
  reabrir una alerta ya no puede dejar la tarea desincronizada.
- La API valida los valores antes de guardar (una fecha malformada daba 500).

### Changed (revisión 2026-07-25: desempeño)
- El tablero Kanban renderiza con un número fijo de consultas (antes ~1 por
  tarjeta más ~3 por columna); el informe de cumplimiento cuenta en la base en
  vez de iterar documentos en Python y respeta el filtro de centro de costo que
  ignoraba; el feed del calendario se acota a 92 días; los exports CSV van en
  streaming; índices nuevos en las fechas del calendario y los pares genéricos.

### Fixed (revisión 2026-07-25: experiencia de uso)
- Tipos de documento y reglas de alerta ya se pueden **editar** desde la UI
  (antes el botón Editar era un 404 y corregir un error exigía el admin
  técnico). Los botones Ver/Editar solo aparecen donde la ruta existe.
- El Centro de administración se muestra a quien tiene permisos de ver su
  contenido, no solo a `is_staff`.
- Los mensajes de aprobar/rechazar/completar salen en español (eran
  inextraíbles para el catálogo); las validaciones de asignaciones pasan por el
  catálogo como el resto.
- Resolver o deshacer una alerta vuelve a la lista filtrada donde estabas, con
  confirmación; importar CSV confirma cuántas filas entraron y ofrece deshacer
  la importación desde la propia página (el revert existía pero no estaba
  enlazado en ninguna parte).
- El arrastre del Kanban avisa cuando está desactivado por cualquier filtro
  (antes se apagaba en silencio con estado, etiqueta o búsqueda).
- El badge de alertas se oculta en 0 (mostraba un "0" rojo permanente) y
  anuncia sus cambios a los lectores de pantalla.

### Added (revisión 2026-07-25: tanda E)
- **Archivar y restaurar desde la interfaz** para centros de costo, aeronaves,
  operadores, asignaciones y habilitaciones: botón en la página de detalle
  (permiso de borrado) y Restaurar en la lista filtrada por Archivado (permiso
  de cambio), con auditoría. Antes retirar un registro exigía el admin técnico
  y el filtro "Archivado" nunca devolvía nada útil.
- Archivar un centro de costo con operadores o aeronaves activos pide
  confirmación mostrando cuántos dependientes tiene y qué implica (sus
  vencimientos dejan de vigilarse). El resumen diario además reporta los
  centros archivados que aún tienen dependientes activos, en vez de callar; y
  ya no notifica a operadores responsables archivados.
- El dashboard detecta el módulo de cumplimiento sin configurar y guía los tres
  pasos en orden (tipos de documento → documentos → regla de alerta), con
  enlaces y marcas de avance. La tarjeta anterior exigía que *todo* estuviera
  vacío, así que con el padrón cargado nunca podía aparecer.
- Las tablas vacías distinguen "aún no hay nada" (con enlace para crear el
  primero) de "ningún registro coincide con los filtros" (con limpiar filtros).

### Fixed (revisión 2026-07-25: tanda E)
- Los botones Volver ya son enlaces reales: `javascript:history.back()` no
  hacía nada al llegar desde un correo del resumen o un marcador. El detalle
  ofrece Volver a la lista, Editar y Archivar.
- Los errores de validación en modales reciben el foco (el re-render HTMX de un
  formulario inválido no disparaba el evento de apertura y los errores
  aparecían sin anuncio).
- Deduplicados los dos bloques responsive en conflicto de `app.css` (56 vs
  58px, ancho por token vs fijo): editar el primero no cambiaba nada.
- Nombres de modelo traducidos en los mensajes ("Operador archivado", no
  "Operator archivado").

### Fixed (autorización de lectura)
- `/calendar/`, el feed de eventos, el tablero Kanban y sus dos fragmentos HTMX
  exigían solo sesión iniciada: un usuario sin ningún permiso veía todas las
  matrículas, operadores y centros de costo en los desplegables de filtro. Cada
  fuente de eventos se filtra ahora por el permiso `view_*` de su propio modelo,
  y cada desplegable por el del modelo que lista. El parámetro `?types=` se
  acota a lo permitido, así que una consulta manipulada no puede ampliar el feed.
- El rol **Viewer** se definía como "todo permiso cuyo código empieza con
  `view_`", lo que en la base real eran 35 permisos incluidos
  `authtoken.view_token`, `auth.view_user`, `sessions.view_session` y
  `core.view_auditevent`: el rol de solo lectura podía leer los tokens de API y
  la traza de auditoría. Ahora son 20 permisos operativos explícitos.

### Changed
- **`TIME_ZONE` pasa de `UTC` a `America/Santiago`** (configurable por entorno).
  El proyecto tenía dos nociones de "hoy" que discrepaban cuatro horas cada
  tarde: la fecha del sistema operativo (`date.today()`) y la de la zona del
  proyecto, que es la que usa la base para los filtros `__date`. Ahora el
  horizonte de vencimientos, el resumen diario, la ventana de alertas y el
  período del informe leen todos la misma fecha, y es la del calendario del
  operador.
- `.github/pull_request_template.md` con casillas derivadas del Definition of
  Done de `AGENTS.md`, sección de riesgo (datos existentes, permisos) y un
  apartado para declarar lo que el PR deja fuera.
- `openspec/`: los cinco changes completados pasan a `changes/archive/`, así que
  `changes/` solo contiene trabajo vivo.

### Fixed
- El informe de cumplimiento tomaba el fin del período de `date.today()` (fecha
  del sistema operativo) mientras filtraba `resolved_at__date`, que la base
  evalúa en la zona del proyecto. Con `TIME_ZONE="UTC"` y la máquina al oeste de
  Greenwich, las dos discrepan cuatro horas cada tarde y toda alerta resuelta en
  esa franja desaparecía del período sin aviso.

## [0.2.0-alpha] - 2026-07-24

Estabilización (`MASTER_PLAN.md` FASE 0 + higiene del Bloque 0), integración
Alertas⇄Kanban (BLOQUE 1, backend), notificaciones y operación programada
(BLOQUE 2), reportes ejecutivos (BLOQUE 6) y robustez de reglas (BLOQUE 4
parcial). Las dos líneas de trabajo paralelas (`codex/impeccable-ui-audit` y
`codex/stabilization-blocks-0-6`) quedaron fusionadas antes de este release.

### Added (BLOQUE 1 — Alertas ⇄ Kanban, backend)
- `AlertRule` puede generar una tarea Kanban: campos `create_kanban_task`,
  `target_board`, `target_stage` con validación de coherencia.
- `generate_alerts` crea una `KanbanTask` vinculada a la alerta
  (`source_object`), con prioridad por urgencia (vencida/≤7 días/resto),
  `due_date` del campo vigilado y responsable derivado cuando la entidad
  vigilada es o expone un operador. Idempotente.
- Al resolver una alerta —o al reemplazar el documento vencido— la tarea
  vinculada se mueve automáticamente a la etapa "completada" del tablero,
  registrando el movimiento en `AuditEvent`.
- Comando `init_dgac_board`: tablero "Cumplimiento DGAC" con sus etapas y
  etiquetas de trámite (idempotente).

### Added (BLOQUE 2 — Notificaciones y operación programada)
- Modelo `JobRun`: cada ejecución de `generate_alerts`, `send_alert_digest` y
  `backup` queda registrada con inicio, fin, resultado y resumen, así que se
  puede comprobar si las tareas programadas realmente corrieron. Visible en el
  admin en modo solo lectura.
- Comando `send_alert_digest`: envía a cada responsable de centro de costo un
  resumen de documentos y habilitaciones agrupados por urgencia (vencidos, 7,
  15 y 30 días), con `--dry-run` para revisar sin enviar. Si un centro de costo
  no tiene destinatario, lo informa y continúa con los demás.
- Configuración de correo por entorno (`EMAIL_*`, `DEFAULT_FROM_EMAIL`,
  `SITE_BASE_URL`). Sin `EMAIL_HOST` el correo se imprime en consola.
- Campo **Operador responsable** en centro de costo: destinatario de los
  resúmenes. El campo de texto anterior no permitía contactar a nadie.
- `scripts/schedule_tasks.ps1` para registrar los tres trabajos diarios en el
  Programador de tareas de Windows, y `docs/scheduled-operations.md` con el
  procedimiento completo y su equivalente en cron.

### Added (BLOQUE 6 — Reportes ejecutivos)
- **Reporte de estado documental** (`/compliance/report/`, enlazado en el panel
  lateral): porcentaje de documentos vigentes por centro de costo, vencimientos
  a 7/15/30 días, vencidos, alertas abiertas con su antigüedad y tiempo medio
  entre la detección de una alerta y su resolución. Filtros por centro de costo,
  tipo de documento y rango de fechas, con exportación a Excel, Word y CSV
  presentable ante jefatura o DGAC.
- Comando `compliance_report` con las mismas cifras, que además puede escribir
  el Excel en una carpeta indicada.
- Comando `send_executive_report --period week|month`: envía el informe
  ejecutivo comparando el período con el anterior (marcando si cada indicador
  mejoró o empeoró) y adjunta el Excel. Destinatarios del grupo *Dirección* o
  indicados con `--to`; `--dry-run` permite revisar antes de enviar. Registrado
  como tarea semanal.
- `bootstrap_roles` crea también el grupo *Dirección* (vacío y sin permisos: es
  una lista de destinatarios, no un rol), para que montar un entorno no dependa
  de leer el código del comando para descubrir que el grupo debe existir.

### Added (BLOQUE 4 parcial — Robustez de reglas y deuda de datos)
- Las reglas de alerta ya no aceptan texto libre: la entidad y el campo a
  vigilar se eligen de una lista validada contra los modelos reales, así que una
  regla mal escrita se rechaza al crearla en vez de fallar en silencio cada
  noche. Las reglas existentes se normalizaron automáticamente; las que no se
  pudieron resolver quedaron archivadas con una nota explicando el motivo.
- Comando `find_duplicate_operators`: lista los operadores que parecen ser la
  misma persona ingresada dos veces, con sus diferencias campo a campo y cuántos
  registros apuntan a cada uno. Con `--apply --group` fusiona un grupo: mueve
  todas las referencias al registro que se conserva, archiva el duplicado con
  nota y deja constancia en la auditoría. No borra nada y no tiene modo masivo.

### Changed
- `on_delete` de `Document`/`Alert`/`AlertRule`/`PermissionHistory`/
  `MaintenanceHistory` cambiado de `CASCADE` a `PROTECT`: el historial de
  cumplimiento ya no se puede perder por borrado en cascada.
- La vista de detalle ya no muestra columnas internas (identificador UUID,
  fechas de auditoría, marca de archivado, tenant) al usuario final.

### Fixed (legibilidad y contraste, revisión en vivo)
- Alertas y tarjetas Kanban mostraban `Qualification object (uuid)` por falta
  de `__str__` en varios modelos; ahora muestran la entidad legible.
- Lista de alertas rediseñada: entidad, regla y badge de vencimiento/atraso
  en lugar del UUID y el mensaje repetido.
- Contraste de los títulos de grupo del panel lateral: 3.79 → 8.06:1 (AA).
- El contador de alertas ya no desaparece al contraer el panel lateral.
- Badges de etapa del Kanban (las clases existían en las plantillas pero no
  en el CSS) y énfasis visual para tareas atrasadas, con icono además de color.
- Gráficos del panel: paleta ilegible en modo oscuro (1.16 → 5.03:1), etiquetas
  con valores crudos de base de datos, y conteos que incluían registros
  archivados. Los gráficos ahora recolorean al cambiar de tema.
- Calendario: los eventos del mes ya no se cortan a media palabra; etiqueta
  completa en el tooltip y colores adecuados en modo oscuro.
- Icono de "Vuelos" diferenciado del de "Aeronaves".
- Traducciones faltantes (~19 cadenas) y dos cadenas que no seguían la
  convención de idioma del proyecto.

### Fixed
- Dashboard: `TemplateSyntaxError` por bloque `extrahead` duplicado que
  causaba un 500 en toda sesión tras el login.
- Mantenimiento: el flujo de cierre (`in_progress → completed`) quedaba en
  un callejón sin salida porque `record_detail.html` nunca renderizaba
  `completion_form`; ahora se puede completar una mantención desde la UI.
- `scripts/verify.ps1` no comprobaba el código de salida de cada paso y
  podía reportar éxito con la suite de pruebas en rojo.

### Added
- Umbral de cobertura real (`fail_under=83` en `pyproject.toml`), reemplazando
  la medición sin consecuencias que tenía CI.
- Test que compila las 43 plantillas HTML (`apps/core/test_templates.py`)
  para atrapar errores de sintaxis que `manage.py check` no detecta.
- Pruebas para `apps/maintenance` (antes sin ninguna) y para
  `generate_alerts` (antes 0% de cobertura).
- Índices en `Alert(is_resolved, is_active)`, `Document(expiry_date,
  is_current_version)` y `KanbanTask(board, stage, order)`.
- Log JSON estructurado (`compliance.alerts`) cuando `generate_alerts`
  descarta una regla inválida.
- `AUDIT_CLAUDE.md` (auditoría técnica) y `MASTER_PLAN.md` (tablero de
  bloques de trabajo, fuente de verdad del roadmap).
- `AGENTS.md` ampliado: precedencia documental, contrato de permisos de
  lectura, Definition of Done por tipo de cambio, convención de ramas.

### Changed
- `docs/` reorganizado: documentación de producto en la raíz **de `docs/`**
  (`docs/SECURITY.md`, `docs/chapter1-import.md`, `docs/frontend-boundary.md`,
  `docs/postgresql-readiness.md`); notas internas y bitácoras de desarrollo
  movidas a `docs/dev/`.
- Rutas de ejemplo en `README.md`, `.env.example`, `ARCHITECTURE.md` y
  `docs/chapter1-import.md` genericizadas (ya no exponen la ruta personal
  del equipo de desarrollo original).
- `openspec/config.yaml` y `docs/dev/03-Roadmap.md` sincronizados con el
  estado real del proyecto (afirmaban falsamente que no había runner de
  tests configurado).
- Código reformateado con `ruff format` (sin cambios de comportamiento).

### Removed
- `.agents/skills/impeccable/` (tooling de terceros vendorizado, ~62.700
  líneas sin relación con el producto), `prompts/` (instrucciones
  obsoletas) y `.atl/skill-registry.md` (rutas absolutas de una máquina
  personal).

## [0.1.0-alpha] - 2026-07-23

Primera fase de estabilización, según `BACKLOG.md`. Estado del repo:
`main` en el merge del PR #9 ("resource planning, calendar and action
plan").

### Added
- Flujo de permisos de vuelo y bitácora de vuelos, con validación cruzada
  de aeronave, operador, fecha y horas.
- Calendario unificado de operaciones y mantenimientos; historial
  automático de cambios de estado.
- Tablero Kanban con arrastrar y soltar, prioridades, asignación a
  operadores y filtros persistidos en URL.
- Dashboard con gráficos (Chart.js) y exportación CSV con neutralización
  de fórmulas.
- Tema claro/oscuro, iconografía semántica, marca AeroControl e interfaz
  bilingüe ES/EN.
- Flujo de documentos: creación, versionado, reemplazo y descarga
  autenticada.
- Roles estándar (`bootstrap_roles`) con permisos por operación; pruebas
  de autorización (403) en escritura.
- Respaldo local con manifiesto, checksum SHA-256 y verificación;
  restauración con protección contra sobrescritura accidental.
- Entorno reproducible con `uv`, `pytest`, `ruff`, `bandit`, `pip-audit`,
  CI (GitHub Actions) y Dependabot.
- Importación validada de datos oficiales (Capítulo 1): centros de costo,
  aeronaves y operadores, con vista previa y reversión transaccional.
- API DRF de solo lectura + escritura acotada para tareas Kanban, con
  autenticación por token y documentación OpenAPI.

[Unreleased]: https://github.com/DovaCrii/AeroControl/compare/v0.4.0-beta...HEAD
[0.4.0-beta]: https://github.com/DovaCrii/AeroControl/compare/v0.3.0-alpha...v0.4.0-beta
[0.3.0-alpha]: https://github.com/DovaCrii/AeroControl/compare/v0.2.0-alpha...v0.3.0-alpha
[0.2.0-alpha]: https://github.com/DovaCrii/AeroControl/compare/v0.1.0-alpha...v0.2.0-alpha
[0.1.0-alpha]: https://github.com/DovaCrii/AeroControl/releases/tag/v0.1.0-alpha
