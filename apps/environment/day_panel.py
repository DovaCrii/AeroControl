"""Las 24 horas de «Entorno hoy» (LV-661): un solo eje que empieza en la hora actual.

Función pura sobre lo que la franja ya tenía: el pronóstico, el resumen y las horas de la tarjeta
completa (`_hour_rows`) y la ventana de centelleo (`gnss_band`). No llama a nadie ni lee la base, y no
repite esos cálculos. Cada tramo del eje es UNA hora real (el cambio de septiembre salta una hora de
reloj y el de abril repite una). Sin pronóstico quedan sólo las horas y la ventana: no se inventa nada.
"""

from datetime import timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.weather import panel

from .gnss_day import SPAN, _clip

SLOTS = 24
SLOT_WIDTH = 10  # unidades del viewBox por hora
WIDTH = SLOTS * SLOT_WIDTH
HOUR = timedelta(hours=1)


def _first_slot(summary, forecast):
    """El comienzo (UTC) de la hora en curso, según el mismo «ahora» que usa la tarjeta."""
    if not forecast:
        local = summary.now.replace(minute=0, second=0, microsecond=0)
        return local.astimezone(dt_timezone.utc), summary.now
    now = panel._local_now(forecast).replace(
        tzinfo=summary.zone, fold=panel._local_fold(forecast)
    )
    floor = now.replace(minute=0, second=0, microsecond=0)
    return floor.astimezone(dt_timezone.utc), now


def _forecast_rows(forecast, moments):
    """La fila de `_hour_rows` de cada hora del eje, o `None` si el pronóstico no la trae."""
    units = forecast.get("units") or {}
    to_kmh = panel._KMH_PER_UNIT.get(units.get("wind_speed_10m", "ms"), 3.6)
    by_hour = {}
    for row in panel._hour_rows(forecast, moments[0], to_kmh):
        by_hour.setdefault(row["moment"], []).append(row)
    # Con la hora repetida de abril hay dos filas iguales: se reparten en orden.
    return [by_hour[m].pop(0) if by_hour.get(m) else None for m in moments]


def _window(forecast, moments):
    """`([(x0, x1)], rótulo)` de la ventana típica de centelleo, con el cálculo de la franja del Tiempo."""
    band = panel.gnss_band(
        forecast or {"timezone": settings.TIME_ZONE},
        [{"moment": m} for m in moments],
    )
    if not band:
        return [], ""
    total = SLOTS * panel.STRIP_STEP
    return [
        (s["left"] / total, (s["left"] + s["width"]) / total) for s in band["segments"]
    ], band["label"]


def _night(summary, begin):
    spans = []
    first = begin.astimezone(summary.zone).date() - timedelta(days=1)
    for offset in range(3):
        day = first + timedelta(days=offset)
        sunset = summary.sunsets.get(day)
        sunrise = summary.sunrises.get(day + timedelta(days=1))
        if sunset and sunrise:
            clipped = _clip(sunset, sunrise, begin, begin + SPAN)
            if clipped:
                spans.append(clipped)
    return spans


def _alerts(events, zone, begin):
    """Los avisos del pronóstico que tocan las 24 horas; `end` es la ÚLTIMA hora que lo dispara."""
    found = []
    for event in events:
        start, end = event["start"], event["end"] or event["start"]
        if start is None:
            continue
        clipped = _clip(
            start.replace(tzinfo=zone),
            end.replace(tzinfo=zone) + HOUR,
            begin,
            begin + SPAN,
        )
        if clipped:
            found.append({**event, "span": clipped})
    return found


def _inside(spans, index):
    middle = (index + 0.5) / SLOTS
    return any(x0 <= middle < x1 for x0, x1 in spans)


def day_panel(summary, forecast, *, weather=None, gnss=False):
    """Todo lo que dibuja el bloque de 24 horas.

    `weather` es `current_conditions(forecast)` cuando la persona ve el tiempo y hay pronóstico (si
    no, `None`: no hay carriles del tiempo); `gnss` dice si ve el centelleo.
    """
    begin, now = _first_slot(summary, forecast)
    local = [(begin + index * HOUR).astimezone(summary.zone) for index in range(SLOTS)]
    moments = [m.replace(tzinfo=None) for m in local]
    rows = _forecast_rows(forecast, moments) if weather else [None] * SLOTS
    window, window_label = _window(forecast, moments) if gnss else ([], "")
    night = _night(summary, begin) if forecast else []
    alerts = _alerts(summary.events, summary.zone, begin) if weather else []

    slots = []
    for index, moment in enumerate(local):
        row = rows[index]
        slot = {
            "hour": moment.strftime("%H"),
            "when": date_format(moments[index], "D H:i"),
            "temp": row["temp"] if row else None,
            "wind": row["wind"] if row else None,
            "gust": row["gust"] if row else None,
            "condition": "",
        }
        if row and row["weather_code"] is not None:
            slug = panel.condition_slug(row["weather_code"], row["wind"], row["gust"])
            slot["condition"] = str(panel.CONDITION_LABELS[slug])
        if index == 0:
            slot["when"] = _("Now · %(time)s") % {"time": now.strftime("%H:%M")}
            if weather:  # ahora manda lo observado, igual que en la tarjeta completa
                slot.update(
                    temp=weather["temp"],
                    wind=weather["wind"],
                    gust=weather["gust"],
                    condition=str(weather["condition"]),
                )
        notes = [str(a["label"]) for a in alerts if _inside([a["span"]], index)]
        # Un aviso que ya es la condición («Tormenta eléctrica») no se escribe dos veces.
        notes = [note for note in notes if note != slot["condition"]]
        if _inside(night, index):
            notes.append(_("Night"))
        if _inside(window, index):
            notes.append(_("Scintillation window"))
        slot["notes"] = " · ".join(notes)
        slots.append(slot)

    temps = [s["temp"] for s in slots if s["temp"] is not None]
    winds = [s["wind"] for s in slots if s["wind"] is not None]
    gusts = [s["gust"] for s in slots if s["gust"] is not None]
    return {
        "slots": slots,
        "ticks": [slots[i]["hour"] for i in range(0, SLOTS, 6)],
        "temp_high": max(temps, default=None),
        "temp_low": min(temps, default=None),
        "wind_high": max(winds, default=None),
        "gust_high": max(gusts, default=None),
        "wind_dir": weather["wind_dir"] if weather else None,
        "alerts": alerts,
        "night": night,
        "window": window,
        "window_label": window_label,
        "has_night": bool(night),
        "gnss": gnss,
    }
