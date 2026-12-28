---
name: diseno-ui
description: Método de diseño visual y UX de AeroControl con las skills externas fijadas (ui-ux-pro-max, bencium-controlled-ux-designer, web-design-guidelines) y el verificador de contraste - qué skill usar en cada fase, qué fuentes de verdad mandan y qué se comprueba antes del PR. Usar al mejorar el aspecto de una pantalla, avanzar una fase de docs/ux-ui-plan.md, revisar UX/UI de una plantilla, o auditar accesibilidad y contraste.
---

# Diseño UI y UX

Política de modelos (`orquestar`): Opus planifica, Sonnet implementa y corre auditoría y contraste.

## Fuentes de verdad (mandan sobre cualquier skill externa)

- `docs/ux-ui-plan.md`: veredicto, recorrido por pantalla, sistema de diseño objetivo (tokens en tres capas) y fases A–E.
- `static/css/app.css`: tokens `--ac-*` y `--sev-*`, tema único claro; `static/css/shell.css` los redefine dentro del menú (`docs/rediseno/DESIGN.md`). `static/css/identity.css` **solo suma**: no redefine
  tokens ni colores de estado, y toda animación vive dentro de `prefers-reduced-motion: no-preference`.
- `docs/frontend-boundary.md`: Django + HTMX + Bootstrap 5; no se abre un segundo frontend.
- **No se crea** `design-system/MASTER.md` ni otro archivo de tokens: `ui-ux-pro-max` nunca se corre con `--persist`.
- Si una skill externa contradice el plan UX o los tokens medidos, no se aplica: se anota como pregunta abierta.

## Qué skill para qué

| Fase | Skill | Uso en AeroControl |
|---|---|---|
| Entender / Diseñar | `ui-ux-pro-max` | Solo consulta: `python .claude/skills/ui-ux-pro-max/scripts/search.py "<consulta>" --domain ux` (también `charts`, `typography`, `color`). Útil para tablas de trabajo, bandejas, formularios y dashboards. No hay stack Bootstrap en su lista: `--stack html-tailwind` es solo referencia de patrones, traducidos a Bootstrap + `--ac-*`. |
| Diseñar | `bencium-controlled-ux-designer` | Criterio de UX para una herramienta operativa: coherencia antes que novedad, densidad, revelación progresiva, recuperación de errores. Sus referencias `ACCESSIBILITY.md` y `MOTION-SPEC.md` complementan la sección 4 del plan. Pregunta antes de decidir, como pide el repo. Leer `.claude/skills/bencium-controlled-ux-designer/SKILL.md` por ruta con Read (no se invoca con la herramienta Skill). |
| Verificar | `web-design-guidelines` | Sobre las plantillas tocadas: `/web-design-guidelines templates/<area>/*.html`. Las reglas de React se leen en su equivalente HTML/HTMX. |
| Verificar | `scripts/contrast.py` | Contraste WCAG de los tokens en claro y en el shell (ver abajo). |

## Contraste: pares base

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css \
  --pair ac-text:ac-surface --pair ac-text-secondary:ac-surface \
  --pair ac-text-muted:ac-bg --pair ac-text-muted:ac-surface \
  --pair sev-critical-text:sev-critical-bg --pair sev-warning-text:sev-warning-bg \
  --pair sev-caution-text:sev-caution-bg --pair sev-advisory-text:sev-advisory-bg \
  --pair sev-nominal-text:sev-nominal-bg
```

Pares de «Cumplimiento» (`LV-359`, tokens `--id-cx-*` de `compliance.css` desde LV-376; pasar los tres CSS):

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/compliance.css \
  --pair id-cx-ink:id-cx-heat-1 --pair id-cx-ink:id-cx-heat-2 \
  --pair id-cx-ink:id-cx-heat-3 --pair id-cx-ink:id-cx-heat-4 \
  --pair ac-text-muted:ac-surface
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/compliance.css --min 3 \
  --pair id-cx-edge:ac-surface --pair sev-critical-text:id-cx-track --pair sev-warning-text:id-cx-track \
  --pair sev-advisory-text:id-cx-track --pair sev-nominal-text:id-cx-track
```

Pares de la capa «técnica» (`LV-446`, tokens `--id-tk-*` de `tech.css`; pasar los tres CSS). Texto ≥ 4.5; formas con `--min 3`. Medidos: label/surface 7.98, empty/surface 5.38, code-ink/code-bg 12.93, empty/head-bg 5.38, line/plate 7.49, accent/plate 5.69, plate-edge/plate 3.92. La retícula `--id-tk-grid` es decorativa y queda a propósito bajo 3:1.

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/tech.css \
  --pair id-tk-label:ac-surface --pair id-tk-empty:ac-surface --pair id-tk-code-ink:id-tk-code-bg \
  --pair id-tk-label:id-tk-head-bg --pair id-tk-empty:id-tk-head-bg --pair ac-text-secondary:id-tk-plate
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/tech.css --min 3 \
  --pair id-tk-line:id-tk-plate --pair id-tk-accent:id-tk-plate --pair id-tk-plate-edge:ac-surface \
  --pair id-tk-plate-edge:id-tk-plate --pair id-edge:id-tk-head-bg --pair sev-critical-text:id-tk-plate
```
Pares de «Cumplimiento v4» (`LV-376`, chips sólidos: letra `--ac-surface` sobre el relleno; tokens de espera `--id-cx-wait-*` de `compliance.css`):

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/compliance.css \
  --pair ac-surface:sev-critical-text --pair ac-surface:sev-warning-text --pair ac-surface:sev-advisory-text \
  --pair ac-surface:id-cx-wait-fg --pair id-cx-wait-fg:id-cx-wait-bg
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/compliance.css --min 3 \
  --pair sev-critical-text:ac-surface --pair id-cx-wait-fg:ac-surface --pair sev-warning-text:id-cx-track \
  --pair sev-advisory-text:id-cx-track --pair id-edge:ac-surface
```

Pares del shell (`LV-594`; con `shell.css` en la lista el script mide además el tema «shell», lo que se ve dentro del menú):

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/shell.css \
  --pair ac-text:ac-surface --pair ac-text-secondary:ac-surface --pair ac-text:ac-bg --pair ac-primary:ac-surface
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/shell.css --min 3 \
  --pair ac-control-border:ac-surface --pair ac-shell-accent:ac-shell-bg --pair ac-focus-ring:ac-surface
```

Pares de «Visual v3» (`LV-367`, tokens `--id-edge` e `--id-tile`; el borde de una figura o tarjeta debe llegar a 3:1):

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css --min 3 \
  --pair id-edge:ac-bg --pair id-edge:ac-surface --pair id-edge:id-tile
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css \
  --pair ac-text:id-tile --pair ac-text-secondary:id-tile
```

Pares de la hora actual de la franja del Tiempo (`LV-373`; el contorno de la columna y el filo del cambio de día son formas, 3:1; el texto sobre el resalte lo mide `apps/weather/test_lv373_now_marks.py`, porque el resalte es una mezcla y no un token):

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css --min 3 \
  --pair ac-primary:ac-surface --pair ac-primary:id-tile --pair id-edge:ac-surface
```

Pares de identificadores (`LV-530`, tokens `--id-ref-*` de `tech.css`; texto de cada tipo ≥ 4.5; el borde de chips ≥ 3; el color del centro de costo sale de su paleta desde `LV-534` y lo miden sus pruebas):

```bash
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/tech.css \
  --pair id-ref-permit:ac-surface --pair id-ref-aircraft:ac-surface --pair id-ref-document:ac-surface \
  --pair ac-text-secondary:ac-surface --pair ac-text:ac-surface
python .claude/skills/diseno-ui/scripts/contrast.py static/css/app.css static/css/identity.css static/css/tech.css --min 3 \
  --pair ac-control-border:ac-surface --pair ac-control-border:ac-bg
```

Los rellenos de gráficos usan `--sev-*-text`, nunca `--sev-*-border`. El script ignora los bloques `@media print`: el
papel reasigna sus tokens en `html body` (`LV-523`).

Umbral 4.5:1; `--min 3` para iconos y bordes de controles. Al agregar un token de texto o de fondo, se suma su par en
el mismo PR. `--auto` explora; sus hallazgos se confirman con el uso real (p. ej. `--ac-text-muted` no se usa sobre los
fondos `--sev-*`, que llevan su propio `--sev-*-text`).

## Lecciones del repo que aplican a cambios visuales

- Los tests que verifican presentación comparan contra el objeto (`BUCKET_BADGE_CSS["overdue"]`), no contra un nombre de
  clase tecleado, y acotan la búsqueda a la región que afirman.
- Al retirar o renombrar una clase de presentación: `grep` de esa clase en `apps/*/test*.py` antes de darla por libre.

## Criterio de listo de un cambio visual

1. Ligado a una fase o ticket de `docs/ux-ui-plan.md` / `MASTER_PLAN.md`.
2. `contrast.py` con los pares base en verde y los nuevos agregados.
3. `web-design-guidelines` sin hallazgos nuevos en las plantillas tocadas.
4. Revisado a 375 px y con movimiento reducido.
5. Gate según `AGENTS.md` § Calidad y gate (`pwsh scripts/verify.ps1` completo solo si toca migraciones, código compartido o `ci.yml`).
