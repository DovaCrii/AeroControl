---
name: aerocontrol
description: Guía operativa del repo AeroControl (Django, gestión de flota RPA/UAS, cumplimiento DGAC, J.E.J. Ingeniería). Úsala SIEMPRE que se trabaje en este repositorio -- retomar trabajo, elegir la siguiente tarea, implementar o corregir algo, revisar un PR, tocar traducciones/permisos/migraciones, o desplegar a la VM p340 -- aunque el pedido no mencione MASTER_PLAN, HANDOFF o AGENTS. Evita leer MASTER_PLAN.md y HANDOFF.md enteros.
---

# AeroControl

Django 6.1 modular (Python 3.12, uv, SQLite, Bootstrap 5 + HTMX), desplegado en intranet (VM `p340`) con datos reales. Proyecto en **pausa de estabilización**: no se agrega funcionalidad fuera del plan sin pedido explícito del usuario.

## 1. Al empezar (en este orden, ~2 minutos)

1. `git branch --show-current`, `git status --short --branch` y `git log --oneline -5`. **La rama no se supone**: el 2026-10-05 diez commits cayeron en una rama que nadie miró y ninguno llegó a `main`.
2. Leer **solo la primera entrada** de `HANDOFF.md` (hasta el primer `---`/`##` siguiente). Describe qué corre en producción y qué falta. No leer el resto.
3. Estado del plan sin abrir `MASTER_PLAN.md`:
   ```
   python .claude/skills/aerocontrol/scripts/plan_query.py --summary
   python .claude/skills/aerocontrol/scripts/plan_query.py --pending
   python .claude/skills/aerocontrol/scripts/plan_query.py --id LV-267     # una fila concreta
   ```
4. Si hay que entender un área, listar los títulos con `grep -nE '^#{2,3} ' MASTER_PLAN.md` y abrir **solo** esa sección (`sed -n 'A,Bp'`).

## 2. Antes de implementar una fila pendiente

- Las cuatro reglas de proceso que más se olvidan: un `⬜` puede estar hecho y un `✅` puede tener la premisa vencida (`grep` del código antes de escribir); un `⬜` bloqueado por decisión de negocio no se programa; un pendiente anotado en un test es una hipótesis; antes de agregar un método a una clase larga, listar los que ya tiene (`grep -n "^    def "`). Historia y las demás: `.claude/skills/aerocontrol/lecciones.md` § Proceso y `.claude/rules/`.

## 3. Reglas y Definition of Done

Las reglas de dominio, permisos, i18n y la tabla de Definition of Done viven en `AGENTS.md` (§ Convenciones de dominio, § Contrato de permisos, § Definition of Done): no se repiten acá.

Gate antes de entregar, según `AGENTS.md` § Calidad y gate: en local las pruebas del área, `ruff check` **y** `ruff format --check`; `pwsh scripts/verify.ps1` completo solo si toca migraciones, código compartido o `ci.yml`. El gate completo lo corre el CI. Verificar en navegador antes de marcar `✅`.

## 4. Al cerrar una fila

El commit y su fila van **juntos**: marcar `⬜→✅` en `MASTER_PLAN.md`, entrada en `CHANGELOG.md` `[Unreleased]`, y si cambió algo operativo, `HANDOFF.md`. Comprobar con `plan_query.py --ghosts` (no debe haber IDs `LV-N` del log sin fila).

## 5. Entregar y desplegar

**El agente crea, verifica y fusiona sus PR con el CI verde; el usuario solo despliega** (decisión del 2026-10-05). Tres skills de flujo, en este orden:

1. `/cerrar-tarea <fila>` — la fila, el `CHANGELOG` y el `HANDOFF` con el commit.
2. `/verificar` — el gate (`pwsh scripts/verify.ps1`, que corre lo mismo que el CI).
3. `/abrir-pr` — rama `codex/…`, PR, espera del CI y fusión; termina comprobando que el hash llegó a `origin/main`.

`cerrar-tarea`, `abrir-pr` y `desplegar-p340` tienen `disable-model-invocation`: el agente no las invoca con la herramienta Skill, las lee por ruta (`Read .claude/skills/<nombre>/SKILL.md`) y sigue sus pasos.

Después, `/desplegar-p340` dicta los pasos **uno por bloque** y lee la terminal del usuario. Reglas en **`/desplegar-p340`** (camino principal `scripts/deploy.sh`): el primer comando es `git status --short --branch`, `git pull` no se omite, y la prueba de que llegó es el hash de `git log --oneline -1` en la VM. El agente no tiene SSH.

## Dónde mirar según la tarea

| Necesito… | Leer |
|---|---|
| Trampas ya vividas por área (tests, i18n, modelos, vistas, frontend) | `.claude/rules/` (cargan solas al tocar archivos de esa área; índice en `AGENTS.md` § Lecciones operativas) |
| Lecciones de despliegue y de proceso (historia completa) | `.claude/skills/aerocontrol/lecciones.md` |
| Desplegar, diagnosticar un 500 post-despliegue | `/desplegar-p340` |
| Entregar un bloque (rama, PR, CI, fusión) | `/abrir-pr` |
| Cerrar una fila del plan | `/cerrar-tarea` |
| Correr el gate sin inundar el contexto | `/verificar` |
| Terminar todos los bloques pendientes y dejar listo lo que se sube | `/terminar-bloques` |
| Cerrar PR, ramas y worktrees sobrantes en GitHub | `/pendientes-github` |
| Qué falta para 1.0 y qué decide el usuario | primera entrada de `HANDOFF.md` y `MASTER_PLAN.md` § Rumbo a 1.0 |
| Dónde está cada bloque del plan | `grep -nE '^#{2,3} ' MASTER_PLAN.md` |

