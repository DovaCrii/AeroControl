"""LV-547: horas y distancia **según los logs subidos** (`FlightLogAnalysis`).

No son la bitácora de la aeronave ni los vuelos registrados (`AircraftLogbook`, `FlightRecord`):
sólo dicen lo que traen los archivos que alguien subió y el lector pudo analizar.
"""

from __future__ import annotations

from django.db.models import CharField, Value
from django.db.models.fields.json import KT
from django.db.models.functions import Cast, Coalesce, NullIf, Substr, TruncDate

from apps.core.tenancy import scope_queryset_to_visible_tenants

from ..models import FlightLogAnalysis


def flight_day_expression():
    """El día del vuelo como texto ISO: el de la hora local del log (con su zona); sin ella, el
    UTC, y sin ninguna, el de la subida (LV-590)."""

    def day(key):
        # En SQLite, `KT` devuelve el texto "null" para un `null` de JSON.
        return NullIf(Substr(KT(f"result__summary__{key}"), 1, 10), Value("null"))

    return Coalesce(
        day("started_at"),
        day("started_at_utc"),
        Cast(TruncDate("created_at"), CharField()),
        output_field=CharField(),
    )


def _add(groups, key, seconds, metres, **identity):
    group = groups.get(key)
    if group is None:
        group = groups[key] = {**identity, "flights": 0, "seconds": 0.0, "metres": 0.0}
    group["flights"] += 1
    group["seconds"] += seconds
    group["metres"] += metres


def _number(value):
    """La duración o distancia leída con `KT`; en SQLite un `null` de JSON llega como "null"."""
    return None if value is None or value == "null" else float(value)


def _rows(groups):
    """Horas y km con un decimal, redondeados sobre la suma; la fila sin dato va al final."""
    return [
        {
            **group,
            "hours": round(group["seconds"] / 3600, 1),
            "km": round(group["metres"] / 1000, 1),
        }
        for group in sorted(groups.values(), key=lambda g: (not g["label"], g["label"]))
    ]


def flight_log_totals(user, start, end, cost_center=None) -> dict:
    """Totales de los logs activos cuyo día de vuelo cae entre `start` y `end` (inclusive).

    Acota por empresa como el panel (`cost_center__tenant_id`, sin consultas propias) y hace una
    sola consulta, sin cargar `result`. El mismo archivo subido dos veces
    (`document.content_sha256`) cuenta una vez: la primera subida. Una duración ausente no suma y
    se informa en `without_duration`. `errors` cuenta los archivos que el lector no pudo leer.
    LV-591: `deviations` son los vuelos con veredicto guardado `warning` o `critical`, y
    `without_verdict`, los que no se pudieron comparar o aún no se calculan.
    """
    queryset = scope_queryset_to_visible_tenants(
        FlightLogAnalysis.objects.filter(
            is_active=True,
            status__in=[FlightLogAnalysis.STATUS_OK, FlightLogAnalysis.STATUS_ERROR],
        ),
        user,
        "cost_center__tenant_id",
    )
    if cost_center is not None:
        queryset = queryset.filter(cost_center=cost_center)
    rows = (
        queryset.annotate(
            flight_day=flight_day_expression(),
            duration=KT("result__summary__duration_s"),
            distance=KT("result__summary__distance_m"),
        )
        .filter(flight_day__gte=start.isoformat(), flight_day__lte=end.isoformat())
        .order_by("created_at", "pk")
        .values_list(
            "status",
            "document_id",
            "document__content_sha256",
            "duration",
            "distance",
            "aircraft_id",
            "aircraft__registration",
            "cost_center_id",
            "cost_center__code",
            "cost_center__color_slot",
            "compliance_level",
        )
    )
    seen = set()
    total, by_aircraft, by_cost_center = {}, {}, {}
    without_duration = errors = deviations = without_verdict = 0
    for (
        status,
        document_id,
        sha256,
        duration,
        distance,
        aircraft_id,
        registration,
        centre_id,
        code,
        color_slot,
        level,
    ) in rows:
        key = (status, sha256 or document_id)  # sin huella no hay con qué comparar
        if key in seen:
            continue
        seen.add(key)
        if status == FlightLogAnalysis.STATUS_ERROR:
            errors += 1
            continue
        seconds, metres = _number(duration), _number(distance)
        if seconds is None:
            without_duration += 1
        if level in FlightLogAnalysis.COMPLIANCE_DEVIATIONS:
            deviations += 1
        elif level != FlightLogAnalysis.COMPLIANCE_OK:
            without_verdict += 1
        seconds, metres = seconds or 0.0, metres or 0.0
        _add(total, None, seconds, metres, label="")
        _add(by_aircraft, aircraft_id, seconds, metres, label=registration or "")
        _add(
            by_cost_center,
            centre_id,
            seconds,
            metres,
            label=code or "",
            tone=f"cc-s{color_slot}" if color_slot else "",
        )
    return {
        "total": _rows(total)[0] if total else None,
        "by_aircraft": _rows(by_aircraft),
        "by_cost_center": _rows(by_cost_center),
        "without_duration": without_duration,
        "errors": errors,
        "deviations": deviations,
        "without_verdict": without_verdict,
    }
