# CLAUDE.md · AeroControl

@AGENTS.md

`AGENTS.md` manda (ramas, quién fusiona, gate, privacidad, lecciones). Estándar de trabajo de referencia: repo hermano AeroAcademy, `D:\I+D\AeroAcademy\aeroacademy\docs\ESTANDAR_TRABAJO.md`. Leer archivos con Read: las reglas por ruta de `.claude/rules/` cargan al leer/editar un archivo que coincide, no con `Get-Content`.

- **Plan primero.** Antes de un cambio no trivial: plan corto (qué, en qué archivos, cómo se prueba) y visto bueno. **Excepción:** con `terminar-bloques` o «avanzar con lo ya decidido» se trabaja bloque a bloque sin esperar aprobación; se pregunta solo ante una decisión de negocio o algo irreversible.
- **Alcance.** Solo lo pedido; lo ambiguo queda como pregunta abierta. **No tocar** despliegue ni producción (`render.yaml`, `build.sh`, `docs/dev/ubuntu-vm-deploy.md`, `.claude/skills/desplegar-p340/`, `.claude/skills/terminar-bloques/scripts/deploy_plan.ps1`, `.env*`) sin pedido explícito.
- **Idioma.** Interfaz y documentación en español; código, nombres y URLs en inglés.
- **Modelos.** Opus 5.6 solo planifica (effort medium, solo lectura, vía `opusplan` o el agente `architect`). Sonnet 5.6 implementa, depura, prueba y revisa (`implementer`, `reviewer`) y la sesión principal publica y fusiona. Sin escalado automático a Opus: ante un bloqueo de arquitectura se vuelve a `architect`. Haiku solo como `explorer` (lectura, contexto, consulta factual; global): nunca implementa, revisa ni decide. La configuración usa los alias `opus`/`sonnet`/`opusplan`, que resuelven a la versión vigente del entorno: al cambiar de versión solo se actualiza este texto.
- **Comandos:** `uv sync --all-groups` · `pwsh scripts/run.ps1` · `uv run pytest apps/<app>/tests.py` · `uv run ruff check .` · `uv run ruff format --check .` · `pwsh scripts/verify.ps1` (si toca migraciones, código compartido o `ci.yml`) · `python tools/kit/privacy_scan.py`.
- **Arquitectura clave:** Django 6.1 con fat models (reglas en `clean()`/constraints, no en vistas ni templates); `BaseModel` con UUID y archivado lógico; permisos `view_*`/`add_*`/`change_*`/`delete_*` explícitos con prueba de 403; i18n con fuente en inglés; auditoría en `AuditEvent`; SQLite hoy, PostgreSQL con concurrencia real; intranet, no escritorio (detalle en `AGENTS.md`, `ARCHITECTURE.md`).
- **Referencias:** `MASTER_PLAN.md` (qué sigue), `HANDOFF.md` (si existe, primero), `AUDIT_CLAUDE.md`, `CHANGELOG.md`.

| Skill (`.claude/skills/`) | Para qué |
|---|---|
| `aerocontrol` | Contexto del proyecto, plan y lecciones |
| `abrir-pr`, `cerrar-tarea`, `verificar`, `terminar-bloques` | Flujo de PR, gate y cierre de bloques |
| `desplegar-p340` | Despliegue en la VM; solo cuando la persona lo decide |
| `orquestar`, `pendientes-github` | Repartir una ronda entre subagentes; cerrar PR, ramas y worktrees sobrantes |
| `revision-privacidad`, `diseno-ui` | Revisar el diff antes de un PR público; diseño visual y UX (`.claude/skills/VENDOR.md`) |

Agentes (`.claude/agents/`): `architect` (Opus, solo lectura), `implementer` y `reviewer` (Sonnet), `explorer` (Haiku, solo lectura; global), `auditor-remediacion` (Opus, solo lectura: verifica hallazgos y arma el plan de PR).
