# Tema único «Pizarra & Niebla»

Aprobado por el propietario el 2026-12-28 (`LV-593`). Barra superior y menú lateral en azul pizarra, área de
trabajo clara gris fría y acciones en azul petróleo. El tema oscuro se retiró por bloques (`LV-598`, `LV-600`,
`LV-601`): es el único tema; el papel y los informes no cambian. Los cocientes son WCAG 2.1 calculados (texto ≥ 4,5:1; figuras y bordes de control ≥ 3:1).

## Decisiones

- Barra superior oscura, igual que el menú lateral.
- El color por sección va sólo como filo e icono en el shell; las cabeceras de sección del área de trabajo se conservan.
- El aviso informativo (`advisory`) pasa a `#245C94`, para separarlo de la acción.
- Superficie `#F7F9FA` y controles `#FFFFFF`.
- Nadie conserva el tema oscuro.

## Reglas

- **El acento `#FFB938` se usa sólo en el shell** (sobre la superficie clara da 1,62:1).
- **La acción `#00708A` nunca se usa en el shell** (sobre pizarra da 2,66:1).
- **Foco:** `#172737` en el área de trabajo y `#F0F5F8` en el shell.
- **Selección:** fondo `#DCEDEF` más barra de 3 px de acción (y casilla si la hay); el fondo solo no basta (1,14:1).
- **En el shell,** la fila actual lleva fondo `#1F5278`, marca lateral e icono de acento y negrita (el fondo solo da 1,42:1 sobre el bloque).
- **Un solo grupo con color de fondo a la vez.** El de la página actual lleva icono, filo y título con franja `color-mix(in srgb, color de sección 16%, #183A5A)`. Los demás llevan color sólo en el icono, sin filo; uno abierto a mano tiene una franja azul neutra (`#1F5278` al 60 % sobre el bloque). En modo icono no hay franjas. Las filas van sobre el bloque y sin relieve en el icono.
- **Letra del menú:** Plex 14/20; títulos de grupo y fila actual en 600, el resto en 400.
- **Los iconos de las demás filas van en gris claro** (`--ac-shell-muted`); el ámbar queda para la fila actual.
- **El estado siempre lleva texto o símbolo,** nunca sólo color.
- **Los colores de sección sobre el área de trabajo son figura, no texto** (3,62 a 4,38:1).
- **Superficie (`LV-671`, `surface.css`):** curvas de nivel en el área de trabajo, la barra superior y el menú, sólo en pantalla desde 769 px. La línea se aleja del color del texto (blanca sobre claro, `#061326` sobre pizarra). Sin degradado, sombra ni animación; se apaga con `forced-colors` y `prefers-contrast: more`. La cabecera de página sigue plana.

## Shell

| Token | Hex | Sobre `#0F2740` | Sobre bloque `#183A5A` | Sobre selección `#1F5278` |
|---|---|---|---|---|
| `--ac-shell-bg` | `#0F2740` | — | — | — |
| `--ac-shell-raised` (bloque de grupo) | `#183A5A` | 1,29 | — | — |
| `--ac-shell-selected` | `#1F5278` | 1,83 | 1,42 | — |
| `--ac-shell-text` | `#F0F5F8` | 13,81 | 10,67 | 7,54 |
| `--ac-shell-muted` | `#C3D3E2` | 9,92 | 7,67 | 5,42 |
| `--ac-shell-accent` | `#FFB938` | 8,85 | 6,84 | 4,83 |
| `--ac-shell-edge` (filo sin sección) | `#8FA9C2` | 6,23 | 4,81 | 3,40 |
| `--ac-shell-border` (decorativo) | `#2A4D6E` | 1,72 | 1,33 | — |
| `--ac-shell-focus` | `#F0F5F8` | 13,81 | 10,67 | 7,54 |
| Sección vuelo | `#4DB5FF` | 6,77 | 5,23 | 3,69 |
| Sección cumplimiento | `#A18BFF` | 5,53 | 4,27 | 3,02 |
| Sección flota | `#DB7DFF` | 6,06 | 4,68 | 3,31 |
| Sección centros de costo | `#FF6FB5` | 5,92 | 4,57 | 3,23 |
| Sección informes | `#3FD6B8` | 8,32 | 6,43 | 4,54 |

Franja del grupo de la página actual (16 % del color de sección sobre el bloque):

| Sección | Franja | Acento sobre su franja (mín. 3) | Texto `#F0F5F8` sobre la franja |
|---|---|---|---|
| vuelo | `#204E74` | 3,90 | 7,96 |
| cumplimiento | `#2E4774` | 3,37 | 8,42 |
| flota | `#374574` | 3,70 | 8,44 |
| centros de costo | `#3D4269` | 3,76 | 8,76 |
| informes | `#1E5369` | 4,62 | 7,66 |
| sin sección | `#2B4C6B` | 3,67 | 8,14 |

## Área de trabajo

| Token | Hex | Fondo `#E8EDF0` | Superficie `#F7F9FA` | Control `#FFFFFF` | Lámina `#EEF2F5` |
|---|---|---|---|---|---|
| `--ac-text` | `#172B3A` | 12,34 | 13,78 | 14,55 | 12,93 |
| `--ac-text-secondary` | `#3B505D` | 7,15 | 7,98 | 8,43 | 7,49 |
| `--ac-text-muted` | `#56697A` | 4,82 | 5,38 | 5,68 | 5,05 |
| `--ac-control-border` = `--id-edge` | `#6B7A88` | 3,74 | 4,17 | 4,41 | 3,92 |
| `--ac-primary` (acción) | `#00708A` | 4,83 | 5,40 | 5,70 | 5,06 |
| `--ac-focus-ring` | `#172737` | 12,88 | 14,39 | 15,20 | 13,50 |
| `--ac-border` (decorativo) | `#C1CCD3` | 1,39 | 1,55 | 1,63 | 1,45 |

- El secundario es `#3B505D` y no el `#465D6B` propuesto: aquel da 5,86:1 sobre el fondo y `LV-333` exige 7:1.
- Los tokens del shell y los ajustes de esta paleta viven en `static/css/shell.css`, que `base.html` carga sólo para pantalla, después de `identity.css`.
- Texto blanco sobre la acción: 5,70; sobre su paso oscuro `#005A70` (hover): 7,79.
- Selección `--ac-primary-soft` `#DCEDEF`: texto 12,06; acción sobre ella 4,72; atenuado 4,71.
- `--ac-danger` `#C53B4D` como texto da 4,34 sobre el fondo: el texto de error usa `--sev-critical-text`.

## Severidades

| Nivel | Texto | Sobre su relleno | Fondo | Superficie |
|---|---|---|---|---|
| critical | `#A52834` | 5,89 (`#FCE4E6`) | 6,03 | 6,73 |
| warning y caution | `#8A5A12` | 5,29 (`#FDF1DC`) | 5,01 | 5,60 |
| advisory | `#245C94` | 5,85 (`#E3EDF8`) | 5,87 | 6,56 |
| nominal | `#384252` | 8,80 (`#ECEFF4`) | 8,60 | 9,61 |
| correcto (`--id-ok-text`) | `#1F7A43` | 4,76 (`#E4F6EA`) | 4,54 | 5,07 |

El tono de `advisory` queda cerca del de la sección vuelo (`#4A78B5`). La sección informes del área de trabajo es `#1F7A6E` (4,38 sobre el fondo, figura). Se distinguen por la forma: la sección
es filo o icono y el aviso es texto o pastilla.
