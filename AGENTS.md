# AeroControl — guía para agentes (Codex / Claude Code)

## Objetivo

Aplicación Django local-first para coordinar operaciones de aviación (flota RPA/UAS, operadores, cumplimiento DGAC, mantenimiento, permisos de vuelo, Kanban). Seguridad, trazabilidad y consistencia de datos mandan sobre lo cosmético. **Pausa de estabilización**: no se agrega funcionalidad fuera de `MASTER_PLAN.md` sin que el usuario lo pida.

**Decisión de despliegue ya tomada (no reabrir sin que el usuario lo pida):** web en servidor interno (intranet), no app de escritorio. PostgreSQL se adopta cuando haya usuarios concurrentes reales (ver `docs/postgresql-readiness.md`); no migrar antes.

> **Si existe `HANDOFF.md` en la raíz, léelo antes que nada:** describe una situación puntual sin resolver (p. ej. un merge pendiente); sin él, directo a `MASTER_PLAN.md`.

## Trabajo en paralelo

Puede haber **otra sesión empujando a la misma rama** (2026-07-24: dos líneas arreglaron el mismo P0). `git fetch` **antes** de cualquier push y revisar `git log HEAD..origin/<rama>`. Si divergió, **nunca** `push --force`: rama nueva o fusión. `locale/es/LC_MESSAGES/django.mo` es **binario**: no se resuelve a mano, se regenera con `scripts/compile_translations.py` desde el `.po` fusionado.

## Precedencia documental

Orden de autoridad cuando dos documentos se contradicen:

`AGENTS.md` (este archivo) > `MASTER_PLAN.md` (qué hacer y en qué orden) > `openspec/changes/*` (spec del bloque en curso) > `AUDIT_CLAUDE.md` (evidencia técnica) > `BACKLOG.md` (registro histórico) > `README.md` / `ARCHITECTURE.md` > `docs/*.md` > `docs/dev/*.md` (notas internas, no autoritativas — pueden estar desactualizadas).

Si un plan externo propone una convención que choca con lo vigente aquí (ramas, umbrales, carpetas), se reconcilia a favor del repo y se deja constancia en el PR o en `MASTER_PLAN.md`; esta guía no se cambia en silencio.

`.claude/rules/*.md` y `.claude/skills/aerocontrol/lecciones.md` son extensión de este archivo, con su misma autoridad.

## Flujo de trabajo Git

- `main` siempre desplegable, nunca se modifica directamente. Una rama por bloque: `codex/<area-o-bloque>` (no `feat/...` ni otros prefijos).
- Un PR por bloque, con CI verde. No mezclar bloques ni intenciones en un PR/commit (ver `980b763` en `AUDIT_CLAUDE.md`).
- **Quién fusiona (usuario, 2026-10-05):** el agente crea, verifica y **fusiona** sus PR con el CI verde y sin conflictos; el usuario **sólo despliega** en `p340`. Skills `/abrir-pr`, `/cerrar-tarea`, `/verificar`, `/desplegar-p340`; **`/terminar-bloques` las encadena** y al final lista lo que falta subir. `scripts/verify.ps1` y `ci.yml` deben correr los mismos pasos: fusionar con el CI verde presupone que puede estarlo.
- **Despliegue por tandas (usuario, 2026-10-07):** el agente trabaja y fusiona **bloque tras bloque** (cada uno con su PR, gate y CI) **sin pedir desplegar entre bloques**, y lleva el **seguimiento** de lo fusionado sin desplegar en la primera entrada de `HANDOFF.md` (viaja en el siguiente PR), diciendo **qué lleva migración y qué lleva estáticos**. Sólo al acabarse los bloques que no esperan decisión del usuario —o si él lo pide, o producción está rota— se dicta **un** despliegue que une todo lo de en medio, con `/desplegar-p340` en cuatro bloques cortos (estado, entorno+respaldo, `pull`+`migrate`, estáticos+reinicio). El agente **lee la salida** y no da nada por desplegado sin ver el hash final; nunca se despliega un `main` cuya migración ya esté en la VM sin aplicar: se aplica en el mismo recorrido.
- Cambios de modelo: migración con nombre descriptivo y prueba de regresión de la regla que la motiva. Cada bloque cerrado marca ✅ en `MASTER_PLAN.md`, añade su entrada en `CHANGELOG.md` (`[Unreleased]`) y, si corresponde, en `BACKLOG.md`.

## Convenciones de dominio (no negociables)

- `apps.core.BaseModel`: UUID como PK, `created_at`/`updated_at`, `is_active` (archivado lógico), `notes` — **nunca borrar filas operativas**, archivar.
- ForeignKeys operativos: `on_delete=PROTECT` salvo justificación documentada en el PR (F-07: no más `CASCADE`).
- Lógica de negocio en modelos ("fat models, thin views"). Sin reglas de negocio en templates, forms-only (sin espejo en `clean()`/constraint) ni serializers (`ARCHITECTURE.md`).
- Interfaz bilingüe ES/EN: todo string visible usa `gettext`/`gettext_lazy`, nunca texto crudo ni `_(variable)` (no extraíble por `makemessages`). **Las cadenas fuente se escriben en inglés**; el español vive en el catálogo.
- **El español del catálogo es neutral, sin voseo** (nada de *"podés"*, *"escribí"*, *"revisá"*: es rioplatense y la organización es chilena): impersonal o trato de usted (*"escriba a…"*). Se coló en ocho cadenas y **lo detectó el usuario, no un test**.
- **GNU gettext es obligatorio** (`scoop install gettext` / `apt install gettext`): sin él el catálogo se desincroniza en silencio. Flujo: escribir la entrada a mano en el `.po` → compilar (`scripts/compile_translations.py`); el detalle está en `.claude/rules/i18n.md`. `apps/core/test_translations.py` vigila la deriva (duplicados, vacías, *fuzzy*, ausentes, fuente en español).
- En producción los estáticos llevan hash (`STORAGES` en `prod.py`): `collectstatic` es **obligatorio** antes de servir (sin `staticfiles.json` falla todo `{% static %}`; `build.sh` ya lo corre).
- Auditoría: toda mutación autenticada relevante queda en `AuditEvent` (append-only) vía `apps.core.audit.set_audit_context` en la vista.

## Contrato de permisos y lectura (obligatorio en toda vista nueva)

- Vistas mutantes (crear/editar/borrar/transición) exigen `add_*`/`change_*`/`delete_*`.
- **Toda vista de lectura (listado, detalle, exportación, API) exige `view_*` explícito** — no basta `LoginRequiredMixin` a secas. Es el gap de F-05/F-06 (`AUDIT_CLAUDE.md`); no repetirlo.
- Con aislamiento por `tenant`/`OperationalTenant` (o que debería tenerlo), acotar el queryset por tenant del usuario, no solo por permiso (F-08: garantía hoy incompleta).
- **Toda vista nueva lleva prueba de 403** sin el permiso y, si aplica, de aislamiento cross-tenant.
- Sin `fields = "__all__"` en formularios de escritura.
- Relaciones de dominio se validan en formularios **y** en modelos (`clean()`/`CheckConstraint`): el formulario solo es evadible (admin, API, import).
- No interpoles JSON controlado por usuarios con `|safe`; usa `json_script`.
- Exportaciones (CSV/XLSX/DOCX): neutralizar fórmulas y limitar campos a datos aprobados con `CsvExportMixin`, sin reimplementarlo.

## Definition of Done por tipo de cambio

| Tipo de cambio | Mínimo exigido |
|---|---|
| Modelo nuevo/campo nuevo | Migración con nombre descriptivo + constraint si aplica + su prueba |
| Vista nueva | Prueba de 403 + scope de tenant si el modelo lo requiere + strings traducidos |
| Comando de management | Camino feliz + camino de error (no solo `CommandError` trivial) |
| Formulario | Prueba por cada regla de `clean()`/`add_error` |
| Corrección de bug | Prueba que falla sin el fix y pasa con él (ej.: `7dc4151`) |
| Cambio de plantilla | Confirmar que `apps/core/test_templates.py` sigue verde (compila) |

## Calidad y gate

- **En local** (decisión del usuario): las pruebas del área tocada (`uv run pytest apps/<app>`) + `ruff check .` + `ruff format --check .`, y `pwsh scripts/verify.ps1` completo **cuando el cambio toca migraciones, código compartido o `ci.yml`**. El gate completo lo corre el CI (~15-20 min) y **no se fusiona con el CI en rojo** (`gh run list` antes de confiar en una luz verde).
- **Gate completo** (`verify.ps1` = CI): compilar traducciones, `check` y `check --deploy`, `makemigrations --check --dry-run`, `pytest -n auto --cov=apps` (umbral 83 %), `ruff check` y `format --check`, `bandit`, `pip-audit`, privacy scan, `shellcheck scripts/*.sh` (local: se omite si falta) y *staging preflight* (`migrate`, `scale_readiness`, `backup`, `verify_backup` sobre base temporal).
- Suite en paralelo (`-n auto`): cada worker tiene su base, pero se cruzan el **disco fuera de `tmp_path`** y el **estado de proceso**. Un test que escribe archivos usa `tmp_path` y apunta `settings.DOCUMENTS_ROOT` ahí (`apps/geo/test_views.py`); un techo de consultas calienta la caché de `ContentType` antes de medir (`test_lv237_panel_query_budget`). Si un fallo sólo sale en paralelo, correr ese archivo sin `-n`.

## Lecciones operativas (índice)

Texto completo, **sin cambios**, en `.claude/rules/*.md` (cargan al tocar archivos del área) y `.claude/skills/aerocontrol/lecciones.md`; los comentarios del código que citan «AGENTS.md § Lecciones» apuntan aquí.

**Traducciones** — [`rules/i18n.md`](.claude/rules/i18n.md): **`makemessages` fuzzy-matchea mal y no avisa.** · **Los strings fuente van en inglés.** · **`compilemessages` va con `--ignore .claude --locale es`, o no compila el del proyecto.** · **Traducción nueva: escribirla a mano en el `.po`, no con `makemessages`.** · **`{% translate %}` NO traduce un literal que contiene `%(algo)s`.**

**Pruebas** — [`rules/tests.md`](.claude/rules/tests.md): **Un test nuevo que sale verde de primera sobre un defecto que acabas de arreglar merece que rompas el arreglo una vez.** · **Un test cuyo verde depende del día en que se corre falla disfrazado de regresión.** · **Un test que localiza por clase de presentación puede quedarse verde midiendo otra cosa, y el cambio que lo rompe no es el que lo hace fallar.** · **Un test puede compartir el punto ciego del código que prueba, y entonces el verde no dice nada.**

**Modelos y migraciones** — [`rules/modelos-migraciones.md`](.claude/rules/modelos-migraciones.md): **Señales: `post_save`, no `pre_save`, cuando el handler vuelve a guardar algo.** · **Chequeos previos a una migración: `values_list`, nunca `.all()`.** · **Los sembrados son idempotentes *por nombre*, así que renombrar una regla sembrada crea otra y deja la vieja viva.** · **Todo retiro "de pantalla y no de base" lleva su condición de cierre, escrita el mismo día.** · **Las migraciones NO se squashean por el tiempo del gate: se midió y no pesan.**

**Vistas y formularios** — [`rules/vistas-formularios.md`](.claude/rules/vistas-formularios.md): **Antes de agregar un método a una clase larga, listar los que ya tiene.** · **Agregar un campo al `Meta.fields` de un formulario obliga a agregarlo a la plantilla.** · **`render(request, ...)` corre los context processors, así que una página de error no es autónoma por no extender `base.html`.**

**Frontend** — [`rules/frontend.md`](.claude/rules/frontend.md): **Un ratio de contraste se calcula, no se lee de un navegador.** · **Un número correcto puede describir sólo la mitad de un defecto visual: medir y además mirar.** · **Una custom property se resuelve en el elemento donde se usa, así que escribirla inline puede anular una regla de estado.** · **`localStorage` lanza —no devuelve `null`— en una ventana privada o con el almacenamiento de sitio bloqueado.** · **Al verificar CSS o JS en el navegador integrado, forzar la revalidación antes de creerle a la medición.** · **Un service worker es el único código de este repo que sobrevive a un `git revert`, y por eso no se despliega encendido.** · **Un `colspan` mayor que las columnas reales rompe el ancho de una tabla de ancho fijo.**

**Despliegue** — [`lecciones.md`](.claude/skills/aerocontrol/lecciones.md) § Despliegue (resumen: `/desplegar-p340`): **Producción: dónde corre cada comando.** · **Un rollback deja la VM en HEAD desprendido, y ahí `git pull` no despliega nada.** · **Versionar un archivo que ya existe *sin versionar* en la VM bloquea el `git pull`.** · **El bloque de despliegue va con `&&`, y `set -a; source ...; set +a` lo rompe.** · **El paso de despliegue es el de TODO lo que falta en la VM, no el del último commit.** · **Y `showmigrations` es el diagnóstico de treinta segundos**

**Proceso** — [`lecciones.md`](.claude/skills/aerocontrol/lecciones.md) § Proceso (regla corta aquí):

- **El tablero miente en las dos direcciones.** Antes de implementar una fila `⬜`, `grep` del código que describe.
- **Correr `ruff check` *y* `ruff format --check`.**
- **Verificar en el navegador antes de marcar ✅.**
- **Un `⬜` bloqueado por una decisión de negocio no se desbloquea programando.**
- **Una fila fantasma es el espejo de un despliegue fantasma: el trabajo hecho y el registro sin hacer.** Commit y fila (`MASTER_PLAN.md` + `CHANGELOG.md`) van juntos.
- **Un pendiente anotado en un test es una hipótesis, no un diagnóstico.**
- **Un commit en una rama que nadie miró no llega a `main`, y `push -q` lo esconde.** Verificar con `git branch --show-current` y `git ls-remote origin refs/heads/main`; empujar sin `-q`.
- **El CI en rojo semanas no lo vio nadie porque el gate local estaba en verde.** Un paso de uno va al otro el mismo día.
- **El gate verifica código, nadie verifica el cableado de producción.** Si notifica, comprobar el camino en producción (`--dry-run`, `list-timers`).

## Stack, comandos y referencias

- Python 3.12 con `uv`; Django 6.1 + DRF, `django-axes`, `gunicorn`, `whitenoise`; SQLite local-first. Producción: VM `p340` (`/desplegar-p340`, `docs/dev/ubuntu-vm-deploy.md`).
- Comandos: `uv sync --all-groups` · `pwsh scripts/run.ps1` (`run-demo.ps1` = demo) · `uv run pytest` · `ruff` · `pwsh scripts/verify.ps1` · `python tools/kit/privacy_scan.py`. Puesta en marcha: `README.md`, `scripts/setup.ps1`.
- Referencias: `MASTER_PLAN.md` (qué sigue), `AUDIT_CLAUDE.md`, `ARCHITECTURE.md`, `BACKLOG.md`/`CHANGELOG.md`, `openspec/changes/`, `docs/`, `docs/dev/` (no autoritativas).
- **Privacidad (repo público):** sin secretos, datos de clientes, datos personales ni datos operativos reales (RUT, correos, teléfonos, documentos, respaldos, `.sqlite3`) en git, logs ni pruebas. Secretos por variables de entorno; `DB_PATH`, `DOCUMENTS_DIR`, `LOGS_DIR` y `BACKUPS_DIR` fuera del repo; lo privado en `private/` (ignorado). `privacy_scan.py` corre local y en el CI; falsos positivos en `.privacy-scan.json`, las reglas no se debilitan. Si algo sensible llegó a un commit: avisar, rotar la clave y decidir cómo limpiar el historial. El `deny` de `Read` en `.claude/settings.json` (`.env*`, `secrets/`, `private/`, claves) solo frena la herramienta Read: **no impide leer esos archivos desde la shell**.

## Skills y modelos

Skills (`.claude/skills/`) y agentes (`.claude/agents/`: `architect`, `implementer`, `reviewer`, `auditor-remediacion`; `explorer` es global): la tabla está en `CLAUDE.md`.

Política de modelos: Opus 5.6 (esfuerzo medio) solo planifica, en solo lectura (`opusplan` o agente `architect`); Sonnet 5.6 (medio) implementa, depura, prueba y revisa (`implementer`, `reviewer`) y la sesión principal publica y fusiona; sin escalado automático a Opus: ante un bloqueo de arquitectura se vuelve a `architect`. Haiku solo como `explorer` (lectura, contexto, consulta factual), nunca para implementar, revisar ni decidir. Al lanzar un subagente se pasa `model` explícito (`"opus"` solo con `architect`/`auditor-remediacion`, `"haiku"` solo con `explorer`), con dueños de archivos sin cruce, sin `push` ni PR; el cierre de PR, ramas y worktrees sigue `pendientes-github`. La configuración usa los alias `opus`/`sonnet`/`opusplan`, que resuelven a la versión vigente del entorno: al cambiar de versión solo se actualiza este texto.
