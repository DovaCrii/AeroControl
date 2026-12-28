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

- **El acento `#D9A24D` se usa sólo en el shell** (sobre la superficie clara da 2,16:1).
- **La acción `#126878` nunca se usa en el shell** (sobre pizarra da 2,37:1).
- **Foco:** pizarra `#172737` en el área de trabajo y `#F0F5F8` en el shell.
- **Selección:** fondo `#DCEDEF` más barra de 3 px de acción (y casilla si la hay); el fondo solo no basta (1,14:1).
- **En el shell,** la fila actual lleva fondo `#2B4658`, marca lateral e icono de acento y negrita (el fondo solo da 1,53:1).
- **Los iconos de las demás filas van en gris claro** (`--ac-shell-muted`); el ámbar queda para la fila actual.
- **El estado siempre lleva texto o símbolo,** nunca sólo color.
- **Los colores de sección sobre el área de trabajo son figura, no texto** (3,62 a 4,52:1).

## Shell

| Token | Hex | Sobre `#172737` | Sobre bloque `#22384B` | Sobre selección `#2B4658` |
|---|---|---|---|---|
| `--ac-shell-bg` | `#172737` | — | — | — |
| `--ac-shell-raised` (bloque de grupo) | `#22384B` | — | — | — |
| `--ac-shell-selected` | `#2B4658` | 1,53 | 1,22 | — |
| `--ac-shell-text` | `#F0F5F8` | 13,84 | 11,02 | 9,02 |
| `--ac-shell-muted` | `#B4C3CF` | 8,43 | 6,71 | 5,49 |
| `--ac-shell-accent` | `#D9A24D` | 6,68 | 5,32 | 4,35 (marca ≥ 3) |
| `--ac-shell-edge` (filo sin sección) | `#7D93A8` | 4,78 | 3,81 | 3,12 |
| `--ac-shell-border` (decorativo) | `#34495C` | 1,63 | 1,30 | — |
| `--ac-shell-focus` | `#F0F5F8` | 13,84 | 11,02 | 9,02 |
| Sección vuelo | `#9CC8FF` | 8,77 | 6,98 | 5,72 |
| Sección cumplimiento | `#C3B5FF` | 8,23 | 6,55 | 5,37 |
| Sección flota | `#E3A9F2` | 8,12 | 6,47 | 5,29 |
| Sección centros de costo | `#FFA6D2` | 8,42 | 6,71 | 5,49 |
| Sección informes | `#B9C5D6` | 8,70 | 6,93 | 5,67 |

## Área de trabajo

| Token | Hex | Fondo `#E8EDF0` | Superficie `#F7F9FA` | Control `#FFFFFF` | Lámina `#EEF2F5` |
|---|---|---|---|---|---|
| `--ac-text` | `#172B3A` | 12,34 | 13,78 | 14,55 | 12,93 |
| `--ac-text-secondary` | `#3B505D` | 7,15 | 7,98 | 8,43 | 7,49 |
| `--ac-text-muted` | `#56697A` | 4,82 | 5,38 | 5,68 | 5,05 |
| `--ac-control-border` = `--id-edge` | `#6B7A88` | 3,74 | 4,17 | 4,41 | 3,92 |
| `--ac-primary` (acción) | `#126878` | 5,43 | 6,07 | 6,41 | 5,69 |
| `--ac-focus-ring` | `#172737` | 12,88 | 14,39 | 15,20 | 13,50 |
| `--ac-border` (decorativo) | `#C1CCD3` | 1,39 | 1,55 | 1,63 | 1,45 |

- El secundario es `#3B505D` y no el `#465D6B` propuesto: aquel da 5,86:1 sobre el fondo y `LV-333` exige 7:1.
- Los tokens del shell y los ajustes de esta paleta viven en `static/css/shell.css`, que `base.html` carga sólo para pantalla, después de `identity.css`.
- Texto blanco sobre la acción: 6,41; sobre su paso oscuro `#0E5663` (hover): 8,30.
- Selección `--ac-primary-soft` `#DCEDEF`: texto 12,06; acción sobre ella 5,31; atenuado 4,71.
- `--ac-danger` `#C53B4D` como texto da 4,34 sobre el fondo: el texto de error usa `--sev-critical-text`.

## Severidades

| Nivel | Texto | Sobre su relleno | Fondo | Superficie |
|---|---|---|---|---|
| critical | `#A52834` | 5,89 (`#FCE4E6`) | 6,03 | 6,73 |
| warning y caution | `#8A5A12` | 5,29 (`#FDF1DC`) | 5,01 | 5,60 |
| advisory | `#245C94` | 5,85 (`#E3EDF8`) | 5,87 | 6,56 |
| nominal | `#384252` | 8,80 (`#ECEFF4`) | 8,60 | 9,61 |
| correcto (`--id-ok-text`) | `#1F7A43` | 4,76 (`#E4F6EA`) | 4,54 | 5,07 |

El tono de `advisory` queda cerca del de la sección vuelo (`#4A78B5`). Se distinguen por la forma: la sección
es filo o icono y el aviso es texto o pastilla.
