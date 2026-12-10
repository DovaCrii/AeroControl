---
name: cerrar-tarea
description: Cierra una fila del plan de AeroControl (LV-N, T1.3, UX-nn) - comprueba el criterio, marca la fila, escribe CHANGELOG y HANDOFF y deja el commit listo. Una fila cerrada y su commit van juntos.
disable-model-invocation: true
argument-hint: "<código de fila, p. ej. LV-270 o T1.3>"
---

# Cerrar la fila `$ARGUMENTS`

La fila y su commit van **juntos**: una fila que falta es trabajo que el próximo en llegar puede
rehacer (`LV-186`), y una marcada sin cumplirse es el tablero mintiendo.

1. **Leer la fila sin abrir el plan entero:**
   `python .claude/skills/aerocontrol/scripts/plan_query.py --id $ARGUMENTS`. Si la fila no existe,
   se crea: `LV-N` siguiente al último que aparezca en `git log --oneline -300 | Select-String -AllMatches 'LV-\d+'`
   (y `plan_query.py --ghosts` para ver los LV que están en el historial y no en el plan).
2. **Antes de dar la premisa por buena, `grep` del código que la fila describe.** El tablero miente en
   las dos direcciones (un `⬜` ya hecho, un `✅` con premisa vencida).
3. **El criterio de la fila, comprobado:**
   - Un bug: una prueba que **falla sin el arreglo** — rompe el arreglo una vez, corre, restaura.
   - Una pantalla: se **mira** en el demo (`scripts/run-demo.ps1`), no sólo se mide.
   - Una cifra o un color: se **calcula**, no se lee del navegador.
   - Lo que no se pudo comprobar **no se marca ✅**: va 🔶 con qué falta y quién lo cierra.
4. Gate: en local, las pruebas del área tocada + `ruff check` + `ruff format --check` (+ `pwsh scripts/verify.ps1` completo cuando el
   cambio toca migraciones, código compartido o `ci.yml`); el gate completo lo corre el CI y no se fusiona con el CI en rojo; el CI tarda
   ~15-20 min. «En verde» sólo si se vio la salida en esta sesión (`/verificar`).
5. **`MASTER_PLAN.md`:** la fila en el bloque que corresponde (las `LV` nuevas, arriba, de la más nueva
   a la más antigua), con cifras medidas **y fecha**, lo que **no** se cambió a propósito, y el **paso
   de despliegue**. Un retiro «de pantalla y no de base» lleva escrita su condición de cierre.
6. **`CHANGELOG.md`:** una entrada en `[Unreleased]`, en lenguaje de quien usa la aplicación.
7. **`HANDOFF.md`:** siempre la línea del Seguimiento (fusionado sin desplegar, con migración/estáticos); lo operativo, además (qué decide el usuario).
   Debe seguir siendo corto: lo viejo va a `docs/dev/handoff-archive.md`.
8. Un commit por intención, mensaje en español, imperativo y con ámbito (`fix(ui): …`), por archivo
   con `git commit -F`. La entrega la hace `/abrir-pr`.
9. Terminar diciendo: qué se cerró, con qué medida y qué queda abierto.
