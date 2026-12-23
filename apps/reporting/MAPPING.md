# Informe Mensual RPA — mapeo campo → modelo real

Cada hoja del payload de `SPEC_REPORTE_MENSUAL_RPA.md` §3, contra lo que existe
hoy en el repo. **La especificación no asume nombres de modelos a propósito**, y
este archivo es la contraparte: dice de dónde sale cada dato.

Se escribe antes del código de render porque la §6 del SPEC ("datos que
probablemente falten") **acertó en dos de siete y erró en el que marcaba como
bloqueante**. Sin este mapeo, R2–R4 vuelven a construir lo que ya está.

> **Regla que manda sobre todo lo demás**: el informe nunca inventa un dato.
> Sin valor en la base, el campo se renderiza como pendiente (ámbar punteado), no
> como cero. `valor: null` es un resultado válido y esperado.

---

## ⚠️ La estructura real del informe emitido, que difiere del SPEC

El informe de agosto **ya se emitió** a la DGAC:
`OneDrive/DGAC/INFORMES/Agosto2026/JEJ-GTE-CT-INF-RPA-2026-08_Agosto2026.pdf`.
**Ese PDF, y no la especificación, es la referencia de qué hay que producir** — el
SPEC describe 6 artboards y el informe emitido tiene **5 páginas** con otra
división:

| Página | Contenido | De dónde sale |
|---|---|---|
| 1 | Portada: código, período, elaborado por / dirigido a, alcance del ciclo, fecha de corte, estándar `JEJ-GRI-SS-INS-096 Rev. 0` | Constantes + período |
| 2 | **1 Resumen ejecutivo**: 6 indicadores en tarjetas + 4 hallazgos redactados | Cifras de la base; **hallazgos escritos a mano** |
| 3 | **2 Permisos vigentes**: el ciclo de 4 pasos, una observación del período, y la tabla de 11 permisos (N° JEJ, N° DGAC, CC, operadores, aeronaves, vigencia, días) + las solicitudes en trámite | Tabla de la base; **observación escrita a mano** |
| 4 | **3 Cobertura por Centro de Costo**: tabla de 12 faenas con permisos vigentes, próximo vencimiento, días y estado; más cobertura del padrón y concentración operacional | Todo de la base |
| 5 | **4 Plan de normalización**: 4 fases con criterio de cierre + tabla de exigibilidad progresiva | **Todo escrito a mano** (ver `LV-227`) |

**Los indicadores reales del cierre de agosto**, útiles como caso de prueba de los
colectores: 12 faenas registradas con operación RPA, 11 permisos vigentes, 7 de 12
faenas **sin** permiso vigente, 4 permisos por vencer en 60 días (uno en 17), 3
solicitudes en trámite, 0 incidentes. Del padrón de 41 operadores y 14 aeronaves,
sólo 10 y 6 están designados en permisos vigentes.

⚠️ **El dato que evita corromper datos reales**: *"la vigencia otorgada no es
uniforme. De los 11 permisos vigentes, 7 fueron autorizados por 3 meses y 4 por 2
meses. El calendario de renovación debe construirse sobre la fecha real de cada
resolución, nunca sobre un plazo supuesto."* Por eso `LV-224` **valida** el techo
de 3 meses y no calcula el vencimiento: calcularlo habría falseado 4 de 11.

✅ **La Fase 1 del plan (comprometida para octubre) ya está implementada**:
`LV-224` (vencimiento sobre la fecha real de cada resolución), `LV-225` (carta del
mandante) y `LV-226` (alertas 45/30/15 con el escalamiento del reparto de roles que
el informe describe). Desplegado el 2026-09-01.

Y la Fase 2 (noviembre) pide que *"el sistema no admita registrar un vuelo sin
permiso vigente en esa fecha"* — la mitad de eso la dejó puesta `LV-219`, que
rechaza un vuelo contra un permiso sin vigencia; la validación del rango de fechas
ya existía.

## Estado de la §6 del SPEC

| § | Dato | Estado | Dónde |
|---|---|---|---|
| 6.1 | Permiso con emisión, vencimiento y carta | **Existe** | `FlightPermission`. La carta del mandante se sumó en `LV-225`; el techo de 3 meses en `LV-224` |
| 6.2 | `especialista_documental` en Centro de Costo | **Falta** | — |
| 6.3 | Vencimiento de licencia y seguro JAC | **Existe** | `Qualification.expiry_date`, `Aircraft.insurance_expiry` (`LV-29`) |
| 6.4 | Registro DGAC de la aeronave con vigencia | **Falta** | Hay `Aircraft.registration` (matrícula), sin vigencia asociada |
| 6.5 | Capacitación operador ↔ modelo | **Por confirmar** | `QualificationType` es "DGAC rating per aircraft family": falta saber si la familia basta |
| 6.6 | Vuelo ↔ Registro Único de Misión (REG-016 Rev. 2, Act. 19; reemplaza bitácora REG-015, check list LVE-003, NEO y baterías) / inspección LVE-002 | **Por confirmar** | `FlightRecord` y `DocumentType.is_operational_record`; los tres códigos existen (`flight-log`, `rpa-checklist`, `drone-inspection`) |
| 6.7 | Incidentes según Anexo H | **Por confirmar** | `NonConformity` (R7.6), sin comparar contra el Anexo |

---

## `meta`

| Campo | Origen |
|---|---|
| `periodo`, `corte` | Argumento del command |
| `codigo` | Se compone: `JEJ-GTE-CT-INF-RPA-<periodo>` |
| `emite`, `en_conjunto_con` | Constantes del estándar `JEJ-GRI-SS-INS-096` |

## `kpis`

**Casi todos ya calculados.** No reimplementar: llamar.

| Campo | Función que ya lo da |
|---|---|
| `cc_con_operacion` | `CostCenter.objects.filter(is_active=True, operates_flights=True)` — `operates_flights` es de `LV-205`: `CC110`/`CC410` administran equipos y no vuelan |
| `permisos_operacion_vigentes` | `apps.compliance.kpis.permit_counts(today)["in_force"]` |
| `aeronaves_flota`, `operadores_registrados` | `Aircraft` / `Operator` activos |
| `operadores_licencia_vigente` | `Qualification.expiry_date` — ver `upcoming_expirations` para el patrón |
| `rpa_seguro_y_registro` | `Aircraft.insurance_expiry` **más el registro DGAC, que falta** (§6.4) → parcial |
| `vuelos_del_mes` | `FlightRecord` por `actual_date` en el período |
| `pct_habilitantes_vigentes` | Derivado del semáforo por CC (§4.2) |
| `pct_bitacoras_cargadas` | Depende de §6.6 → **pendiente** |
| `incidentes` | `NonConformity` en el período |

`operational_kpis()` agrupa varios de estos y trae además `on_time_execution` y
`survey_accuracy`, que el informe no pide pero existen.

## `centros_costo[]`

Punto de partida: **`permit_status_by_cost_center(today)`** (`LV-206`), que ya
parte de las faenas y no de los permisos — precisamente para que las que **no
tienen** ninguno aparezcan, que es lo que el informe quiere mostrar.

| Campo | Origen |
|---|---|
| `codigo`, `nombre` | `CostCenter` |
| `rpa`, `operadores` | Conteos por `cost_center` |
| `seguro_jac` | `Aircraft.insurance_expiry` → semáforo |
| `licencias` | `Qualification.expiry_date` → semáforo |
| `registro_dgac` | **Falta el dato** (§6.4) → `null` |
| `permiso_operacion.emitido` / `.vence` | `FlightPermission.valid_from` / `.valid_until`. ⚠️ **Pueden ser nulos** desde `LV-219`: un permiso solicitado no tiene vigencia, y eso no es "vencido" ni "vigente" |
| `permiso_operacion.dias_restantes` | `valid_until - corte`; `null` si no hay vigencia |
| `permiso_operacion.carta_mandante_solicitada` | Documento `client-authorization-letter` en el expediente (`LV-225`). `check_client_letters` ya hace esta consulta |
| `docs_nextcloud` | Sin equivalente; el repositorio documental es `Z:` (`import_document_repository`) |
| `especialista_documental` | **Falta el campo** (§6.2) → `null` |

## `dotacion`

`flota.por_modelo` sale de `Aircraft.model`, que es texto libre — así que los
cuatro modelos que el SPEC enumera hay que agruparlos contra los valores reales,
no asumirlos.

## `vencimientos_60d`

Todo esto lo responde ya **`upcoming_expirations(today, cutoff)`**
(`apps/dashboard/views.py`), que cubre habilitaciones, credenciales DGAC, seguros
JAC, documentos y permisos, cada uno con su enlace. `cartas_mandante` se suma
ahora que la carta es un tipo de documento con fecha opcional (`LV-225`).

## `brechas[]` y `compromisos_mes_anterior`

`NonConformity` tiene el flujo de hallazgo con responsable y plazo. Los
compromisos del mes anterior se leen del `ReportRun` previo, no se recalculan.

---

## Estado de la implementación

**R0/R2 hechos** (2026-09-01): `apps/reporting/` con `ReportRun` (migración
`reporting.0001`) y `builder.py`, que arma `meta`, `kpis` y `cost_centres`
llamando a las funciones que ya existían. 20 tests.

**R3 hecho** (2026-09-02), junto con `UX-06`: las cinco páginas en
`templates/reporting/`, la hoja A4 en `static/css/report-a4.css` y la vista
`/reporting/monthly/` (`reporting.view_reportrun`). Dibuja el `payload`
congelado si hay `ReportRun` del período y una vista previa en vivo si no, y lo
**declara en pantalla**: en el papel los dos son idénticos. 20 tests más.

⚠️ **Tres cosas del ZIP que conviene no volver a averiguar:**

1. **Son ocho plantillas y cinco páginas.** `p3_habilitantes` y `p4_dotacion`
   son variantes que no llegaron al PDF emitido —el `build_pdf.py` del propio
   ZIP arma `Main · Resumen · Permisos · Cobertura · Plan`— y `dato_ejecutivo`
   es **otro documento**, una hoja mensual aparte con su propio PDF.
2. **Las plantillas ya venían con `{% load static %}`** y `{% static %}`, así
   que el ZIP se escribió pensando en Django.
3. **`build_pdf.py` usa WeasyPrint**, que este repo descartó a propósito. No es
   la ruta del PDF: sirve como referencia de en qué orden van las páginas.

**R5 hecho** (2026-09-02): `manage.py generate_monthly_report` (idempotente,
`--force`, `--dry-run`), `ReportRun.freeze` y `ReportRun.approve`, más la vista
de aprobación. 22 tests más.

- **`freeze` vive en el modelo** porque lo llaman **los dos** caminos: el botón
  de la pantalla y el trabajo programado. Dos copias es cómo el informe que
  genera el timer y el que genera una persona empiezan a diferir.
- **El comando congela y no aprueba.** Aprobar es un acto de una persona.
- **`--force` emite revisión y nunca sobrescribe**; las anteriores quedan
  `superseded` con su `approved_by` intacto.
- **La narrativa viaja** a la revisión nueva. Borrarla obligaría a reescribir de
  cero, y ahí nadie nota que un hallazgo dejó de ser cierto.
- **Un mes mal escrito falla** en el comando y **cae al valor por omisión** en
  la pantalla, al revés a propósito: en la pantalla el parámetro llega de un
  enlace pegado a mano; en el comando alguien tecleó `--period` con una
  intención, y congelar otro mes en silencio es peor que no congelar ninguno.

✅ **Segregación de funciones: decidida el 2026-09-02, y no se separa.** Hoy
alcanza con `change_reportrun`, así que quien redacta la narrativa puede además
aprobarla — y **eso es correcto mientras redactor y firmante sean la misma
persona**, que es el caso: el usuario redacta y aprueba, como `root` o `usuario`.
Un permiso propio para aprobar habría creado una separación que no existe en la
organización, y una barrera que la única persona que la cruza tendría que
saltarse todos los meses.

⚠️ **La condición para reabrirlo, escrita ahora que se sabe por qué**: cuando
redactar y firmar dejen de ser la misma persona —por ejemplo si el Jefe de
Seguridad Aérea empieza a redactar y el Gerente de Operaciones Aéreas firma—,
entonces sí hace falta un permiso `approve_reportrun` propio y su fila en
`bootstrap_roles`. Mientras tanto, **la auditoría ya registra quién aprobó**, que
es lo que una evidencia ISO necesita.

Lo que **falta**: R6 (XLSX y envío, bloqueado por SMTP) y R7 (bitácoras, depende
de §6.6). La narrativa —hallazgos y observación del período— es `LV-227`, ya
hecha.

⚠️ **El timer no está cableado.** El comando existe y corre a mano; ponerlo en
`systemd` es paso de despliegue, no de código. El informe se emite **el día 5**
con corte al último día del mes anterior, así que el disparo natural es el día 1
o 2 — no el último día del mes, que es cuando el corte todavía no cerró.

**R4 hecho** (2026-09-02): `collect_permits` (la tabla permiso a permiso),
`collect_concentration`, el próximo vencimiento por faena dentro de
`permit_status_by_cost_center`, la ventana de 60 días en `permit_counts` y
`permit_band`. 23 tests más. **Las cuatro páginas quedan sin bloques pendientes
salvo la narrativa**, que es `LV-227` y ya se escribe en la app.

### La escala del permiso, y por qué no es la del documento

`digest.bucket_for` corta en **7/15/30** y llama "later" a todo lo que pase de
un mes. Para un permiso eso es tarde: su renovación exige **carta nueva del
mandante** y trámite ante la DGAC, que es por lo que la cadena de `LV-226`
empieza a avisar a los **45**. El informe emitido dibuja su leyenda en **30/60**
y ésa es la escala del documento — `permit_band` en `apps/compliance/kpis.py`.

⚠️ **No es una tercera paleta**, que era el riesgo que el plan anotó antes de
`UX-01`: los nombres son los mismos niveles de severidad de la aplicación
(`critical`, `warning`, `nominal`) y hay un test que lo fija contra
`BUCKET_BADGE_CSS`. **Lo que cambia es el corte, no el vocabulario**, así que el
rojo significa lo mismo en la bandeja, en el panel y en el papel. El color de
papel lo pone `report-a4.css`, porque un documento firmado no puede depender del
tema de quien lo abrió.

`soon_60` entra **junto a** `soon` y no en su lugar: el panel pregunta "qué se
me viene este mes" y el informe "qué hay que empezar a tramitar". Reemplazar
`soon` habría movido una cifra del panel sin que nadie lo pidiera.

### Definiciones que se decidieron acá y conviene no reabrir

| Qué | Cómo se define, y por qué así |
|---|---|
| Semáforo de la faena | El **peor** de sus habilitantes (§4.2), nunca el promedio. Sin permiso vigente es `critical` y no "sin banda": no poder volar es lo peor de la escala, no la ausencia de una |
| Próximo vencimiento | `Min(valid_until)` entre los vigentes. Con siete permisos el que obliga a actuar es **el primero en caer**; `Max` habría mostrado la fecha cómoda y escondido la urgente |
| Faena que depende de una persona | La **unión** de los operadores de todos sus permisos vigentes tiene un solo miembro. Contar "faenas con algún permiso de un solo operador" habría inflado la cifra con faenas que sí tienen suplente |
| Solicitud en trámite | Se lista en **su propio bloque**, con días en guion y sin banda. Mezclarla con los vigentes sugeriría que un trámite habilita a volar |

⚠️ **Las fechas del payload son ISO y el documento se lee `dd-mm-aaaa`.** El
filtro `as_date` existe por un defecto encontrado mirando la pantalla:
`{{ valor|slice:"5:" }}` sobre `2026-08-01` da `08-01`, que en un documento
chileno se lee como el 8 de enero. **No se guarda la cadena ya formateada en el
payload**: el payload es dato, y un informe congelado se re-renderiza con la
plantilla de hoy — con el formato guardado, un cambio de convención dejaría los
informes viejos con el formato viejo y sin forma de saber cuál es cuál.

## Trámites cruzados con la app (LV-459)

Una auditoría cruzó el informe con lo que la app muestra y halló ocho divergencias; las
reglas que quedaron (decididas por el usuario, «lo recomendado»):

| Qué | Regla |
|---|---|
| Qué filas entran (`collect_permits`) | Vivo **al corte** es el estado reconstruido (`status_at_cutoff`), no el de hoy. La consulta ya no filtra por `valid_from`: entran `requested`/`approved` y **cualquier** terminal (`denied`, `completed`, `expired`) con un movimiento posterior al corte. Un `requested` al corte cuenta como en trámite tenga o no fechas pedidas; si hoy está aprobado, la vigencia de hoy no se dibuja (el corte no la conocía) (A1–A3) |
| Aprobado que empieza después del corte | `payload["upcoming_permits"]` (+ `kpis.permits_not_started`, y `permits_not_started`/`next_start` por faena): **no habilita**, no cuenta en «X de N con permiso vigente», no es fila de `permits`. Rótulo «Aprobado, inicia dd-mm-aaaa». Equivale al `not_started` del panel (`permit_counts`). I8 comprueba cifra, filas y suma por faena (A5) |
| Renovación | Cada fila de `permits` trae `renews` (folio del permiso que renueva, o `None`). La faena con permiso vigente en banda crítica cuyo sucesor (`renews` apuntándole) está en trámite al corte, para **todos** sus críticos, dice «Renovación en trámite» (`renewal_in_progress`) y no «Renovar ahora» (A4); es la misma idea que el panel (LV-320) |
| Estado de la faena en la cobertura | `none` «Sin habilitación» = **nada pedido**; `awaiting` «En trámite»; `upcoming` «Aprobado, inicia dd-mm-aaaa»; ninguno habilita (M4) |
| Total «En trámite» de la sección 3 | `kpis.permits_awaiting_operating` = lo que suman las filas visibles; el total legal `permits_awaiting` incluye las faenas sin operación, cuyos trámites se dibujan en la línea «+ Sin operación». I4 compara el Total contra las filas visibles (A6) |
| Solicitudes SIGO (`FlightRequest`) | `payload["filed_requests"]` y `kpis.permits_awaiting_requests`: una solicitud **presentada** (`filed`) cuenta como en trámite de su faena si **al corte** estaba `filed` (historial `FlightRequestHistory`; sin historial, el estado de hoy con `filed_on` y `created_at` ≤ corte) y no tiene vinculado un permiso vivo al corte (con un `FlightPermission` vinculado en trámite no se cuenta doble). Una **preparada** no cuenta. Límites: sólo solicitudes activas hoy (no hay fecha de archivo) (A8) |
| Guardián contra el panel (M6) | Con corte = hoy: `kpis.permits_awaiting` = `permit_counts["awaiting"]` + las solicitudes SIGO `filed` activas del panel (las que «esperan respuesta»), salvo las que tengan un permiso vivo vinculado, que el informe no cuenta dos veces; y `permits_not_started` = `permit_counts["not_started"]`. Prueba: `test_lv459_permits_cross_check.py` |

## El corte temporal, y hasta dónde llega

**Hecho el 2026-09-02.** `panel_readiness` recibía la fecha de corte y la usaba
sólo para **comparar vencimientos**; la población salía de
`filter(is_active=True)`, o sea el padrón **actual**. Medido en producción: el
payload de agosto devolvía **42 operadores** y el informe emitido a la DGAC
decía **41**. Ahora la flota y el padrón se acotan además con
`created_at__date <= cutoff`.

**Va sin parámetro y siempre**, y eso es deliberado: con la fecha de hoy la
condición es verdadera para toda fila, así que **el panel no cambia** — y una
segunda función "igual pero con corte" es cómo el panel y el informe empiezan a
discrepar (`LV-188`, `LV-201`).

⚠️ **Lo que el corte NO hace, y hay que decirlo porque el informe va firmado:**

| Sí | No |
|---|---|
| Deja de contar lo que todavía no existía en la base | Reconstruir el padrón de esa fecha |
| Impide que un informe emitido engorde al cargarse fichas después | Saber quién estaba archivado entonces (no hay historial de `is_active`) |
| — | Distinguir la fecha del hecho de la fecha de carga: una ficha cargada a destiempo lleva su `created_at` de carga |

Es una **cota superior honesta, no una foto**. Archivar una ficha la saca
también de los informes anteriores, y hay un test que fija exactamente eso para
que nadie lea de más. **La cifra sólo queda estable cuando el informe se
congela** (`R5`): un `ReportRun` dibuja su payload guardado y ya no depende de
esta consulta.

**LV-369 — salir de la empresa sí se reconstruye.** Para quien tiene `Operator.left_company_on` se sabe *cuándo* se fue, así que el padrón al corte es exacto en el borde: **salió después del corte → cuenta** (estaba ese día); **salió en el corte o antes → no cuenta**. Se lee la fecha y no `is_active` (`registry.selectors.operational_roster(as_of)`, que `panel_readiness` llama con el corte). Para todo lo que no tiene fecha de salida —los datos que ya existen, y un archivado a secas— la salida es la de siempre: la tabla de arriba sigue valiendo. **Diferencia hoy-vs-corte, deliberada:** el panel y el catastro de hoy no muestran a un ex colaborador (la fecha de salida nunca es futura), y el informe de un mes en que aún estaba, sí. Pruebas de borde (antes, en y después del corte) en `apps/reporting/test_lv369_departure_and_the_cutoff.py`.

**Cómo medirlo en la VM antes y después de desplegar** — el número tiene que
bajar de 42 a 41, y si no baja es que `created_at` refleja la fecha de carga
masiva y no la del hecho:

```
uv run python manage.py shell -c "from datetime import date; from apps.dashboard.views import panel_readiness; print({c['key']: (c['count'], c['total']) for c in panel_readiness(date(2026,8,31))['readiness']})"
```

## "Sin fecha" no es "vencida"

El informe emitido decía **8 sin credencial vigente**; eran **7 sin fecha más 1
vencida**, y se arreglan distinto — una es cargar un dato que nadie ingresó, la
otra es un trámite ante la DGAC. Sumadas, la cifra no dice a quién llamar, y
además no conversa con el resto del documento: una fecha ausente **no genera
alerta** (`LV-29`: un nulo es "nunca se ingresó") ni aparece en la lista de
vencimientos. El panel ya hacía la distinción desde `LV-129`; el payload la
heredaba sumada y ahora trae `insurance_missing`/`insurance_lapsed` y
`credentials_missing`/`credentials_lapsed`.

## Notas de arquitectura que ya están decididas

1. ~~**`ComplianceSnapshot` existe y hace lo que `ReportRun.payload` quiere**~~ —
   **verificado y descartado**: ese modelo guarda seis contadores documentales en
   **columnas fijas** (`total`, `valid`, `expired`, `due_7/15/30`) por (fecha,
   faena), y existe para dar tendencia **diaria**. El informe es un payload
   heterogéneo emitido una vez al mes y sujeto a aprobación; meterlo ahí obligaría
   a colgar un JSON de una tabla de contadores y a convertir un registro diario en
   mensual. `ReportRun` **lee** snapshots cuando necesite tendencia: son fuentes,
   no rivales.
1. ⚠️ **El SPEC se contradice sobre la unicidad del período**, y se resolvió: su
   §1.1 pide `unique_together = [("periodo",)]` y su §5.1 dice que `--force`
   *"crea una versión nueva, no sobrescribe"*. `ReportRun` usa `(period,
   revision)`: el informe es un documento controlado —la portada del de agosto
   dice "Revisión 0"—, así que la revisión es parte de su identidad.
1. **`missing_fields` se guarda, no se recalcula.** El informe tiene que seguir
   diciendo qué faltaba **cuando se emitió**: si se recalculara, el de agosto
   mejoraría solo al cargarse los datos en septiembre y desaparecería la evidencia
   de la brecha que reportó. Misma lección que `LV-118` dejó en las alertas.
1. **Cero no es ausente.** Un cero afirma ("hay cero"), `None` es la ausencia de
   afirmación ("no se sabe"). Un `if not value` en `find_missing` los mezcla, y
   con ellos el informe puede declarar cumplimiento sobre un hueco de carga — va
   firmado ante la DGAC. Hay un test que lo fija, verificado rompiéndolo.
2. **El PDF no usa WeasyPrint.** El repo eligió `reportlab` a propósito: "pure
   Python, no system package (Cairo/Pango, wkhtmltopdf) required on the Ubuntu VM
   deploy". `apps/core/pdf.py` ya genera PDF con el membrete JEJ (`LV-144`).
   Decidido con el usuario: HTML en la app primero, PDF automático después.
3. **`openpyxl` ya es dependencia** — el anexo XLSX no necesita nada nuevo.
4. **El envío por correo está bloqueado**: SMTP es el único criterio en rojo del
   proyecto. Generar, ver y aprobar el informe **no** depende de él; enviarlo sí.
5. **Semáforo del CC = el peor de sus habilitantes**, no el promedio (§4.2). Un CC
   con cuatro verdes y un rojo es rojo.

## Act. 19 del Manual de Operaciones (`payload["manual"]`, LV-445)

Sección 5 del informe (**4 en el diseño 3**, LV-478: el plan de normalización pasó a ser el Anexo B), sólo si el corte es del 2026-11-10 en adelante (`manual.ACT19_EFFECTIVE`); antes la llave no existe y los informes anteriores se dibujan como se emitieron. Todo número es una hoja `{value, source, cutoff}`; `None` = «Pendiente», nunca 0.

| Ruta | Fuente | Regla |
|---|---|---|
| `manual.window` | corte | `[max(1.º del mes, 2026-11-10), corte]` |
| `manual.missions.rows[]` / `kpis` | `compliance.Document` (`flight-log`, REG-016) por faena | en plazo = cargado a más tardar el día siguiente a `issue_date`; importado en lote o sin fecha = sin evaluar; cierre mensual de `MonthlyComplianceReview` |
| `manual.missions.kpis.missions_flown` / `missions_without_record` | `operations.FlightRecord` | pares (faena, día); la faena es la **del permiso con que se voló** (`permission__cost_center`, LV-459 A7), y sólo sin permiso cae a la de la aeronave; `None` si no hay vuelos digitales |
| `manual.missions.kpis.reviewed_within_24h` / `reviews_total` | `compliance.MissionReview` (LV-447) de las faenas del informe, por `mission_date` en la ventana | revisadas a más tardar el día de `due_on` (hora local); `reviews_total` es el **denominador** («X de N revisados en 24 h», LV-459 M2); `None` en ambos si no hay ninguna revisión; en corte anticipado sólo lo revisado hasta el corte |
| `manual.inspections` | `Document` (`drone-inspection`, LVE-002) por aeronave de `operational_fleet()` | vigente / vencida / sin fecha / sin documento; `gaps` = matrículas no vigentes |
| `manual.evaluations` | `registry.KnowledgeAssessment` (LV-439: sólo aprobados) y `Document` REG-018/019 | `format`: `"act19"` si el padrón al corte tiene un intento activo de un tipo no `legacy`, si no `"lv158"`; `by_kind` (general, limitaciones, anual: vigentes / vencidas / sólo reprobadas / sin rendir; `None` en `lv158`): vigente = último aprobado de ese tipo con `expires_on` nulo o ≥ corte, y en los tipos por familia vigente si alguna familia lo está (LV-456) |
| `manual.maintenance` | `maintenance.MaintenanceRecord` activos **de la flota del informe** (`_fleet`; en corte anticipado, sólo los creados hasta el corte; LV-459 M3) y `maintenance.levels.level_statuses(aeronave, today=corte)` sobre la flota del informe | `due_by_level` / `due_soon_by_level` por aeronave (vencida en dos niveles cuenta 1), `level_without_data`, `levels[]` por nivel; `None` si ninguna aeronave tiene un nivel con dato. Las horas son las de la bitácora al construir el informe (LV-456) |

Invariantes I9 e I10 en `invariants.py`; avisos en `checks.manual_warnings`. Paginación medida en `pagination.V2_MANUAL_*` (`test_lv445_manual_pdf.py`).

**Interruptor `REPORT_MANUAL_SECTION_ENABLED` (LV-467, apagado por defecto).** Apagado, `collect_manual` devuelve `None` y el payload no lleva `manual`: no hay hoja del Manual, sus indicadores no entran en `missing_fields` ni en el aviso «Section N has M pending indicators», y `meta` no lleva `manual_reference` ni `internal_control_note` (el alcance vuelve al texto de antes de la Act. 19 si seguía siendo el de fábrica) y suma `meta.manual_section_pending`, la línea fija de portada «Sección «Cumplimiento del Manual (Act. 19)» en preparación…». Esa llave sólo la escribe un payload nuevo con el interruptor apagado: los congelados se dibujan como se emitieron. Se enciende con la variable de entorno (`docs/compliance-setup.md`), sin tocar código.

**Numeración dinámica de la hoja de flota e incidentes.** `fleet_sheet.fleet_section_number(payload)` da 6 si el payload trae `manual` y 5 si no; la hoja (título y subsecciones N.1–N.4) y la frase «Detalle en la sección N» del resumen la usan. Los informes congelados con `manual` siguen diciendo «6».

**Diseño 3 (LV-478).** El plan ya no es una sección, así que el Manual es la **4** (`fleet_sheet.manual_section_number`, título y subsecciones 4.1–4.3, y el aviso de `checks.manual_warnings` y el rótulo de `compare.compare_narrative`) y los incidentes son la **5** con el Manual y la **4** sin él (`fleet_section_number`). Los diseños 1 y 2 conservan 5 y 6/5.

## Flota al corte e incidentes (`fleet_status`, `incident_log`, LV-463)

Llaves **nuevas**: sólo existen en los payloads armados desde LV-463. Un payload congelado antes (`payload_2026_08`, `_10_v2`, `_11_manual`) no las trae y se dibuja, compara y verifica como se emitió (I11 e I12 y `checks.incident_warnings` las ignoran si faltan; `compare.py` muestra «—»). Nada regenera un payload viejo: el builder sólo corre al armar una revisión nueva. Lo escribe `fleet.py`; la definición de «no operativo» es `operations.grounding` (LV-462), la misma de «¿Puedo volar?».

**Todo al corte**, aunque el informe se arme después (noviembre se arma el 01-12 con corte 30-11): aeronaves y permisos con `created_at` ≤ corte (`manual.fleet_queryset`, la misma flota de la sección 5), permisos con `status_at_cutoff`, taller con `_status_at(..., MaintenanceHistory)` y sólo registros creados hasta el corte, documentos con la versión vigente al corte, niveles con `level_statuses(..., as_of=corte)`. **Única excepción: el incidente cuenta por la fecha del hecho** (`detected_on`), aunque se cargue en diciembre.

| Ruta | Fuente | Regla |
|---|---|---|
| `meta.built_on` | `timezone.localdate()` al construir | fecha de emisión («corte 30-11 · emitido 01-12»); ausente en los congelados |
| `fleet_status.rows[]` | `manual.fleet_queryset(corte)` + `grounding.fleet_grounding` | `{registration, cost_centre, operational, permit, reasons:[{code, since, as_of}]}`; `permit` = `in_force` (la nombra un permiso vigente **de su faena**), `pending` (sólo en trámite o aprobado por iniciar) o `null`; `since` `null` = Pendiente, nunca 0 · **LV-468: lista blanca de motivos.** `reasons` y `operational` del informe solo cuentan seguro vencido o sin fecha (`insurance_expired`, `insurance_missing`), servicio técnico (`workshop`, `airframe_maintenance`) y dañado o fuera de servicio (`airframe_damaged`, `airframe_retired`), por decisión del usuario («acá solo deben estar los informes, o cuando se lleva a servicio técnico, o cuando vence el seguro»). Quedan fuera `registration_missing`, `no_permit`, `document_expired`, `level_overdue` y `no_site`: un dron con solo esos motivos sale operativo. La constante es `fleet.REPORT_GROUNDING_CODES`; `grounding` y «¿Puedo volar?» siguen con todos sus motivos |
| `kpis.aircraft_total` / `aircraft_not_operational` / `aircraft_without_permit` | filas de `fleet_status` | una flota vacía al corte es un dato («se miró y no hay ninguna»): valen 0, no Pendiente; sin permiso = `permit != "in_force"`; **LV-468**: `aircraft_not_operational` usa solo la lista blanca; `aircraft_without_permit` queda en el payload pero ni el semáforo ni el resumen lo usan (la fila «Drones operativos al corte» dice «N no operativos») |
| `kpis.incidents_with_damage` / `incidents_with_injuries` | filas de `incident_log` | `None` si algún incidente del período no lo declara (`null`); si no, cuenta los `true` |
| `cost_centres[].fleet_total` / `fleet_covered` / `fleet_covered_pending` / `fleet_uncovered[]` | `fleet_status` agrupado por `Aircraft.cost_center` (D3), sin consultas por faena | total de la faena; **cubiertos** = drones **operativos** (con la lista blanca de LV-468) **y** nombrados por un permiso vigente de su faena; **pendientes** = sin cobertura vigente pero nombrados por un permiso en trámite o aprobado por iniciar; **sin cobertura** = matrículas que ningún permiso vigente nombra (incluye a los pendientes; ya no es un motivo de `reasons`). Sólo si hay flota al corte; las aeronaves sin faena no están en ninguna fila |
| `incident_log.rows[]` | `compliance.NonConformity` (`source=incident`, activo, `detected_on` en el mes ≤ corte) | fecha del hecho, `occurred_time`, faena, lugar, `injuries` / `property_damage` (`true`/`false`/`null`), `aircraft` y `pilot` (`registered` / `not_named` / `not_registered` / `null`), `aircraft_registration`, `aircraft_external`, DGAC, estado, título, `deadlines`. **Sin nombres de personas** (D7): el piloto sólo lleva su estado |
| `incident_log.rows[].deadlines` | `detected_on`, `written_report_on` | `notice_1h` = `null` (la app no guarda la hora del aviso: Pendiente); `report_24h` = `{due, done_on, on_time}` con «24 h» en **días** (como REG-016: a más tardar el día siguiente al hecho), `on_time` `null` si no hay fecha del informe escrito; `analysis_5d.due` = fecha del hecho + 5 días |
| `incident_log.late[]` | `NonConformity` incident con `detected_on` < 1.º del mes y `created_at` en el mes, ya cerrado su propio mes | los «registrados tarde»; cada uno aparece una vez, en el informe del mes en que se cargó; **no cuentan** como incidentes del mes |

Estados de inscripción (se calculan al construir y se congelan; fecha = la del hecho). **Piloto**: `external_pilot` → `not_registered`; con `pilot`: `not_registered` si no estaba en `operational_roster(fecha)` con `created_at` ≤ fecha o su credencial no estaba vigente a la fecha (`credential_expiry` nulo o anterior); `registered` si además algún permiso aprobado de la faena del incidente, vigente a la fecha, lo nombra; si no, `not_named`. **Aeronave**: `external_aircraft` → `not_registered`; con `aircraft`: `not_registered` si no está en la flota al corte, se creó después de la fecha, el seguro no estaba vigente a la fecha (póliza al corte si existe, si no `insurance_expiry`) o falta el certificado de inscripción (sólo si el tipo existe **y** `ENFORCE_AIRCRAFT_REGISTRATION` está encendido, LV-468); `registered` si la nombra un permiso aprobado y vigente a la fecha de la faena; si no, `not_named`. Sin equipo ni piloto cargado: `null` (Pendiente).

### Lo que no se puede reconstruir: `as_of: "built_on"` (†)

Cada motivo trae `as_of`: `"cutoff"` si se midió con datos al corte, `"built_on"` si el dato **no guarda historial** y vale el de la fecha de emisión; la hoja los marca con «†» y la nota «Estado a la fecha de emisión: la aplicación no guarda historial de este dato». Son: el **estado de la aeronave** (activa / dañada / en mantención / baja: `airframe_*`), la **faena** de la aeronave (`no_site`), el **seguro JAC cuando no hay un documento de póliza con vencimiento creado hasta el corte** (sale de `Aircraft.insurance_expiry`, el de hoy: una renovación posterior tapa un vencimiento que existía al corte; con póliza al corte manda su fecha), y el **taller** sólo si quien llama no reconstruye `workshop_at` (el informe sí lo hace). Las **horas** de los niveles son las de la bitácora al construir (ya declarado en la sección 5). Un incidente cargado después de congelar una revisión no mueve esa revisión: `checks.incident_warnings` avisa «registrado después de congelar la revisión N» y la salida es una revisión nueva (`--force`, decide la persona).

Invariantes **I11** (filas de `fleet_status` = `aircraft_total`; suma de `fleet_total` por faena ≤ eso; cubiertos y pendientes ≤ total; `aircraft_not_operational` = filas con motivos) e **I12** (filas de `incident_log` = `kpis.incidents`; con daño y con lesiones = filas marcadas ≤ eso) en `invariants.py`. Costo: +3 consultas fijas en `build()` (flota, incidentes, tardíos) y, con aeronaves, un lote fijo más 3 consultas por aeronave (`level_statuses`, el mismo costo por aeronave de la sección 5); +1 en la pantalla de un informe congelado (el aviso de carga tardía).

### Cómo se dibuja (LV-464)

Todo se dibuja **sólo si su llave existe** (`"aircraft_not_operational" in kpis`, `"fleet_total" in row`, `fleet_status`, `meta.built_on`); un payload anterior se dibuja como se emitió. La traducción payload → hoja está en `fleet_sheet.py` (sin consultas) y el reparto en `pagination.fleet_sheets` (alturas `V2_FLEET_*`, `V2_GROUNDED_*`, `V2_INCIDENT_*`, medidas en el navegador).

| Dónde | Llaves que lee | Regla de dibujo |
|---|---|---|
| Sección 3 (cobertura), columna «Pueden operar» (LV-470: drones operativos **y** nombrados en un permiso vigente de su faena; un dron con el seguro vencido no cuenta aunque el permiso lo nombre) | `cost_centres[].fleet_total`, `fleet_covered` | «k de n drones» (n explícito; «1 de 1 dron») con ✕ si k < n; sin drones, «Sin drones». Sólo si **todas** las filas traen `fleet_total` |
| Sección 6.1, una faena por bloque | `fleet_status.rows[]` agrupado por `cost_centre`; `incident_log.rows[].aircraft_external` | LV-470, **una sola definición**: *operativo* = seguro JAC al día, fuera de servicio técnico y sin daño (`REPORT_GROUNDING_CODES`); *puede operar* = operativo Y nombrado en un permiso vigente de su faena (`fleet_sheet.can_operate_row`; `fleet_status.rows[].permit == "in_force"`). Cabecera «M drones · K pueden operar» (● si K = M, ✕ si K < M; «1 dron · 1 puede operar»); una pastilla por dron con su estado FINAL: ● puede operar, ▲ operativo, sin permiso vigente que lo nombre (ámbar; «(en trámite)» si `permit == "pending"`), ✕ no operativo: seguro vencido / en servicio técnico / dañado (primer motivo, +N, † si no hay historial), ○ prestado · no inscrito (equipo externo de un incidente, borde punteado). Bajo el título, la definición fija «Un dron puede operar si está operativo (seguro vigente, fuera de servicio técnico y sin daño) y está nombrado en un permiso vigente de su Centro de Costo.» y la leyenda «● puede operar · ▲ operativo, sin permiso vigente que lo nombre · ✕ no operativo (seguro vencido, en servicio técnico o dañado) · ○ equipo externo prestado, no inscrito». Faenas con algún dron que NO puede operar primero; dentro de la faena, no operativos, luego operativos sin permiso, luego los que pueden |
| Hoja 2, «Dotación al corte», fila «Drones que pueden operar» (LV-470) | `fleet_status.rows[]`, `kpis.aircraft_total`, `kpis.aircraft_not_operational` | «K de N» con subtexto «L no operativos · P operativos sin permiso vigente» (N = K + P + L); K = filas que pueden operar. Invariante **I13**: Σ `fleet_covered` por faena = K (si alguna faena con drones no está en la tabla, solo puede ser menor) y K ≤ operativos ≤ N; sin `permit` en las filas no se evalúa |
| 6.2 equipos no operativos | `fleet_status.rows[].reasons[]` | Matrícula · CC · Motivo · Desde; `since` nulo = «Pendiente»; «†» por cada motivo con `as_of == "built_on"` y la nota con `meta.built_on` |
| 6.3 tarjeta de incidente | `incident_log.rows[]` | sin nombres; Tipo = lo que declara de lesiones y daños (no la clasificación del Anexo H); rótulos «Aviso inmediato» (sin registro en la aplicación), «Informe escrito (plazo interno 24 h)» y «Análisis (plazo interno 5 días)»: ✓ en plazo / ✕ fuera del plazo interno / Pendiente; «Descripción» = título (LV-471) |
| 6.4 registrados tarde | `incident_log.late[]` | una línea por incidente con fecha del hecho y de carga |
| Hoja 2, resumen | `kpis.aircraft_*`, `incidents_with_*`, `fleet_status`, `incident_log` | línea de drones (hasta 2 y «y N más»), línea del incidente, dos filas de «Dotación al corte»; semáforo ✕ lesiones / equipo o piloto no inscritos / dron que no puede operar, ▲ incidentes sin eso, ● ninguno |
| Pie | `meta.built_on` | «Corte dd-mm-aaaa · emitido dd-mm-aaaa · Revisión N · Página…» |

Sin equipos no operativos ni incidentes (ni registrados tarde) **no hay hoja 6**; con alguno, 6.2 y 6.3 se dibujan siempre («todos operativos», «sin incidentes») para que la numeración no tenga huecos. La hoja va después del Manual y antes del anexo.

## Diseño 3: «Habilitación por Centro de Costo» (`meta.layout = 3`, LV-472)

Llaves **nuevas**, sólo en los payloads armados desde LV-472 (`builder.LAYOUT = 3`). Los congelados (`payload_2026_08`, `_10_v2`, `_11_manual`, `_11_fleet`) no las traen y las invariantes **I14** e **I15**, `habilitation_rows` y `action_rows` los ignoran. Lo recolectado no cuesta consultas: sale de las filas de permisos ya calculadas.

| Ruta | Fuente | Regla |
|---|---|---|
| `fleet_status.rows[].named_in` | `permits[]` con `in_force`, `aircraft` | folios (ordenados) de los permisos **vigentes de SU faena** que nombran al dron; vacío = ningún permiso lo nombra (≡ `permit != "in_force"`) |
| `fleet_status.rows[].named_until` | idem | `valid_until` más tardío entre `named_in`; `null` si ninguno; nunca anterior al corte |
| `fleet_status.rows[].named_elsewhere` | idem | folios de permisos vigentes de **otra** faena que lo nombran (no lo dejan operar acá; la hoja lo dice: «nombrado en el permiso de CC-X») |
| `cost_centres[].enabled_until` | `permits[]` con `in_force` | **máximo** de `valid_until` de sus permisos vigentes («habilitada hasta»; todo permiso vigente contiene el día del corte, así que la unión es un tramo continuo); `null` si no tiene. `next_expiry` sigue siendo el **mínimo** (urgencia de renovar): son dos preguntas distintas |
| `cost_centres[].permit_matrix[]` | idem | sólo si la faena tiene ≥ 2 permisos vigentes (si no, `[]`): `{folio, valid_until, aircraft (ordenadas), operators_count}`; **sin nombres de personas** |

Definiciones (se imprimen una vez): *operativo* = sin motivos de `REPORT_GROUNDING_CODES`; *puede operar* = operativo y `named_in` no vacío; *faena habilitada* = ≥ 1 permiso vigente; *faena puede volar hoy* = habilitada y ≥ 1 dron que puede operar.

**Lógica pura** (`fleet_sheet.py`, sin consultas; `[]` si el payload no es de diseño 3):

- `habilitation_rows(payload)`: una fila por faena de `cost_centres` (las sin operación no entran). Veredicto `operates` ● / `partial` ▲ («k de n drones») / `blocked` ✕ (0 de n) / `no_drones` ✕ / `no_permit` ✕ (○ con solicitud en trámite). Orden: las que no pueden volar, luego por `enabled_until` (sin fecha al final) y código. `urgency` (de `enabled_until`) y `first_urgency` (del 1.º vence): `renew_now` ≤ 30 d, `soon` ≤ 60 d, `ok`. Cada dron: `state` ∈ `can_operate` / `no_permit` / `grounded` / `external`.
- `action_rows(payload)`: «Qué hay que resolver · responsable», por ROL (Administrador de contrato, Mantenimiento RPA), nunca por nombre. Cuatro tipos: `site_no_permit` y `site_no_drones` (LV-477: faena con permiso vigente y sin drones; «Asignar un equipo a la faena»; van en el orden de las faenas), `grounded` (una sola fila por dron aunque tenga varios motivos), `drone_no_permit` (la causa dice «nombrado en el permiso de CC-X» si lo hay). No hay filas de renovación de permiso: esa urgencia vive en `habilitation_rows`.

**I14**: Σ «pueden operar» por faena = K de la flota (si todas las faenas con drones están en la hoja); «puede operar» ⇔ `named_in` no vacío; `named_until` y `enabled_until` son el máximo de sus permisos en `permits[]` y ≥ corte. **I15**: cada dron con motivo o sin permiso vigente que lo nombre, y cada faena con operación sin permiso vigente o sin drones, aparece **exactamente una vez** en `action_rows`, y nada más.

## Diseño 3: el documento (`meta.layout >= 3`, LV-473)

Lo que el informe nuevo **dibuja** con las llaves de arriba. Se elige por `meta.layout`: `>= 3` → `templates/reporting/v3/`, `== 2` → `v2/` sin cambios, `< 2` → v1; `report-a4-v3.css` (prefijo `rpt3-`, sólo los tokens `--rpt2-*`, ningún color propio) se suma a `report-a4.css` y `report-a4-v2.css` y **no** toca ninguno. Los informes congelados (`payload_2026_08`, `_10_v2`, `_11_manual`, `_11_fleet` y sus HTML, las plantillas v2 y el CSS v2) no cambian ni un byte: `test_lv473_layout3_views.py` vigila su huella.

| Hoja | Plantilla | Qué trae |
|---|---|---|
| 1 | `_page1_cover.html` (la de siempre) | portada |
| 2 | `v3/_page2_summary.html` | **tarjeta «Faenas que pueden volar hoy k de n»** (con «Habilitadas h de n (permiso vigente)» en el subtexto) y una frase por faena que no vuela (faena + causa, máx. 3 y «Y N faenas más… en la sección 2»; `fleet_sheet.flight_summary`); las 4 tarjetas de indicadores sin cambios; **salen** «Lo próximo que vence», la línea de drones no operativos y la fila «Drones que pueden operar» de Dotación |
| 3… | `v3/_page3_habilitation.html` | **Sección 2 «Habilitación por Centro de Costo»** (reemplaza permisos por faena, cobertura, 5.1 y 5.2 del diseño 2): definiciones impresas una vez, tabla «Hoy \| Permiso de vuelo DGAC \| Equipos de la faena», «Qué hay que resolver · responsable» y «Faenas con más de un permiso» (matriz dron × folio) |
| … | `v3/_page4_permits.html` | **Sección 3 «Vencimientos y trámites de permisos»**: tira de vencimientos, bloques sin operación / en trámite / SIGO / por iniciar / vencidos sin cerrar, concentración por operador y observación del período |
| … | `v3/_page5_manual.html` | sección 4 (Manual), sólo con `payload.manual` (copia de `v2/_page7_manual.html` con el número calculado; LV-478) |
| … | `v3/_page8_incidents.html` | sección «Incidentes» (5 con Manual, 4 sin él): tarjetas y registrados tarde, **sin la flota**; sin incidentes no hay hoja |
| A | `v3/_page_roster.html` | «Anexo A · Registro permiso a permiso» |
| B | `v3/_page_plan_annex.html` | «Anexo B · Plan de normalización de operaciones aéreas» (LV-478), **la última hoja**, sólo hasta `settings.REPORT_PLAN_ANNEX_UNTIL` |

Numeración sin huecos: 1, 2, 3, (4), incidentes; los anexos A y B no cuentan como secciones.

**El plan, Anexo B y su retiro (LV-478, decisión del usuario 2026-12-04).** Antes era la sección 4, siempre en hoja propia a mitad del informe; en enero de 2027 habría salido una hoja entera de «plan concluido». `views._tail_v2` (diseño 3) numera la hoja del plan **después** del Anexo A (`plan_page` = `total_pages`) si `fleet_sheet.plan_annex_printed(payload)`: estructura nueva (`annex_structure`: `meta.layout >= 3` y `meta.period >= settings.REPORT_PLAN_ANNEX_FROM`, `"2026-12"`) y `meta.period <= settings.REPORT_PLAN_ANNEX_UNTIL` (`"2026-12"`; AAAA-MM). **Tres modos por período**: antes de `FROM` (el informe de noviembre, ya emitido) se dibuja como siempre —plan como sección 4 en su hoja, Manual 5, incidentes 6/5, «Anexo ·»— y su snapshot no cambia; 2026-12, estructura nueva con Anexo B; desde 2027-01, estructura nueva sin plan. Un payload de diseño 3 sin período queda con la estructura de siempre. Se decide por el **período del payload**, nunca por «hoy», así que reimprimir un mes pasado da el mismo papel. Fuera del corte no hay hoja: `plan_page` vale `None` y el «Página N de M» baja en uno. El plan es de alto fijo (no se pagina): ver las alturas en `MASTER_PLAN.md` (LV-478). Para **reponerlo** (un plan nuevo): subir `REPORT_PLAN_ANNEX_UNTIL` al último mes con plan y cargar las fases en «Textos del informe». El aviso previo a emitir (`checks.py`) nunca reclamó un plan ausente, y la comparación (`compare.py`) no compara el plan: sólo cambia el número de sección que cita para la nota del Manual. Los diseños 1 y 2 y el diseño 3 anterior a `FROM` siguen con el plan como sección 4 (`_page5_plan.html`, sin cambios). Cuenta de secciones: lo de «4 con la estructura nueva» de arriba (Manual 4, incidentes 5/4) vale sólo desde `FROM`. Las plantillas v3 son sólo dibujo: iteran `habilitation_blocks`, `matrix_blocks`, `incident_blocks` y `flight_summary` (puras, `fleet_sheet.py`), y `report_svg` pone `permit_bar` (mini barra de 0 a 90 días, 78 px, `aria-hidden`: la fecha, los días y «renovar ya» / «por vencer» / «vigente» van impresos), `hab_pill` (pastilla de dron con estado final) y los filtros `urgency_band`, `urgency_word`, `hab_tone`, `action_tone`, `dm`.

Reparto en hojas (`pagination.py`, constantes `V3_HAB_*`, **medidas en Edge sin cabeza**, no del prototipo): ninguna faena, acción ni matriz se parte entre hojas; un bloque que abre una hoja de continuación sin ser el primero de su tipo repite el encabezado de su tabla y lo paga (`repeat_head`, el mismo punto fijo de la sección de incidentes, ahora en `_sheets_with_runs`).

| Medida (px de una hoja de 1123) | medido | usado |
|---|---|---|
| Primera hoja: dónde empieza la tabla (cabecera, título, universo, recuadro de definiciones) | 323,2 | `V3_HAB_FIRST_TOP_PX` = 324 |
| Hoja de continuación: primer elemento | 137,1 | 138 |
| Grupo de columnas + rótulos de la tabla (+ 11 de separación) | 25,3 + 37,6 + 1 + 11 | 75 |
| Fila de faena (veredicto de dos renglones, una pastilla de un renglón) | 42,3 | 43 |
| …con «1.º vence» (tres renglones de fechas) | 55,3 | 56 |
| …con «permiso en trámite» (el detalle envuelve) | 55,8 | 57 |
| Renglón de pastillas de más (pastilla 19,7 + 3) / renglón de texto de más dentro de una pastilla | 21,6 / 14,5 | 22 / 15 |
| Fila de acción de un renglón / de dos («Administrador de contrato» envuelve en 118 px) | 25,3 / 38,9 | 26 / 40 (14 por renglón de más) |
| Acciones: título + rótulos (+ separación) | 24,2 + 27,3 + 11 | 36 + 28 |
| Matriz: cabecera + pie / por dron / título con nota | 80,3 / 26,5 / 62,5 | 84 / 27 / 35 + 28 |
| Sección 3: primer bloque (después de título, rótulo y leyenda) | 187,6 | 205 |

Caso real (12 faenas, 13 drones): tabla en la hoja 3 (último texto impreso a 958 px, el pie empieza en 1055,5) y acciones + matriz en la 4 (749 px). Caso pesado (20 faenas, 47 drones, mezcla de casos): 5 hojas de la sección (la última a 313 px). `test_lv473_layout3_pdf.py` imprime a PDF y exige que lo último de cada hoja quede sobre el pie; `test_lv473_layout3_views.py` vigila el reparto (ninguna unidad se parte ni se pierde, cada hoja cabe en su presupuesto) sobre los casos ficticios de `layout3_case.py`.

Snapshot nuevo: `snapshots/payload_2026_11_layout3.json` + `monthly_2026_11_layout3.html` (el caso del prototipo, ficticio: CC-T*, RPA-T*, JEJ-T-*), generados con `UPDATE_SNAPSHOTS=1` como los otros.


## Resumen ejecutivo del diseño 3 y nota de la faena (LV-474)

**Hoja 2** (`v3/_page2_summary.html`, todo de `summary.executive_summary_v3(payload, findings)`: función pura, `None` si no es diseño 3). Orden: encabezado «1 Resumen ejecutivo · Corte»; **veredicto** (`Operación parcial: k de n faenas pueden volar hoy` ▲ / `Sin operación…` ✕ / `Operación completa…` ● / sin faenas ○) y una línea de causa (`2 con permiso pero sin dron disponible · 2 esperan permiso · 2 sin permiso`); **4 cifras** (faenas que pueden volar k/n; drones que pueden operar K/N con «L no operativos · P operativos sin permiso que los nombre»; permisos que vencen en ≤ 30 días con «el primero: folio · CC · fecha»; incidentes con «con daño · con lesiones · abiertos»); **Qué hay que resolver** (5 primeras filas de `action_rows`; rol «Adm. de contrato» abreviado; acción «En curso: …» a 34 caracteres; «y N más en la sección 2»); **Qué cambió desde <mes>** (≤ 4 líneas de `payload.changes`; «No hay informe del mes anterior…» si es `None`) y **Hallazgos del período** en dos columnas; **Cómo leer este informe** (definiciones, leyenda ● ▲ ✕ ○ †, y «Lo que este informe no incluye» si `meta.manual_section_pending`). Ya no están: viñetas largas, la caja mezclada, la tarjeta «Habilitadas h de n», «Permisos vigentes» y «En trámite» como tarjetas, «Dotación al corte» (el seguro JAC y las credenciales ya no se imprimen en la hoja 2; siguen en los KPI del payload) ni la caja de definiciones de la sección 2 (queda la leyenda corta).

| Regla | Valor |
|---|---|
| Comparación con el mes anterior | `changes.previous_figures` (`{flying, sites, can_operate, drones, expiring_30, incidents}`), congelado al construir (`collect_changes` → `summary.summary_figures(before)`); `None` si el informe anterior no es del diseño 3 → la tarjeta no compara. Formato «oct. 7 · −1» / «igual» |
| Hallazgos en la hoja | título ≤ 80 y texto ≤ 180 con «…» sin cortar palabras (`fleet_sheet.clip_text`), máximo 5, críticos primero; «y N hallazgos más escritos, no mostrados aquí» si hay más. El texto completo queda en `ReportRun.findings` |
| Formulario de narrativa | `maxlength=180` + contador «N/180» (`finding-counter.js`); `MAX_FINDINGS = 5` validado sobre los **escritos** (`validate_max=False`); sin JS el servidor recorta a 180 y avisa (`truncated_count`) |
| Garantía de no desborde | `test_lv474_summary_v3.py` imprime con Edge el peor caso (heavy/proto, 5 hallazgos de 80 + 180, comparación, cambios llenos, nota en todas las faenas): lo último de la hoja 2 queda ≥ 20 px sobre el pie. Medido: 998 px (pesado) y 985 px (real) en el PDF; el caso previo medía 1246 px sobre ~1065 útiles |

**Nota de la faena** (`cost_centres[].note`, sólo diseño 3; la llave no existe sin nota ni en los congelados): `CostCenter.notes` a una línea, sin el prefijo «Registro del dd-mm-aaaa:» y recortada a 140 sin cortar palabras (`fleet_sheet.site_note`); sale del mismo objeto de `operating_centres()`, sin consultas nuevas. `habilitation_rows` expone `note` y `note_line` (≤ 110); la sección 2 la dibuja en cursiva, una línea bajo la fila (`V3_HAB_SITE_NOTE_PX` = 19). `action_rows`: para `site_no_permit` sin solicitud en trámite, «En curso: <nota ≤ 100>» reemplaza a «Tramitar permiso» (con solicitud SIGO o sin nota no cambia). ⚠️ **Privacidad**: el informe no imprime nombres de personas; `checks.pre_issue_warnings` avisa qué faenas imprimen nota y el formulario de Centro de Costo lo dice en el `help_text` del campo `notes`.

**Orden de las faenas (LV-474, aprobado):** ✕ → ○ → ▲ → ●, y dentro de cada grupo por código en orden natural (CC-T2 antes de CC-T10), en habilitation_rows y por lo tanto en la sección 2 y en «Qué hay que resolver». Antes se ordenaba por «habilitada hasta». La tarjeta de vencimientos de la hoja 2 lleva ✕ sólo con permisos que vencen en ≤ 30 días (si no, ●).

## Drones vinculados (`linked_drones`, LV-524)

| Campo | Fuente | Regla |
| --- | --- | --- |
| `linked_drones` | `registry.Aircraft` por `CostCenter` | `{código de faena: n}`: aeronaves activas, no dadas de baja, con `cost_center` en esa faena y de su empresa, registradas hasta el corte (`selectors.linked_drones_count`). Incluye faenas que no vuelan (a diferencia de `fleet_total`). Sólo lo usa la hoja del Dato Ejecutivo; un payload sin la llave se dibuja con la hoja anterior |

## Diseño 4 (`meta.layout == 4`, LV-525)

Mismas llaves y plantillas de sección que el 3. `flow.compose` reparte las secciones una a continuación de otra, y sólo pega una a la hoja anterior si así **ahorra una hoja**; portada, resumen, Manual y plan conservan hoja propia. `report_flow.flow_segment` toma cuerpo y nota de fuente de cada plantilla del 3. El resumen lista hasta 10 acciones (`summary_action_limit`). Los diseños 1 a 3 congelados se dibujan como se emitieron; las correcciones de R9 y R10 son sólo CSS del 3.

## Diseño 5 (`meta.layout >= 5`, LV-529)

Plantillas en `templates/reporting/v5/`, CSS `static/css/report-a4-v5.css` (se carga además de v1 a v4), reparto en `v5.compose`, dibujos en `templatetags/report_v5.py` (SVG de servidor, con la cifra escrita). Los diseños 1 a 4 no cambian (huellas en `test_lv529_layout5.py`). Las llaves nuevas se escriben al construir y quedan congeladas.

| Campo | Fuente | Regla |
| --- | --- | --- |
| `recommendations` | El propio payload y el del informe anterior (`recommendations.py`) | Reglas fijas R1 a R8 (texto en `recommendations.RULES`, impreso en el Anexo C). R1: `permits` vigentes a ≤ 30 días sin permiso `requested` ni por iniciar con `renews` hacia él (una solicitud SIGO de la faena no declara qué renueva y no cuenta). R2: CC sin permiso, trámite ni permiso por iniciar en este informe y en el anterior. R3: `concentration.cost_centres_on_one_person_operating`. R4: dron operativo sin permiso ni trámite que lo nombre. R5: razones `insurance_expired`/`insurance_missing`. R6: `incident_log`. R7: cantidad de `missing_fields`. R8: `linked_drones` de CC sin operación |
| `site_drones` | `Aircraft` vinculados al corte (`brief.collect_linked_registrations`, la definición de `linked_drones`, la misma consulta) y las matrículas de `permits`, `upcoming_permits` y `filed_requests` | `{CC: {drones, permits: [{folio, state, until, aircraft}]}}` (`named_drones.py`). Las matrículas salen de `FlightPermission.aircraft_fleet`, nunca se infieren; una solicitud SIGO sin permiso no registra matrículas. Sección 2: «Drones vinculados: N», una línea por permiso o solicitud, «Sin permiso solicitado» y «En otro CC». Invariantes I18 (suman los vinculados) e I19 (son las del permiso) |
| `commitments` | `fleet_sheet.action_rows` de ambos informes | «persiste» si la misma acción (tipo y matrícula o CC) sigue; «ya no figura» si no. `None` sin informe anterior del diseño 3 o posterior |
| `year_close` (sólo diciembre de 2026) | `year_close.collect_year` | `months`: cifras `kpis` de la revisión **aprobada** de agosto a noviembre (`source: missing` si no hay) y de este informe en diciembre. `permit_days`: unión de las vigencias de permisos aprobados, completados o vencidos desde el 01-08, por CC con operación. `permits_started`, `renewals_started` (con `renews`), `incidents` (`NonConformity` de origen incidente). Agrega 3 consultas a `build()` |

No calculable con los registros: vuelos y horas, sección del Manual, enero a julio y costos (la sección lo dice). Invariantes: I16 (en cada CC con operación, vinculados = flota) e I17 (la columna de diciembre repite las cifras del payload). La hoja 2 muestra los hallazgos que caben (`v5.FINDINGS_BUDGET_PX`); el resto se imprime en el Anexo C.
