# Skills externas fijadas

Copias revisadas y fijadas a un commit. No se actualizan solas: para subir de versión se repite la revisión
(leer `SKILL.md`, scripts y referencias; buscar red, escritura de archivos e instrucciones ocultas) en un PR propio.
Origen de la selección: artículo de Snyk «Las 8 mejores Claude Skills para ingenieros de UI/UX», revisado el 2026-10-19.

| Skill | Origen | Commit | Licencia | Cambios locales |
|---|---|---|---|---|
| `ui-ux-pro-max` | nextlevelbuilder/ui-ux-pro-max-skill | `56ea9cf` (2026-10-15) | MIT | Rutas de `search.py` relativas a la raíz del repo; sin `scripts/tests/`; frontmatter acotado + `disable-model-invocation: true` y nota «Adaptación local» (LV-487); sin el paso 2b de `--persist` y `MASTER.md`, que este repo prohíbe (al re-vendorizar, volver a quitarlo) |
| `web-design-guidelines` | vercel-labs/agent-skills + vercel-labs/web-interface-guidelines | `063bee9` / `434b7f9` | MIT | Reglas locales en `rules/command.md`; nota de equivalencias HTML; `argument-hint` subido al primer nivel del frontmatter (LV-487) |
| `bencium-controlled-ux-designer` | bencium/bencium-claude-code-design-skill | `5de46a3` (2026-10-04) | MIT | Frontmatter acotado + `disable-model-invocation: true` y nota «Adaptación local» (LV-487) |
| `diseno-ui` | propia | — | la del repo | Método del repo y `scripts/contrast.py` (biblioteca estándar) |

## Revisión de seguridad (2026-10-19)

- `ui-ux-pro-max/scripts/*.py`: solo biblioteca estándar; sin red, sin `subprocess`; lee CSV locales. Escribe archivos
  únicamente con `--persist`, que `diseno-ui` prohíbe en este repo. Se quitó `scripts/tests/`.
- `web-design-guidelines`: el original descargaba sus reglas desde la rama `main` en cada uso (instrucciones remotas
  sin revisar); aquí se leen de `rules/command.md`, copia fijada de `vercel-labs/web-interface-guidelines@434b7f9`.
- `bencium-controlled-ux-designer`: solo Markdown; sin scripts ni `allowed-tools`. (`frontend-design` no está
  vendorizada: es un plugin, fuera de esta carpeta.)
- Sin caracteres ocultos ni instrucciones de exfiltración en ningún `.md`.

## Adaptación local de invocación (LV-487, 2026-12-10)

- **Qué cambió** en `bencium-controlled-ux-designer` y `ui-ux-pro-max`: solo el frontmatter y una nota «Adaptación
  local» justo después. `description` acotada a «cuando se pide explícitamente diseño visual/UX de una pantalla,
  vía `diseno-ui`» y `disable-model-invocation: true`. El resto del contenido es el vendorizado, sin tocar.
- **Por qué**: sus descripciones originales casaban con casi cualquier cambio de plantilla y se activaban solas;
  la de `bencium` además manda «preguntar antes de decidir», lo que choca con `/terminar-bloques` (trabajo sin
  esperar aprobación por bloque).
- **Efecto** (docs de Claude Code, «Control who invokes a skill»): Claude no la invoca por su cuenta; la persona sí,
  con `/ui-ux-pro-max` o `/bencium-controlled-ux-designer`; tampoco se precarga en subagentes. `diseno-ui` sigue
  siendo la puerta de entrada y usa sus archivos **por ruta** (`search.py`, referencias), que no depende de la
  invocación del modelo.
- **Cómo re-vendorizar sin perderla**: tras copiar la versión nueva, volver a poner en cada `SKILL.md` las líneas
  `description:` (texto acotado) y `disable-model-invocation: true` en el frontmatter y la nota «Adaptación local»
  tras él; verificar con `git diff` que el único cambio contra el vendorizado sea esa cabecera. Para revertir:
  restaurar el `description` original y quitar la línea y la nota.

## Descartadas del artículo

- Vercel React Best Practices, Composition Patterns, React Native: el repo no usa React.
- AccessLint: hoy son cinco skills (`accessibility-scan`, `-fix`, `-audit`, `-inspect`, `-diff`) que dependen de su
  servidor MCP (`npx @accesslint/mcp@latest`, sin versión fija) y de Chrome DevTools. Se reemplaza por
  `diseno-ui/scripts/contrast.py` para el contraste. Si se adopta más adelante, fijar la versión del MCP (0.11.1 al 2026-10-19).
