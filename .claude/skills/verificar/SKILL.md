---
name: verificar
description: Corre el gate de AeroControl (scripts/verify.ps1) y devuelve un resumen corto. Úsala antes de dar algo por terminado, de cerrar una fila o de abrir un PR; nunca se dice «en verde» sin haber visto su salida en esta sesión.
---

# Verificar

**Regla (decisión del usuario, 2026-12-10):** en local, las pruebas del área tocada + `ruff check` +
`ruff format --check` (+ `pwsh scripts/verify.ps1` completo cuando el cambio toca migraciones, código
compartido o `ci.yml`); el gate completo lo corre el CI y no se fusiona con el CI en rojo; el CI tarda
~15-20 min. Esta skill corre el gate completo cuando esa regla lo pide.

El gate completo tarda **3-7 minutos** en un equipo libre (más si hay otros procesos; dos gates a la vez
han tumbado el equipo) y vuelca miles de líneas (cobertura por archivo): no se corre a pelo ni se pega
entero al contexto.

1. `pwsh scripts/verify.ps1 2>&1 | Select-Object -Last 14` con `timeout` de 600 000 ms.
2. **En verde** cuando el final dice `verify.ps1: all checks passed`. Informar en una línea: cuántas
   pruebas pasaron y que `ruff`, `bandit`, `pip-audit` y el *staging preflight* pasaron.
3. **Si falla**, la última línea nombra el paso (`step failed (<nombre>)`). Lo que importa de pytest:
   `... | Select-String "FAILED|passed|failed"`. Abrir sólo el archivo de la prueba que falla.
   Arreglar la causa, no el síntoma, y volver a correr el gate **entero** (el paso siguiente puede
   depender del arreglado).
4. Para iterar sin el gate: `uv run pytest apps/<app>/<archivo>.py -q -p no:cacheprovider` y
   `uv run ruff check .` + `uv run ruff format --check .` (el CI corre **los dos** de ruff).

## Lo que el gate cubre y lo que no

- Cubre: `compile translations`, `check` y `check --deploy`, migraciones al día, `pytest -n auto --cov` (umbral en
  `pyproject.toml`), `ruff`, `bandit`, `pip-audit`, `privacy scan` y el **mismo último paso que el CI**
  (`migrate` + `scale_readiness` + `backup` + `verify_backup`, sobre una base **temporal**).
  **Salvedad:** no es idéntico al CI: `shellcheck` se omite si no está instalado (aquí no lo está) y el CI hace
  `uv sync --locked` y el gate no.
- **No cubre** el navegador ni producción. Una pantalla se mira en el demo
  (`scripts/run-demo.ps1`); una función que notifica se comprueba en `p340` (`--dry-run`,
  `systemctl list-timers`). «Los tests pasan» no es «funciona».
- Los pasos de `verify.ps1` y de `.github/workflows/ci.yml` **deben coincidir**: el CI estuvo semanas en
  rojo (`LV-271`) porque el gate local no corría su último paso. Si se agrega un paso a uno, se agrega
  al otro.

## Trampas

- Fallos que sólo aparecen en paralelo o que dependen de la fecha: ver `AGENTS.md` § Calidad obligatoria y § Lecciones operativas.
- El filtro de comandos de la herramienta rechaza algunas expresiones regulares en línea: ponerlas en
  un script del *scratchpad*.
