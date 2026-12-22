# Seguimiento único del rediseño

`seguimiento.csv` es la **fuente de verdad** del estado de cada acción `AC-NN`. Las copias fuera
del repo quedan como historia. `MASTER_PLAN.md` sigue mandando en los bloques `LV-N`; la columna
`lv` los enlaza. Formato: UTF-8, separador `;`, todo entre comillas, CRLF.

**El repositorio es público:** la evidencia son nombres de pruebas, rutas del repo o `LV-N`. Sin
datos de producción, nombres de personas, rutas locales ni detalle operativo. `responsable` y
`verificador` son roles.

## Estados y lo que exige cada uno

| Estado | Exige |
|---|---|
| Pendiente | Nada. |
| En análisis | `responsable` y `revisado` (AAAA-MM-DD). El `lv` puede estar aún en una rama. |
| En curso | Todos los `lv` citados existen en `MASTER_PLAN.md` (se exige también en los estados siguientes). |
| Listo para verificar | `pr` y `evidencia`. |
| Verificado | Todos los `lv` en ✅, `commit` ya presente en `origin/main` y `verificador` distinto de `responsable`. |
| Bloqueado | `decision`: qué falta decidir. |
| Reabierto | `evidencia` de por qué se reabre. |
| Fuera del repo | Nada: la entrega no vive en este repositorio. |

## Cadencia

- **Al cerrar cada PR:** CSV, `MASTER_PLAN.md` y `CHANGELOG.md` juntos, y correr el control.
- **Cada semana:** correr el control y revisar las filas P1 y las Bloqueadas.

```
git fetch
uv run python tools/kit/tracking_check.py
```

Los errores salen con código 1; los avisos (fila Pendiente con su `LV` ya cerrado, o más de 7
días sin revisar en análisis o en curso) no. El control no usa red ni `gh`: compara con el
`origin/main` local, por eso el `git fetch` previo. No forma parte del gate ni del CI; el CI sólo
corre sus pruebas, que incluyen que el CSV real no tenga errores (sin consultar git).
