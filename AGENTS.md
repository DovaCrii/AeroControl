# AeroControl — guía para agentes (Codex / Claude Code)

## Objetivo

Aplicación Django local-first para coordinar operaciones de aviación (flota RPA/UAS, operadores, cumplimiento DGAC, mantenimiento, permisos de vuelo, Kanban). La seguridad, trazabilidad y consistencia de datos prevalecen sobre cambios cosméticos. El proyecto está en **pausa de estabilización**: no se agrega funcionalidad nueva fuera de lo definido en `MASTER_PLAN.md` sin que el usuario lo pida explícitamente.

**Decisión de despliegue ya tomada (no reabrir sin que el usuario lo pida):** la aplicación se mantiene como web en servidor interno (intranet), no como app de escritorio. PostgreSQL se adopta cuando haya usuarios concurrentes reales (ver `docs/postgresql-readiness.md`); no migrar antes.

> **Si existe `HANDOFF.md` en la raíz, léelo antes que nada.** Describe una
> situación puntual sin resolver (por ejemplo un merge pendiente) que condiciona
> lo que se puede hacer. Se borra cuando queda resuelta; su ausencia significa
> que no hay nada excepcional y se puede ir directo a `MASTER_PLAN.md`.

## Trabajo en paralelo

Puede haber **otra sesión de agente empujando a la misma rama**. Ocurrió el
2026-07-24: dos líneas arreglaron el mismo P0 por separado. Por eso:

- `git fetch` **antes** de cualquier push, y revisar `git log HEAD..origin/<rama>`.
- Si la rama divergió, **nunca** `push --force`: empuja a una rama nueva o
  fusiona deliberadamente. Sobrescribir el trabajo de otro no es reversible.
- Al fusionar, `locale/es/LC_MESSAGES/django.mo` es **binario**: no se resuelve a
  mano, se regenera con `scripts/compile_translations.py` desde el `.po` fusionado.

## Precedencia documental

Cuando dos documentos parezcan contradecirse, este es el orden de autoridad:

`AGENTS.md` (este archivo) > `MASTER_PLAN.md` (qué hacer y en qué orden) > `openspec/changes/*` (spec del bloque en curso) > `AUDIT_CLAUDE.md` (evidencia técnica) > `BACKLOG.md` (registro histórico) > `README.md` / `ARCHITECTURE.md` > `docs/*.md` > `docs/dev/*.md` (notas internas, no autoritativas — pueden estar desactualizadas).

Si un plan externo (por ejemplo un archivo que el usuario suba fuera del repo) propone una convención que choca con lo ya establecido aquí — nombres de rama, umbrales, estructura de carpetas — se reconcilia a favor de lo ya vigente en el repo, y se deja constancia del ajuste en el PR o en `MASTER_PLAN.md`, no se cambia esta guía en silencio.

`.claude/rules/*.md` y `.claude/skills/aerocontrol/lecciones.md` son extensión de este archivo, con su misma autoridad.

## Flujo de trabajo Git

- `main` siempre desplegable. Nunca se modifica directamente.
- Una rama por bloque de trabajo: `codex/<area-o-bloque>` (p. ej. `codex/repo-hygiene`, `codex/alertas-kanban`). No usar `feat/...` ni otros prefijos — esta es la convención real del repo.
- Un PR por bloque, con CI verde. No mezclar bloques ni intenciones distintas en el mismo PR/commit (ver deuda histórica del commit `980b763` en `AUDIT_CLAUDE.md`, que mezcló tooling vendorizado con correcciones de traducción — no repetir ese patrón).
- **Quién fusiona (decisión del usuario, 2026-10-05):** el agente crea, verifica y **fusiona** sus PR con el CI verde y sin conflictos, y el usuario **sólo despliega** en `p340`. El flujo está en las skills `/abrir-pr`, `/cerrar-tarea`, `/verificar` y `/desplegar-p340` (`.claude/skills/`), y **`/terminar-bloques` las encadena**: hace todos los bloques hasta GitHub y al final lista lo que falta subir y da los comandos justos. Fusionar con el CI verde presupone que el CI **puede** estar verde: por eso `scripts/verify.ps1` y `.github/workflows/ci.yml` deben correr los mismos pasos.
- **Despliegue por tandas (decisión del usuario, 2026-10-07):** el agente trabaja y fusiona **bloque tras bloque** —cada uno con su PR, su gate y su CI— **sin pedir desplegar entre bloques**, y lleva el **seguimiento** de lo fusionado sin desplegar y de lo pendiente en la primera entrada de `HANDOFF.md` (viaja en el siguiente PR; no se abre uno sólo para eso). Sólo cuando se acabaron los bloques que se pueden hacer sin una decisión del usuario —o él lo pide, o producción está rota— se dicta **un** despliegue que une todo lo que hay en medio, con `/desplegar-p340` en cuatro bloques cortos (estado, entorno+respaldo, `pull`+`migrate`, estáticos+reinicio). El agente **lee la salida** —del panel de Terminal o pegada— y no da nada por desplegado sin ver el hash final. El costo de juntar es que lo fusionado queda días sin probarse en producción, así que el seguimiento **tiene que decir qué lleva migración y qué lleva estáticos**, y nunca se despliega un `main` cuya migración ya esté en la VM sin aplicar: se aplica en el mismo recorrido.
- Usa `uv sync --all-groups` al empezar. Antes de entregar, `scripts/verify.ps1` debe pasar completo (ver sección de calidad).
- Define `DB_PATH`, `DOCUMENTS_DIR`, `LOGS_DIR` y `BACKUPS_DIR` fuera del repositorio. Nunca confirmes datos operativos, documentos, backups ni secretos reales.
- Para cambios de modelo, crea y revisa la migración generada (nombre descriptivo, no el autogenerado por Django si es ambiguo); incluye pruebas de regresión para la regla de negocio que motiva el cambio.
- Cada bloque cerrado actualiza `MASTER_PLAN.md` (marcar la tarea ✅), añade su entrada a `CHANGELOG.md` (`[Unreleased]`) y, si corresponde, `BACKLOG.md`.

## Convenciones de dominio (no negociables)

- `apps.core.BaseModel`: UUID como PK, `created_at`/`updated_at`, `is_active` para archivado lógico — **nunca borrar filas operativas**, archivar. `notes` para contexto opcional.
- ForeignKeys operativos usan `on_delete=PROTECT` salvo justificación explícita documentada en el PR (ver `AUDIT_CLAUDE.md` F-07 sobre los `CASCADE` que hay que corregir — no introducir más).
- Lógica de negocio en modelos ("fat models, thin views"). Nada de reglas de negocio en templates, forms-only (sin espejo en `clean()`/constraint) ni serializers — ver `ARCHITECTURE.md`.
- Interfaz bilingüe ES/EN: todo string visible al usuario usa `gettext`/`gettext_lazy`, nunca texto crudo ni `_(variable)` (no extraíble por `makemessages`). **Las cadenas fuente se escriben en inglés**; el español vive en el catálogo, nunca en el código.
- **El español del catálogo es neutral, sin voseo.** Nada de *"podés"*, *"escribí"*, *"emití"*, *"revisá"*, *"volvé"*: ese registro es rioplatense y la organización es chilena, así que suena prestado. Preferir el impersonal (*"ya se puede escribir"*, *"conviene revisar"*) y, cuando haya que dirigirse a la persona, el trato de usted (*"¿No puede entrar?"*, *"escriba a…"*, *"vuelva a probar"*). Se coló en ocho cadenas el 2026-09-02 y **lo detectó el usuario, no un test**: el guardián de traducciones comprueba que no falten, que no estén vacías ni *fuzzy* y que las fuente estén en inglés — el registro no lo mira nadie.
- **GNU gettext es obligatorio** (`scoop install gettext` en Windows, `apt install gettext` en Linux). Sin él `makemessages` no corre y el catálogo se desincroniza en silencio: así se acumularon 29 cadenas rotas y 26 msgid duplicados que impedían a `msgmerge` funcionar. El flujo es `makemessages -l es` → traducir → `compilemessages -l es`. `scripts/compile_translations.py` solo compila; **no valida ni extrae**, así que no sustituye a gettext.
- En producción los estáticos llevan hash de contenido (`STORAGES` en `prod.py`), así que `collectstatic` es **obligatorio** antes de servir: sin `staticfiles.json` toda etiqueta `{% static %}` falla. `build.sh` ya lo ejecuta. En desarrollo se usa el almacenamiento por defecto, para no tener que correr `collectstatic` antes de cada `runserver`.
- `apps/core/test_translations.py` vigila la deriva sin depender de gettext: falla si hay msgid duplicados, entradas vacías o *fuzzy* (Django ignora las fuzzy, así que salen en inglés), cadenas del código ausentes del catálogo, diferencias de solo mayúsculas, o cadenas fuente escritas en español.
- Auditoría: toda mutación autenticada relevante debe quedar en `AuditEvent` (append-only) vía `apps.core.audit.set_audit_context` en la vista.

## Contrato de permisos y lectura (obligatorio en toda vista nueva)

- Vistas mutantes (crear/editar/borrar/transición de estado) exigen el permiso `add_*`/`change_*`/`delete_*` correspondiente.
- **Toda vista de lectura (listado, detalle, exportación, API) exige `view_*` explícito** — no basta `LoginRequiredMixin` a secas. Este es el gap que produjo los hallazgos F-05/F-06 de `AUDIT_CLAUDE.md` (documentos y calendario legibles sin permiso de dominio); no repetirlo.
- Si el modelo tiene o debería tener aislamiento por `tenant`/`OperationalTenant`, la vista debe acotar el queryset por tenant del usuario, no solo por permiso de modelo (ver F-08 sobre el estado real, hoy incompleto, de esa garantía).
- **Toda vista nueva debe tener una prueba de 403** para un usuario sin el permiso correspondiente, y si aplica, una prueba de aislamiento cross-tenant.
- No uses `fields = "__all__"` en formularios de escritura.
- Valida relaciones de dominio en formularios **y** en modelos (`clean()` o `CheckConstraint`) — no solo en el formulario, que es evadible desde el admin, la API o un import.
- No interpoles JSON controlado por usuarios con `|safe`; usa `json_script`.
- Las exportaciones (CSV/XLSX/DOCX) deben neutralizar fórmulas y limitar campos a datos aprobados — reutiliza `CsvExportMixin`, no reimplementes la neutralización.

## Definition of Done por tipo de cambio

| Tipo de cambio | Mínimo exigido |
|---|---|
| Modelo nuevo/campo nuevo | Migración con nombre descriptivo + `CheckConstraint`/`UniqueConstraint` si aplica + prueba de la constraint |
| Vista nueva | Prueba de 403 sin permiso + prueba de scope de tenant si el modelo lo requiere + strings traducidos |
| Comando de management | Prueba de camino feliz + prueba de camino de error (no solo `CommandError` trivial) |
| Formulario | Prueba por cada regla de `clean()`/`add_error` |
| Corrección de bug | Prueba que falla sin el fix y pasa con él (ver commits `7dc4151`/`86c57ce` como ejemplo) |
| Cambio de plantilla | Confirmar que `apps/core/test_templates.py` sigue verde (compila) |

## Calidad obligatoria antes de cada commit/PR

Gate canónico (debe pasar completo, y ahora sí falla si algo se rompe — ver `scripts/verify.ps1`):

```powershell
pwsh scripts/verify.ps1
```

Para iterar rápido dentro de una app, sin esperar el gate completo:

```powershell
uv run pytest apps/<app>/tests.py
uv run ruff check .
```

El gate completo corre: `manage.py check` (+ `--deploy`), `makemigrations --check --dry-run`, `pytest -n auto --cov=apps` (falla bajo el umbral de `pyproject.toml`, hoy 83%), `ruff check`, `ruff format --check`, `bandit`, `pip-audit`.

**La suite corre en paralelo** (`-n auto`, un proceso por núcleo, desde `LV-256`). Cada worker tiene su propia base, así que las filas no se cruzan; lo que sí se cruzaría es **disco fuera de `tmp_path`** y **estado de proceso** (cachés de módulo, variables globales). Un test nuevo que escriba archivos usa `tmp_path` y apunta `settings.DOCUMENTS_ROOT` ahí, como `test_lv200_step2_the_file_is_reused`; y un techo de consultas calienta la caché de `ContentType` antes de medir, como `test_lv237_panel_query_budget`. Para depurar un fallo que sólo aparece en paralelo, correr ese archivo solo y sin `-n`: si ahí pasa, la causa es compartida.

## Lecciones operativas (índice)

Cada una costó tiempo real al menos una vez (consolidadas 2026-08-11). El texto completo se movió **sin cambios** a `.claude/rules/*.md` (se cargan al tocar archivos de esa área) y a `.claude/skills/aerocontrol/lecciones.md`; tienen la misma autoridad que este archivo. Los comentarios del código que citan «AGENTS.md § Lecciones» se resuelven con este índice.

**Traducciones** — [`.claude/rules/i18n.md`](.claude/rules/i18n.md):

- **`makemessages` fuzzy-matchea mal y no avisa.**
- **Los strings fuente van en inglés.**
- **`compilemessages` va con `--ignore .claude --locale es`, o no compila el del proyecto.**
- **Traducción nueva: escribirla a mano en el `.po`, no con `makemessages`.**
- **`{% translate %}` NO traduce un literal que contiene `%(algo)s`.**

**Pruebas** — [`.claude/rules/tests.md`](.claude/rules/tests.md):

- **Un test nuevo que sale verde de primera sobre un defecto que acabas de arreglar merece que rompas el arreglo una vez.**
- **Un test cuyo verde depende del día en que se corre falla disfrazado de regresión.**
- **Un test que localiza por clase de presentación puede quedarse verde midiendo otra cosa, y el cambio que lo rompe no es el que lo hace fallar.**
- **Un test puede compartir el punto ciego del código que prueba, y entonces el verde no dice nada.**

**Modelos y migraciones** — [`.claude/rules/modelos-migraciones.md`](.claude/rules/modelos-migraciones.md):

- **Señales: `post_save`, no `pre_save`, cuando el handler vuelve a guardar algo.**
- **Chequeos previos a una migración: `values_list`, nunca `.all()`.**
- **Los sembrados son idempotentes *por nombre*, así que renombrar una regla sembrada crea otra y deja la vieja viva.**
- **Todo retiro "de pantalla y no de base" lleva su condición de cierre, escrita el mismo día.**
- **Las migraciones NO se squashean por el tiempo del gate: se midió y no pesan.**

**Vistas y formularios** — [`.claude/rules/vistas-formularios.md`](.claude/rules/vistas-formularios.md):

- **Antes de agregar un método a una clase larga, listar los que ya tiene.**
- **Agregar un campo al `Meta.fields` de un formulario obliga a agregarlo a la plantilla.**
- **`render(request, ...)` corre los context processors, así que una página de error no es autónoma por no extender `base.html`.**

**Frontend** — [`.claude/rules/frontend.md`](.claude/rules/frontend.md):

- **Un ratio de contraste se calcula, no se lee de un navegador.**
- **Un número correcto puede describir sólo la mitad de un defecto visual: medir y además mirar.**
- **Una custom property se resuelve en el elemento donde se usa, así que escribirla inline puede anular una regla de estado.**
- **`localStorage` lanza —no devuelve `null`— en una ventana privada o con el almacenamiento de sitio bloqueado.**
- **Al verificar CSS o JS en el navegador integrado, forzar la revalidación antes de creerle a la medición.**
- **Un service worker es el único código de este repo que sobrevive a un `git revert`, y por eso no se despliega encendido.**
- **Un `colspan` mayor que las columnas reales rompe el ancho de una tabla de ancho fijo.**

**Despliegue** — [`.claude/skills/aerocontrol/lecciones.md`](.claude/skills/aerocontrol/lecciones.md) § Despliegue (resumen operativo: `/desplegar-p340`):

- **Producción: dónde corre cada comando.**
- **Un rollback deja la VM en HEAD desprendido, y ahí `git pull` no despliega nada.**
- **Versionar un archivo que ya existe *sin versionar* en la VM bloquea el `git pull`.**
- **El bloque de despliegue va con `&&`, y `set -a; source ...; set +a` lo rompe.**
- **El paso de despliegue es el de TODO lo que falta en la VM, no el del último commit.**
- **Y `showmigrations` es el diagnóstico de treinta segundos**

**Proceso** — regla corta aquí; historia en [`.claude/skills/aerocontrol/lecciones.md`](.claude/skills/aerocontrol/lecciones.md) § Proceso:

- **El tablero miente en las dos direcciones.** Antes de implementar una fila `⬜`, `grep` del código que describe; una `✅` puede tener la premisa vencida.
- **Correr `ruff check` *y* `ruff format --check`.** Correr `ruff check` **y** `ruff format --check`: el CI corre ambos.
- **Verificar en el navegador antes de marcar ✅.** Verificar en el navegador antes de marcar `✅`: los tests pasan y la pantalla igual puede estar mal.
- **Un `⬜` bloqueado por una decisión de negocio no se desbloquea programando.** Un `⬜` bloqueado por decisión de negocio no se desbloquea programando: umbrales y metas los define el usuario.
- **Una fila fantasma es el espejo de un despliegue fantasma: el trabajo hecho y el registro sin hacer.** Al cerrar una fila, el commit y su fila (`MASTER_PLAN.md` + `CHANGELOG.md`) van juntos.
- **Un pendiente anotado en un test es una hipótesis, no un diagnóstico.** Un pendiente anotado en un test es una hipótesis: escribir qué se observó y qué no se comprobó todavía.
- **Un commit en una rama que nadie miró no llega a `main`, y `push -q` lo esconde.** Antes de commitear, `git branch --show-current`; empujar sin `-q`; la prueba de que llegó es `git ls-remote origin refs/heads/main`.
- **El CI en rojo semanas no lo vio nadie porque el gate local estaba en verde.** Un paso agregado al CI se agrega a `scripts/verify.ps1` el mismo día, y al revés.
- **El gate verifica código, nadie verifica el cableado de producción.** Al terminar una función que notifica, comprobar el camino completo en producción (`--dry-run`, `list-timers`), no sólo el test.

## Referencias

- Plan de trabajo y seguimiento por bloques: `MASTER_PLAN.md` (fuente de verdad de qué sigue).
- Auditoría técnica con evidencia: `AUDIT_CLAUDE.md`.
- Arquitectura: `ARCHITECTURE.md`.
- Registro histórico de lo entregado: `BACKLOG.md` y `CHANGELOG.md`.
- Specs de cambios en curso: `openspec/changes/`.
- Puesta en marcha: `README.md` y `scripts/setup.ps1`.
- Documentación de producto: `docs/` (raíz). Notas internas/históricas: `docs/dev/` (no autoritativas).

## Stack

_Sección agregada al adoptar el estándar de trabajo (`docs/ESTANDAR_TRABAJO.md` de AeroAcademy); resume lo ya descrito arriba._

- Python 3.12 con `uv` (dependencias bloqueadas en `uv.lock`).
- Django 6.1 + Django REST framework, `django-axes`, `gunicorn`; plantillas Django y estáticos con `whitenoise`.
- Base de datos: SQLite local-first; PostgreSQL cuando haya concurrencia real (`docs/postgresql-readiness.md`).
- Pruebas y calidad: `pytest` (+ `pytest-django`, `pytest-xdist`, cobertura), `ruff` (lint y formato), `bandit`, `pip-audit`.
- Despliegue: servidor interno en la VM `p340` (detalle en `.claude/skills/desplegar-p340/SKILL.md` y `docs/dev/ubuntu-vm-deploy.md`); `render.yaml`/`build.sh` para Render.

## Comandos

```powershell
uv sync --all-groups          # instalar
pwsh scripts/run.ps1          # ejecutar en desarrollo
uv run pytest                 # pruebas (en paralelo: -n auto)
uv run ruff check .           # lint
uv run ruff format --check .  # formato
pwsh scripts/verify.ps1       # gate completo antes de entregar
python tools/kit/privacy_scan.py   # revisión de privacidad
```

## Privacidad

El repositorio es **público**. Sin secretos, datos de clientes, datos personales ni datos operativos reales (RUT, correos y teléfonos reales,
documentos, respaldos, bases `.sqlite3`). Secretos solo por variables de entorno; `DB_PATH`, `DOCUMENTS_DIR`, `LOGS_DIR` y `BACKUPS_DIR`
fuera del repo. Lo privado va en `private/` (ignorado por git). `python tools/kit/privacy_scan.py` corre local y en el CI; los falsos
positivos se declaran en `.privacy-scan.json`, las reglas no se debilitan. Si algo sensible llegó a un commit: avisar, rotar la clave y
decidir con la persona cómo limpiar el historial. Claude Code no lee `.env`, claves ni `private/` (`deny` en `.claude/settings.json`).

## Skills y subagentes

| Skill (`.claude/skills/`) | Para qué |
|---|---|
| `aerocontrol` | Contexto del proyecto, plan y lecciones |
| `abrir-pr`, `cerrar-tarea`, `verificar`, `terminar-bloques` | Flujo de PR y cierre de bloques (ver «Flujo de trabajo Git») |
| `desplegar-p340` | Despliegue en la VM; solo cuando la persona lo decide |
| `orquestar` | Repartir una ronda entre subagentes |
| `pendientes-github` | Cerrar PR abiertos, ramas fusionadas y worktrees sobrantes |
| `revision-privacidad` | Revisar el diff antes de un PR en repo público |
| `diseno-ui` | Diseño visual y UX: qué skill externa usar (`ui-ux-pro-max`, `bencium-controlled-ux-designer`, `web-design-guidelines`) y qué se verifica; ver `.claude/skills/VENDOR.md` |

Política de modelos: Opus (esfuerzo medio) solo planifica, en solo lectura; Sonnet (medio) implementa, depura, prueba, revisa, publica y fusiona; ante un bloqueo de arquitectura se vuelve a planificar con el agente `planner`. Al lanzar un subagente se pasa `model` explícito (`"opus"` solo con `planner`/`auditor-remediacion`), con dueños de archivos sin cruce, sin `push` ni PR; el cierre de PR, ramas y worktrees sigue `pendientes-github`.