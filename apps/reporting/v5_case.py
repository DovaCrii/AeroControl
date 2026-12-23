"""Diseño 5: el caso ficticio de diciembre, para las pruebas, el snapshot y el PDF de muestra.

Parte de `layout3_case` (CC-T*, RPA-T*, JEJ-T-*, corte 31-12-2026) y le agrega lo que el builder
escribe desde el diseño 5, **calculado con las mismas funciones** (`recommendations`), no a mano.
No es un test: pytest no lo recolecta.
"""

import copy
from datetime import date

from apps.reporting import layout3_case, named_drones, recommendations
from apps.reporting.year_close import series_values

CUTOFF = date(2026, 12, 31)
NAMES = [f"Faena ficticia {n}" for n in range(1, 13)]


def _shift(value):
    """Las fechas del caso de noviembre, un mes después."""
    day = date.fromisoformat(value)
    return date.fromordinal(day.toordinal() + 31).isoformat()


def payload(*, heavy=False):
    data = layout3_case.heavy_payload() if heavy else layout3_case.prototype_payload()
    data["meta"].update(
        layout=5,
        period="2026-12",
        code="JEJ-GTE-CT-INF-RPA-2026-12",
        cutoff=CUTOFF.isoformat(),
        built_on="2027-01-04",
        covers={"from": "2026-12-01", "to": "2026-12-31"},
    )
    for row in data["permits"]:
        for key in ("valid_from", "valid_until"):
            if row.get(key):
                row[key] = _shift(row[key])
    for row in data["fleet_status"]["rows"]:
        if row.get("named_until"):
            row["named_until"] = _shift(row["named_until"])
    for centre in data["cost_centres"]:
        for key in ("next_expiry", "enabled_until"):
            if centre.get(key):
                centre[key] = _shift(centre[key])
        for item in centre.get("permit_matrix") or []:
            item["valid_until"] = _shift(item["valid_until"])
    for row in data["outside_centres"]:
        if row.get("next_expiry"):
            row["next_expiry"] = _shift(row["next_expiry"])
    for incident in data["incident_log"]["rows"]:
        incident["detected_on"] = "2026-12-12"
        incident["deadlines"]["report_24h"].update(
            due="2026-12-13", done_on="2026-12-15"
        )
        for key, deadline in incident["deadlines"].items():
            if key != "report_24h" and deadline and deadline.get("due"):
                deadline["due"] = "2026-12-17"
    for phase in data["plan"]["phases"]:
        phase["state"] = "current" if phase["number"] == 3 else "done"
    linked = {}
    for row in data["fleet_status"]["rows"]:
        linked[row["cost_centre"]] = linked.get(row["cost_centre"], 0) + 1
    linked["CC-T90"] = 2
    data["linked_drones"] = linked
    registrations = {}
    for row in data["fleet_status"]["rows"]:
        registrations.setdefault(row["cost_centre"], []).append(row["registration"])
    # CC-T90 no tiene operación: sus drones no entran en la flota que evalúa el informe.
    registrations["CC-T90"] = ["RPA-T92", "RPA-T93"]
    # Una solicitud en trámite nombra los drones que la flota da por «en trámite».
    for permit in data["permits"]:
        if permit.get("status") == "requested":
            permit["aircraft"] = sorted(
                row["registration"]
                for row in data["fleet_status"]["rows"]
                if row["permit"] == "pending"
                and row["cost_centre"] == permit["cost_centre"]
            )
    data["site_drones"] = named_drones.collect(data, registrations)

    previous = copy.deepcopy(data)
    previous["meta"].update(layout=3, period="2026-11", cutoff="2026-11-30")
    data["recommendations"] = recommendations.recommendations(
        data, previous, ["kpis.incidents_with_injuries"]
    )
    data["commitments"] = recommendations.commitments(data, previous, "2026-11")
    data["year_close"] = year_close(data)
    return data


def year_close(data):
    """El cierre del año ficticio: agosto a noviembre con cifras inventadas y septiembre sin
    informe aprobado; diciembre es el propio payload."""
    base = series_values(data)
    months = []
    for month, delta in ((8, 3), (9, None), (10, 1), (11, 2)):
        months.append(
            {
                "period": f"2026-{month:02d}",
                "source": "missing" if delta is None else "approved",
                "revision": None if delta is None else 0,
                "values": {}
                if delta is None
                else {
                    key: None if value is None else value + delta
                    for key, value in base.items()
                },
            }
        )
    months.append(
        {"period": "2026-12", "source": "this_report", "revision": None, "values": base}
    )
    return {
        "year": 2026,
        "from": "2026-08-01",
        "to": CUTOFF.isoformat(),
        "days_total": 153,
        "months": months,
        "permit_days": [
            {"code": c["code"], "name": c["name"], "days": (i * 37) % 154}
            for i, c in enumerate(data["cost_centres"])
        ],
        "permits_started": 11,
        "renewals_started": 4,
        "incidents": 2,
    }
