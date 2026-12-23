"""Diseño 5: «Cierre del año 2026», sólo en el informe de diciembre.

Las series mensuales salen de los **payloads de la revisión aprobada** de cada mes: un mes sin
informe aprobado se declara y no se rellena. El mes de diciembre es este mismo informe. Todo se
calcula al construir y queda congelado en `payload["year_close"]`.
"""

from datetime import date, timedelta

#: El año que se cierra y su primer mes con informe.
YEAR = 2026
START = date(2026, 8, 1)

#: Las series, en el orden en que se dibujan: (llave del payload, rótulo del papel).
SERIES = (
    ("permits_in_force", "Permisos vigentes"),
    ("cost_centres_without_permit", "CC sin permiso vigente"),
    ("permits_awaiting", "Trámites en curso"),
    ("permits_expiring_30d", "Permisos por vencer (30 días)"),
    ("incidents", "Incidentes del mes"),
    ("insurance_lapsed", "Seguros JAC vencidos"),
    ("credentials_lapsed", "Credenciales vencidas"),
)


def applies(period):
    return (period.year, period.month) == (YEAR, 12)


def series_values(payload):
    """Las cifras de un payload para las series; `None` si no la trae."""
    kpis = (payload or {}).get("kpis") or {}
    return {key: (kpis.get(key) or {}).get("value") for key, _label in SERIES}


def days_covered(intervals, start, end):
    """Días de `[start, end]` cubiertos por la unión de los intervalos (inclusive)."""
    total = 0
    reached = start - timedelta(days=1)
    for first, last in sorted(intervals):
        first, last = max(first, start, reached + timedelta(days=1)), min(last, end)
        if last >= first:
            total += (last - first).days + 1
            reached = last
    return total


def _months(cutoff, payload):
    from apps.reporting.models import ReportRun

    periods = [date(YEAR, month, 1) for month in range(START.month, 12)]
    approved = {}
    for run in ReportRun.objects.filter(
        period__in=periods, status=ReportRun.STATUS_APPROVED, is_active=True
    ).order_by("period", "revision"):
        approved[run.period] = run
    months = []
    for period in periods:
        run = approved.get(period)
        months.append(
            {
                "period": f"{period:%Y-%m}",
                "source": "approved" if run else "missing",
                "revision": run.revision if run else None,
                "values": series_values(run.payload) if run else {},
            }
        )
    months.append(
        {
            "period": f"{cutoff:%Y-%m}",
            "source": "this_report",
            "revision": None,
            "values": series_values(payload),
        }
    )
    return months


def collect_year(period, cutoff, payload, centres):
    """El cierre del año, o `None` si el período no es diciembre de 2026."""
    if not applies(period):
        return None
    from django.db import models

    from apps.compliance.models import NonConformity
    from apps.operations.models import FlightPermission

    permits = list(
        FlightPermission.objects.filter(
            status__in=(
                FlightPermission.STATUS_APPROVED,
                FlightPermission.STATUS_COMPLETED,
                FlightPermission.STATUS_EXPIRED,
            ),
            valid_from__lte=cutoff,
            valid_until__gte=START,
            created_at__date__lte=cutoff,
        )
        .filter(
            models.Q(is_active=True)
            | models.Q(archived_at__isnull=False, archived_at__date__gt=cutoff)
        )
        .values_list("cost_center__code", "valid_from", "valid_until", "renews_id")
    )
    spans = {}
    for code, valid_from, valid_until, _renews in permits:
        spans.setdefault(code, []).append((valid_from, valid_until))
    started = [row for row in permits if row[1] >= START]
    return {
        "year": YEAR,
        "from": START.isoformat(),
        "to": cutoff.isoformat(),
        "days_total": (cutoff - START).days + 1,
        "months": _months(cutoff, payload),
        "permit_days": [
            {
                "code": centre.code,
                "name": centre.name,
                "days": days_covered(spans.get(centre.code, []), START, cutoff),
            }
            for centre in centres
        ],
        "permits_started": len(started),
        "renewals_started": sum(1 for row in started if row[3]),
        "incidents": NonConformity.objects.filter(
            is_active=True,
            source=NonConformity.SOURCE_INCIDENT,
            detected_on__gte=START,
            detected_on__lte=cutoff,
        ).count(),
    }
