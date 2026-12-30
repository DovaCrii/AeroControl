"""SVG de servidor de «Entorno»: la línea del centelleo GNSS (LV-367) y los carriles de 24 h (LV-661).

Los carriles de la franja del panel tienen sus estilos en `environment.css`; dibujan hechos, sin escala
de límites ni veredicto de vuelo.

Mismas reglas que `compliance_charts` (las vigila `test_lv367_gnss_day.py`):

- **Geometría calculada en Python y escrita como atributos.** Ningún `style=""` (la CSP lo bloquea): los
  colores viven en `identity.css` por clase (`id-gx-*`).
- **Nunca sólo un dibujo:** cada `<svg>` es `role="img"` con `<title>` y `<desc>` que dicen la ventana y la
  hora, y la plantilla imprime la misma cifra al lado.
- **Sin escala de intensidad.** La fuente no publica ningún índice (S4, ROTI, TEC, Kp): el dibujo muestra
  CUÁNDO es la ventana típica, jamás cuánto. La ventana va con trama, no sólo con color.
- Sin JavaScript ni animación. Todo texto se escapa; el HTML sólo se arma con números formateados acá.
"""

from django import template
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.environment.day_panel import SLOT_WIDTH
from apps.environment.day_panel import WIDTH as DAY_WIDTH

register = template.Library()

WIDTH = 288


def _n(value):
    """Un número para un atributo SVG: dos decimales como máximo y sin ceros de relleno."""
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _x(fraction):
    return fraction * WIDTH


def describe_full(day):
    """`(título, descripción)` de la línea completa: noche, ventana, hora pico y «ahora»."""
    title = _("Night and typical scintillation window over 24 hours")
    parts = []
    if day["night_label"]:
        parts.append(_("Night: %(night)s.") % {"night": day["night_label"]})
    if day["window_label"]:
        parts.append(_("Typical window: %(window)s.") % {"window": day["window_label"]})
        if day["peak"]:
            parts.append(
                _("Peak hour: %(peak)s (our interpretation).")
                % {"peak": day["peak_label"]}
            )
    else:
        parts.append(_("No typical window in these 24 hours."))
    parts.append(
        _("The marker is the current time, %(now)s.") % {"now": day["now_label"]}
    )
    parts.append(_("Statistical reference, not a measurement."))
    return title, " ".join(str(p) for p in parts)


# Geometría de la línea completa (unidades del viewBox): rótulo, pista, rótulo, pista, hora pico y eje.
NIGHT_LABEL_Y, NIGHT_Y = 12, 18
WINDOW_LABEL_Y, WINDOW_Y = 50, 56
TRACK_H = 14
PEAK_LABEL_Y, AXIS_Y, CHART_H = 90, 106, 112


def render_day_chart(day, uid):
    """La línea de 24 horas en pistas separadas: «Noche», «Ventana típica», hora pico y «ahora».

    Sin pronóstico no hay pista de noche (no se inventa); fuera de temporada no hay ventana ni hora pico.
    Cada pista lleva su rótulo escrito encima, y la ventana va con trama además de color.
    """
    uid = escape(uid)
    title, desc = describe_full(day)
    parts = [
        f'<svg class="id-gx-svg id-gx-svg--full" width="{WIDTH}" height="{CHART_H}" '
        f'viewBox="0 0 {WIDTH} {CHART_H}" role="img" aria-labelledby="{uid}-t {uid}-d" '
        f'focusable="false">'
        f'<title id="{uid}-t">{escape(title)}</title>'
        f'<desc id="{uid}-d">{escape(desc)}</desc>',
        f'<defs><pattern id="{uid}-h" width="6" height="6" patternUnits="userSpaceOnUse" '
        f'patternTransform="rotate(45)"><line class="id-gx-hatch" x1="0" y1="0" x2="0" y2="6" '
        f'stroke-width="2.5"/></pattern></defs>',
    ]
    if day["night_label"]:
        parts.append(
            f'<text class="id-gx-label" x="0" y="{NIGHT_LABEL_Y}">{escape(_("Night"))}</text>'
            f'<rect class="id-gx-track" x="0.5" y="{NIGHT_Y}" width="{WIDTH - 1}" height="{TRACK_H}" rx="4"/>'
        )
        for x0, x1 in day["night"]:
            parts.append(
                f'<rect class="id-gx-night" x="{_n(_x(x0))}" y="{NIGHT_Y}" '
                f'width="{_n(_x(x1 - x0))}" height="{TRACK_H}"/>'
            )
    parts.append(
        f'<text class="id-gx-label" x="0" y="{WINDOW_LABEL_Y}">{escape(_("Typical window"))}</text>'
        f'<rect class="id-gx-track" x="0.5" y="{WINDOW_Y}" width="{WIDTH - 1}" height="{TRACK_H}" rx="4"/>'
    )
    for x0, x1 in day["window"]:
        parts.append(
            f'<rect class="id-gx-win" x="{_n(_x(x0))}" y="{WINDOW_Y}" width="{_n(_x(x1 - x0))}" '
            f'height="{TRACK_H}" fill="url(#{uid}-h)"/>'
        )
    for fraction in day["peak"]:
        px = _x(fraction)
        # El rótulo mide ~240 unidades: cerca de un borde se ancla hacia adentro para no salirse.
        anchor = "start" if px < 120 else "end" if px > WIDTH - 120 else "middle"
        parts.append(
            f'<line class="id-gx-peak" x1="{_n(px)}" y1="{WINDOW_Y}" x2="{_n(px)}" '
            f'y2="{PEAK_LABEL_Y - 12}" stroke-width="1.5" stroke-dasharray="3 2"/>'
            f'<text class="id-gx-label id-gx-label--peak" x="{_n(px)}" y="{PEAK_LABEL_Y}" '
            f'text-anchor="{anchor}">{escape(day["peak_label"])} · {escape(_("peak hour (our interpretation)"))}</text>'
        )
    now_x = _x(day["now"])
    top = NIGHT_Y - 4 if day["night_label"] else WINDOW_Y - 4
    parts.append(
        f'<line class="id-gx-now" x1="{_n(now_x)}" y1="{top}" x2="{_n(now_x)}" '
        f'y2="{WINDOW_Y + TRACK_H + 2}" stroke-width="2"/>'
        f'<circle class="id-gx-now-dot" cx="{_n(now_x)}" cy="{top}" r="3"/>'
    )
    last = len(day["ticks"]) - 1
    for index, (fraction, label) in enumerate(day["ticks"]):
        anchor = "start" if index == 0 else "end" if index == last else "middle"
        parts.append(
            f'<text class="id-gx-tick" x="{_n(_x(fraction))}" y="{AXIS_Y}" '
            f'text-anchor="{anchor}">{escape(label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


# De dónde viene el viento, en sectores de 45° desde el norte. Sólo lo lee el `<desc>`.
WIND_ORIGINS = (
    gettext_lazy("The wind comes from the north."),
    gettext_lazy("The wind comes from the northeast."),
    gettext_lazy("The wind comes from the east."),
    gettext_lazy("The wind comes from the southeast."),
    gettext_lazy("The wind comes from the south."),
    gettext_lazy("The wind comes from the southwest."),
    gettext_lazy("The wind comes from the west."),
    gettext_lazy("The wind comes from the northwest."),
)


def wind_origin(direction):
    """La frase «de dónde viene el viento», en sectores de 45°; sin dirección, lo dice."""
    if direction is None:
        return _("No wind direction.")
    return str(WIND_ORIGINS[int((direction % 360 + 22.5) // 45) % 8])


# Alto (px, 1:1 con el viewBox) de cada carril de las 24 horas (LV-661). El ancho se estira.
# «sky» junta la noche y la ventana típica de centelleo en un solo carril.
LANE_HEIGHTS = {"temp": 36, "wind": 24, "alerts": 10, "sky": 14}


def _slot_x(index):
    return index * SLOT_WIDTH + SLOT_WIDTH / 2


def _blocks(spans, css_class, height, top=0):
    return "".join(
        f'<rect class="{css_class}" x="{_n(x0 * DAY_WIDTH)}" y="{top + 0.5}" '
        f'width="{_n((x1 - x0) * DAY_WIDTH)}" height="{height - 1}"/>'
        for x0, x1 in spans
    )


def _temp_points(day, height):
    known = [
        (i, s["temp"]) for i, s in enumerate(day["slots"]) if s["temp"] is not None
    ]
    if not known:
        return []
    low, high = day["temp_low"], day["temp_high"]
    span = (high - low) or 1
    return [(i, 5 + (high - temp) / span * (height - 11)) for i, temp in known]


def _temp_lane(day, height):
    points = _temp_points(day, height)
    if not points:
        return "", _("Temperature: no data.")
    line = "L".join(f"{_n(_slot_x(i))} {_n(y)}" for i, y in points)
    first, last = _slot_x(points[0][0]), _slot_x(points[-1][0])
    ys = dict(points)
    body = (
        f'<path class="ev-area" d="M{_n(first)} {height}L{line}L{_n(last)} {height}Z"/>'
        f'<path class="ev-line" d="M{line}"/>'
    )
    at_now = f"M{_n(_slot_x(0))} {_n(ys[0])}h0" if 0 in ys else ""
    listed = ",".join(_n(ys[i]) if i in ys else "" for i in range(len(day["slots"])))
    body += f'<path class="ev-dot" data-env-dot data-ys="{listed}" d="{at_now}"/>'
    title = _("Temperature over 24 hours: high %(high)s°, low %(low)s°.") % {
        "high": day["temp_high"],
        "low": day["temp_low"],
    }
    return body, title


def _wind_lane(day, height):
    top = max(day["wind_high"] or 0, day["gust_high"] or 0, 10)
    body = f'<path class="ev-base" d="M0 {height - 0.5}H{DAY_WIDTH}"/>'
    for index, slot in enumerate(day["slots"]):
        x = index * SLOT_WIDTH + 2
        if slot["wind"] is not None:
            tall = slot["wind"] / top * (height - 2)
            body += (
                f'<rect class="ev-bar" x="{x}" y="{_n(height - tall)}" '
                f'width="{SLOT_WIDTH - 4}" height="{_n(tall)}"/>'
            )
        if slot["gust"] is not None:  # las ráfagas sólo si llegan
            y = height - slot["gust"] / top * (height - 2)
            body += f'<path class="ev-gust" d="M{x} {_n(y)}h{SLOT_WIDTH - 4}"/>'
    if day["wind_high"] is None:
        title = _("Wind: no data.")
    else:
        title = _("Wind over 24 hours: maximum %(wind)s km/h.") % {
            "wind": day["wind_high"]
        }
    return body, title


def render_lane(day, kind, uid):
    """Un carril de las 24 horas: la forma, el cursor de la hora elegida y su descripción."""
    uid = escape(uid)
    height = LANE_HEIGHTS[kind]
    desc = ""
    if kind == "temp":
        body, title = _temp_lane(day, height)
    elif kind == "wind":
        body, title = _wind_lane(day, height)
        desc = wind_origin(day["wind_dir"])
    elif kind == "alerts":
        body = "".join(
            _blocks([a["span"]], f"ev-alert ev-alert--{escape(a['level'])}", height)
            for a in day["alerts"]
        )
        title = _("Alerts: %(names)s.") % {
            "names": ", ".join(str(a["label"]) for a in day["alerts"]) or _("none")
        }
    else:  # «sky»: la noche y, dentro de ella, la ventana típica
        body = _blocks(day["night"], "ev-night", height)
        body += _blocks(day["window"], "ev-window", height - 6, 3)
        parts = [_("Night hours")] if day["night"] else []
        if day["window_label"]:
            parts.append(
                _("Typical window: %(window)s.") % {"window": day["window_label"]}
            )
        elif day["gnss"]:
            parts.append(_("No typical window in these 24 hours."))
        title = " · ".join(str(part) for part in parts)
    grid = "".join(
        f'<path class="ev-grid" d="M{x} 0V{height}"/>' for x in (60, 120, 180)
    )
    x = _n(_slot_x(0))
    cursor = f'<path class="ev-cursor" data-env-cursor d="M{x} 0V{height}"/>'
    extra = f'<desc id="{uid}-d">{escape(desc)}</desc>' if desc else ""
    labelled = f"{uid}-t {uid}-d" if desc else f"{uid}-t"
    return (
        f'<svg class="ev-svg ev-svg--{kind}" width="100%" height="{height}" '
        f'viewBox="0 0 {DAY_WIDTH} {height}" preserveAspectRatio="none" role="img" '
        f'aria-labelledby="{labelled}" focusable="false">'
        f'<title id="{uid}-t">{escape(title)}</title>{extra}{grid}{body}{cursor}</svg>'
    )


@register.simple_tag
def env_lane(day, kind):
    return mark_safe(render_lane(day, kind, f"env-gx-{kind}"))  # nosec B308 B703


@register.simple_tag
def gnss_day_chart(day, uid):
    return mark_safe(render_day_chart(day, uid))  # nosec B308 B703
