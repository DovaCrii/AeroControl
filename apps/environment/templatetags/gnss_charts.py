"""SVG de servidor de «Entorno»: banda y línea del centelleo GNSS (LV-367) e instrumentos (LV-537).

Los instrumentos (anemómetro, reloj de 24 h y regla de distancia) tienen sus estilos en
`environment.css`; dibujan hechos, sin escala de límites ni veredicto de vuelo.

Mismas reglas que `compliance_charts` (las vigila `test_lv367_gnss_day.py`):

- **Geometría calculada en Python y escrita como atributos.** Ningún `style=""` (la CSP lo bloquea): los
  colores viven en `identity.css` por clase (`id-gx-*`).
- **Nunca sólo un dibujo:** cada `<svg>` es `role="img"` con `<title>` y `<desc>` que dicen la ventana y la
  hora, y la plantilla imprime la misma cifra al lado.
- **Sin escala de intensidad.** La fuente no publica ningún índice (S4, ROTI, TEC, Kp): el dibujo muestra
  CUÁNDO es la ventana típica, jamás cuánto. La ventana va con trama, no sólo con color.
- Sin JavaScript ni animación. Todo texto se escapa; el HTML sólo se arma con números formateados acá.
"""

import math

from django import template
from django.template.defaultfilters import floatformat
from django.utils.html import escape
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils.translation import ngettext, pgettext

register = template.Library()

WIDTH = 288
BAR_Y = 8
BAR_H = 16
HEIGHT = 44


def _n(value):
    """Un número para un atributo SVG: dos decimales como máximo y sin ceros de relleno."""
    text = f"{float(value):.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _x(fraction):
    return fraction * WIDTH


def describe(day):
    """`(título, descripción)` del dibujo, en el idioma activo; dicen lo mismo que el texto impreso al lado."""
    title = _("Typical scintillation window over the next 24 hours")
    if day["window_label"]:
        desc = _(
            "Typical window: %(window)s. The marker is the current time, %(now)s. "
            "Statistical reference, not a measurement."
        ) % {"window": day["window_label"], "now": day["now_label"]}
    else:
        desc = _(
            "No typical window in these 24 hours. The marker is the current time, %(now)s. "
            "Statistical reference, not a measurement."
        ) % {"now": day["now_label"]}
    return title, desc


def render_day_band(day, uid):
    """La banda compacta de 24 horas (12:00 a 12:00): pista, ventana con trama, «ahora» y el eje cada 6 horas."""
    uid = escape(uid)
    title, desc = describe(day)
    parts = [
        f'<svg class="id-gx-svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'role="img" aria-labelledby="{uid}-t {uid}-d" focusable="false">'
        f'<title id="{uid}-t">{escape(title)}</title>'
        f'<desc id="{uid}-d">{escape(desc)}</desc>',
        f'<defs><pattern id="{uid}-h" width="6" height="6" patternUnits="userSpaceOnUse" '
        f'patternTransform="rotate(45)"><line class="id-gx-hatch" x1="0" y1="0" x2="0" y2="6" '
        f'stroke-width="2.5"/></pattern></defs>',
        f'<rect class="id-gx-track" x="0.5" y="{BAR_Y}" width="{WIDTH - 1}" height="{BAR_H}" rx="4"/>',
    ]
    for x0, x1 in day["window"]:
        parts.append(
            f'<rect class="id-gx-win" x="{_n(_x(x0))}" y="{BAR_Y}" width="{_n(_x(x1 - x0))}" '
            f'height="{BAR_H}" fill="url(#{uid}-h)"/>'
        )
    now_x = _x(day["now"])
    parts.append(
        f'<line class="id-gx-now" x1="{_n(now_x)}" y1="{BAR_Y - 4}" x2="{_n(now_x)}" '
        f'y2="{BAR_Y + BAR_H + 2}" stroke-width="2"/>'
        f'<circle class="id-gx-now-dot" cx="{_n(now_x)}" cy="{BAR_Y - 4}" r="3"/>'
    )
    last = len(day["ticks"]) - 1
    for index, (fraction, label) in enumerate(day["ticks"]):
        anchor = "start" if index == 0 else "end" if index == last else "middle"
        parts.append(
            f'<text class="id-gx-tick" x="{_n(_x(fraction))}" y="{HEIGHT - 4}" '
            f'text-anchor="{anchor}">{escape(label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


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


# Instrumentos de la franja (LV-537). Diales de 56x56 con centro (28, 28).
DIAL = 56
MID = DIAL / 2
RULER_W, RULER_H = 120, 20
RULER_X0, RULER_X1, RULER_Y = 6, 114, 5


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


def _svg(css_class, width, height, uid, title, desc, body):
    return (
        f'<svg class="{css_class}" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-labelledby="{uid}-t {uid}-d" focusable="false">'
        f'<title id="{uid}-t">{escape(title)}</title>'
        f'<desc id="{uid}-d">{escape(desc)}</desc>{body}</svg>'
    )


def render_anemometer(weather, uid):
    """Anillo N/E/S/O y flecha que entra desde donde viene el viento; sin dirección no hay flecha."""
    uid = escape(uid)
    desc = _("Wind %(wind)s km/h.") % {"wind": weather["wind"]}
    if weather["gust"] is not None:
        desc += " " + _("Gusts %(gust)s km/h.") % {"gust": weather["gust"]}
    direction = weather["wind_dir"]
    if direction is None:
        desc += " " + _("No wind direction.")
    else:
        desc += " " + str(WIND_ORIGINS[int((direction % 360 + 22.5) // 45) % 8])
    body = f'<circle class="env-ring" cx="{_n(MID)}" cy="{_n(MID)}" r="16"/>'
    for x, y, letter in (
        (MID, 10, pgettext("compass point", "N")),
        (50.5, 32.5, pgettext("compass point", "E")),
        (MID, 55, pgettext("compass point", "S")),
        (5.5, 32.5, pgettext("compass point", "W")),
    ):
        body += (
            f'<text class="env-letter" x="{_n(x)}" y="{_n(y)}" '
            f'text-anchor="middle">{escape(letter)}</text>'
        )
    if direction is not None:
        # Dibujada para viento del norte (entra por arriba); el giro la lleva a su origen.
        body += (
            f'<path class="env-arrow" d="M28 15V37M23 31L28 37L33 31" '
            f'transform="rotate({_n(direction % 360)} {_n(MID)} {_n(MID)})"/>'
        )
    return _svg("env-dial", DIAL, DIAL, uid, _("Wind now"), desc, body)


def _polar(fraction, radius):
    """El punto del dial para una fracción del tramo de 24 h: 0 (las 12:00) arriba, en sentido horario."""
    angle = 2 * math.pi * fraction
    return MID + radius * math.sin(angle), MID - radius * math.cos(angle)


def _sector(x0, x1, outer, inner):
    """El trozo de anillo entre dos fracciones (nunca la vuelta entera, que SVG no dibuja)."""
    x1 = min(x1, x0 + 0.999)
    large = 1 if x1 - x0 > 0.5 else 0
    a, b = _polar(x0, outer), _polar(x1, outer)
    c, d = _polar(x1, inner), _polar(x0, inner)
    return (
        f"M{_n(a[0])} {_n(a[1])}A{outer} {outer} 0 {large} 1 {_n(b[0])} {_n(b[1])}"
        f"L{_n(c[0])} {_n(c[1])}A{inner} {inner} 0 {large} 0 {_n(d[0])} {_n(d[1])}Z"
    )


def render_clock(day, uid):
    """Reloj de 24 h: noche por fuera, ventana típica (con su trama) por dentro y aguja en la hora actual."""
    uid = escape(uid)
    title = _("Night, typical window and current time on a 24-hour dial")
    body = (
        f'<defs><pattern id="{uid}-h" width="6" height="6" patternUnits="userSpaceOnUse" '
        f'patternTransform="rotate(45)"><line class="id-gx-hatch" x1="0" y1="0" x2="0" y2="6" '
        f'stroke-width="2.5"/></pattern></defs>'
        f'<circle class="env-ring" cx="28" cy="28" r="26"/>'
        f'<circle class="env-ring" cx="28" cy="28" r="12"/>'
    )
    for x0, x1 in day["night"]:
        body += f'<path class="id-gx-night" d="{_sector(x0, x1, 26, 21)}"/>'
    for x0, x1 in day["window"]:
        body += (
            f'<path class="id-gx-win" d="{_sector(x0, x1, 21, 12)}" '
            f'fill="url(#{uid}-h)"/>'
        )
    # Las cuatro marcas de cada 6 horas (12, 18, 00 y 06).
    for quarter in range(4):
        a, b = _polar(quarter / 4, 26), _polar(quarter / 4, 22)
        body += (
            f'<line class="env-tick" x1="{_n(a[0])}" y1="{_n(a[1])}" '
            f'x2="{_n(b[0])}" y2="{_n(b[1])}"/>'
        )
    x, y = _polar(day["now"], 23)
    body += (
        f'<g class="env-needle"><line x1="28" y1="28" x2="{_n(x)}" y2="{_n(y)}"/></g>'
        f'<circle class="env-hub" cx="28" cy="28" r="2.5"/>'
    )
    return _svg("env-dial", DIAL, DIAL, uid, title, describe_full(day)[1], body)


def render_ruler(fact, uid):
    """Regla de 0 a `fact.km` con un rombo hueco por zona nombrada, a su distancia (0 si toca)."""
    uid = escape(uid)
    near = float(fact["km"])
    limit = floatformat(near, -1)
    distances = [pair["distance_km"] for pair in fact["pairs"]]
    if distances:
        desc = ngettext(
            "%(count)s zone within %(km)s km, at %(list)s km.",
            "%(count)s zones within %(km)s km, at %(list)s km.",
            len(distances),
        ) % {
            "count": len(distances),
            "km": limit,
            "list": "; ".join(floatformat(d, 1) for d in distances),
        }
    else:
        desc = _("No zones within %(km)s km.") % {"km": limit}
    if fact["more"]:
        desc += " " + ngettext(
            "%(count)s more zone is not drawn.",
            "%(count)s more zones are not drawn.",
            fact["more"],
        ) % {"count": fact["more"]}
    body = (
        f'<path class="env-line" d="M{RULER_X0} {RULER_Y}H{RULER_X1}'
        f'M{RULER_X0} 2V8M{RULER_X1} 2V8"/>'
    )
    for index, distance in enumerate(distances, 1):
        share = min(max(distance / near, 0), 1) if near > 0 else 0
        x = RULER_X0 + share * (RULER_X1 - RULER_X0)
        body += (
            f'<path class="env-mark env-mark--{index}" d="M{_n(x)} 1L{_n(x + 4)} {RULER_Y}'
            f'L{_n(x)} 9L{_n(x - 4)} {RULER_Y}Z"/>'
        )
    body += (
        f'<text class="env-letter" x="0" y="19">0</text>'
        f'<text class="env-letter" x="{RULER_W}" y="19" text-anchor="end">{escape(limit)} km</text>'
    )
    title = _("Distance from the permit areas to the nearby zones")
    return _svg("env-ruler", RULER_W, RULER_H, uid, title, desc, body)


@register.simple_tag
def env_anemometer(weather, uid):
    return mark_safe(render_anemometer(weather, uid))  # nosec B308 B703


@register.simple_tag
def env_clock(day, uid):
    return mark_safe(render_clock(day, uid))  # nosec B308 B703


@register.simple_tag
def env_ruler(fact, uid):
    return mark_safe(render_ruler(fact, uid))  # nosec B308 B703


@register.simple_tag
def gnss_day_band(day, uid):
    return mark_safe(render_day_band(day, uid))  # nosec B308 B703


@register.simple_tag
def gnss_day_chart(day, uid):
    return mark_safe(render_day_chart(day, uid))  # nosec B308 B703
