"""Diseño 5: los dibujos (SVG de servidor) y el contexto de la hoja de estado.

Las mismas reglas de `report_svg.py`: geometría calculada acá y escrita como atributos, ningún
`style=""` (los colores viven en `report-a4-v5.css`), sin JavaScript, todo texto de fuera
escapado y **el dato escrito junto al dibujo**: ninguna cifra se lee sólo del color.
"""

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe

from apps.reporting.fleet_sheet import fmt_date, fmt_day_month

register = template.Library()

WIDTH = 690
GANTT_LEFT = 72
GANTT_RIGHT = 392
GANTT_TEXT = 404
GANTT_COLUMN = 143
SYMBOLS = {"critical": "✕", "warning": "▲", "nominal": "●"}

#: G2: (llave, clase, símbolo, palabra en singular, en plural).
LINK_PARTS = (
    ("can", "flies", "●", "puede operar", "pueden operar"),
    ("unnamed", "partial", "▲", "sin permiso", "sin permiso"),
    ("down", "no_drone", "✕", "no operativo", "no operativos"),
    ("rest", "no_permit", "○", "resto", "resto"),
)


def _n(value):
    return f"{float(value):.2f}".rstrip("0").rstrip(".") or "0"


def _rect(css, x, y, width, height):
    return (
        f'<rect class="{css}" x="{_n(x)}" y="{_n(y)}" width="{_n(max(width, 0))}" '
        f'height="{_n(height)}"/>'
    )


def _text(css, x, y, value, anchor="start"):
    return (
        f'<text class="{css}" x="{_n(x)}" y="{_n(y)}" text-anchor="{anchor}">'
        f"{escape(value)}</text>"
    )


def _svg(css, width, height, label, parts):
    return mark_safe(  # nosec B308 B703
        f'<svg class="{css}" width="{_n(width)}" height="{_n(height)}" '
        f'viewBox="0 0 {_n(width)} {_n(height)}" role="img" aria-label="{escape(label)}" '
        f'focusable="false">{"".join(parts)}</svg>'
    )


@register.simple_tag
def v5_summary(payload, findings=None):
    from apps.reporting.v5 import summary

    return summary(payload, findings)


@register.simple_tag
def state_bar(states):
    """G1: la barra apilada de CC por estado, con «símbolo cifra» dentro de cada tramo."""
    total = sum(s["count"] for s in states)
    if not total:
        return ""
    parts, x = [], 0.0
    for state in states:
        if not state["count"]:
            continue
        width = WIDTH * state["count"] / total
        parts.append(_rect(f"rpt5-seg-{state['key']}", x, 0, width - 2, 22))
        if width >= 34:
            parts.append(
                _text(
                    "rpt5-segt",
                    x + (width - 2) / 2,
                    15.5,
                    f"{state['symbol']} {state['count']}",
                    "middle",
                )
            )
        x += width
    label = "; ".join(f"{s['count']} {s['word']}" for s in states)
    return _svg("rpt5-state", WIDTH, 22, f"Centros de Costo por estado: {label}", parts)


@register.filter
def link_words(row):
    """La cifra escrita junto a la barra G2."""
    return " · ".join(
        f"{symbol} {row[key]} {one if row[key] == 1 else many}"
        for key, _css, symbol, one, many in LINK_PARTS
        if row.get(key)
    )


@register.simple_tag
def link_bar(row):
    total = sum(row[key] for key, *_rest in LINK_PARTS)
    parts, x = [], 0.0
    for key, css, *_rest in LINK_PARTS:
        if not row[key]:
            continue
        width = 180 * row[key] / total
        parts.append(_rect(f"rpt5-seg-{css}", x, 1, width - 1.5, 10))
        x += width
    return _svg("rpt5-link", 180, 12, link_words(row), parts)


@register.simple_tag
def gantt(rows, cutoff):
    """G3: una fila por CC; cada tramo termina donde vence un permiso vigente. A la derecha van
    los folios y sus fechas en dos columnas, así ningún rótulo se monta sobre otro."""
    from apps.reporting.v5 import GANTT_DAYS, gantt_px, gantt_row_px

    def x_of(days):
        span = GANTT_RIGHT - GANTT_LEFT
        return GANTT_LEFT + span * max(min(days, GANTT_DAYS), 0) / GANTT_DAYS

    parts = [
        _text("rpt5-axis", GANTT_LEFT, 12, f"Corte {fmt_day_month(cutoff) or ''}"),
        _text("rpt5-axis", x_of(30), 26, "30 d", "middle"),
        _text("rpt5-axis", x_of(60), 26, "60 d", "middle"),
        _text("rpt5-axis", GANTT_RIGHT, 26, "90 d o más", "end"),
        _text(
            "rpt5-axis",
            GANTT_TEXT,
            12,
            "Folio y vencimiento (✕ ≤30 d · ▲ 31–60 d · ● >60 d)",
        ),
    ]
    y = 32.0
    for row in rows:
        row_height = gantt_row_px(row)
        parts.append(_rect("rpt5-rule", 0, y, WIDTH, 1))
        parts.append(_text("rpt5-code", 0, y + 15, row["code"]))
        previous = 0
        for permit in row["permits"]:
            days = max(min(permit["days"], GANTT_DAYS), 0)
            if days > previous:
                left, right = x_of(previous), x_of(days)
                parts.append(
                    _rect(
                        f"rpt5-gbar-{permit['band']}",
                        left,
                        y + 6,
                        right - left - 1.5,
                        9,
                    )
                )
                previous = days
        for index, permit in enumerate(row["permits"]):
            line, column = divmod(index, 2)
            parts.append(
                _text(
                    "rpt5-folio",
                    GANTT_TEXT + column * GANTT_COLUMN,
                    y + 15 + line * 15,
                    f"{SYMBOLS.get(permit['band'], '')} {permit['folio']} "
                    f"{fmt_day_month(permit['until'])}",
                )
            )
        y += row_height
    for days, css in ((0, "rpt5-cut"), (30, "rpt5-mark"), (60, "rpt5-mark")):
        parts.append(
            f'<line class="{css}" x1="{_n(x_of(days))}" y1="30" x2="{_n(x_of(days))}" '
            f'y2="{_n(y)}"/>'
        )
    label = (
        "Vigencia de los permisos por Centro de Costo, de 0 a 90 días desde el corte del "
        f"{fmt_date(cutoff) or ''}"
    )
    return _svg("rpt5-gantt", WIDTH, gantt_px(rows), label, parts)


@register.simple_tag
def year_bar(width, css="rpt5-year-fill", full=44, height=8):
    """La mini barra de G4 y G5; la cifra va escrita al lado."""
    return mark_safe(  # nosec B308 B703
        f'<svg class="rpt5-mini" width="{_n(full)}" height="{_n(height)}" aria-hidden="true" '
        f'focusable="false">{_rect("rpt5-rail", 0, 0, full, height)}'
        f"{_rect(css, 0, 0, width, height)}</svg>"
    )
