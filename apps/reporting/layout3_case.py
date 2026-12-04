"""LV-473: los casos ficticios del diseño 3 («Habilitación por Centro de Costo»).

Un solo lugar que arma un payload **completo y coherente** (cumple las invariantes I1–I15)
para los tests, la calibración de alturas y el snapshot de noviembre: parte del payload
ficticio de LV-463 (`snapshots/payload_2026_11_fleet.json`: portada, plan, incidente) y le
reemplaza lo que depende de las faenas, los permisos y los drones. **No es un test**: el
nombre no empieza por `test_`, así que pytest no lo recolecta.

Datos ficticios (`CC-T1`, `RPA-T1`, `JEJ-T-002`…): nada es dato real. Corte `2026-11-30`.

- `prototype_payload()`: el caso aprobado en el prototipo (12 faenas, 13 drones, 5 permisos en
  una faena, equipo externo, una faena sin operación y un aprobado vencido sin cerrar).
- `heavy_payload()`: 20 faenas y 47 drones con mezcla de casos, para medir las alturas.
"""

import copy
import json
from datetime import date, timedelta
from pathlib import Path

BASE = Path(__file__).parent / "snapshots" / "payload_2026_11_fleet.json"
CUTOFF = date(2026, 11, 30)

INSURANCE = {"code": "insurance_expired", "since": "2026-11-20", "as_of": "built_on"}
WORKSHOP = {"code": "workshop", "since": "2026-11-02", "as_of": "cutoff"}
DAMAGED = {"code": "airframe_damaged", "since": None, "as_of": "built_on"}


def _band(days):
    return "critical" if days <= 30 else ("warning" if days <= 60 else "nominal")


def _iso(days):
    return (CUTOFF + timedelta(days=days)).isoformat()


def build(permits, drones, names, awaiting, *, outside=(), lapsed=(), external_in=None):
    """El payload completo.

    - `permits`: `(folio, faena, vence_iso, [matrículas que nombra], n_operadores)` vigentes;
    - `drones`: `(matrícula, faena, [motivos])`;
    - `names`: `{faena: nombre}` (las faenas con operación, en orden);
    - `awaiting`: `{faena: solicitudes en trámite}`;
    - `outside`: `(folio, faena, nombre, vence_iso)` de faenas sin operación con permiso vigente;
    - `lapsed`: `(folio, faena, vence_iso)` aprobados con la vigencia pasada y sin cerrar;
    - `external_in`: la faena del incidente con equipo externo no inscrito.
    """
    data = json.loads(BASE.read_text("utf-8"))
    data["meta"].update(
        layout=3,
        cutoff=CUTOFF.isoformat(),
        covers={"from": "2026-11-01", "to": "2026-11-30"},
    )
    data["changes"] = None

    rows = []
    for number, (folio, code, until, aircraft, operators) in enumerate(permits, 7000):
        days = (date.fromisoformat(until) - CUTOFF).days
        rows.append(_permit(folio, code, names[code], until, days, aircraft, operators))
        rows[-1]["dgac_number"] = str(number)
    outside_rows = []
    for number, (folio, code, name, until) in enumerate(outside, 7500):
        days = (date.fromisoformat(until) - CUTOFF).days
        row = _permit(folio, code, name, until, days, [], 1)
        row.update(dgac_number=str(number), in_operation=False, outside_reason="closed")
        rows.append(row)
        outside_rows.append(
            {
                "code": code,
                "name": name,
                "reason": "closed",
                "permits_in_force": 1,
                "permits_awaiting": 0,
                "permits_lapsed": 0,
                "next_expiry": until,
                "days_remaining": days,
                "band": _band(days),
                "folios": [folio],
            }
        )
    for index, (folio, code, until) in enumerate(lapsed, 7600):
        row = _permit(folio, code, names[code], until, None, [], 1)
        row.update(
            dgac_number=str(index),
            in_force=False,
            days_remaining=-3,
            band="critical",
        )
        rows.append(row)
    for code, count in awaiting.items():
        for index in range(count):
            rows.append(
                {
                    "folio": f"JEJ-T-9{len(rows):02d}",
                    "dgac_number": None,
                    "status": "requested",
                    "cost_centre": code,
                    "operators": [],
                    "aircraft": [],
                    "valid_from": None,
                    "valid_until": None,
                    "days_remaining": None,
                    "band": None,
                    "in_force": False,
                    "in_operation": True,
                    "cost_centre_name": names[code],
                    "outside_reason": None,
                }
            )
    data["permits"] = rows
    in_force = [p for p in rows if p["in_force"] and p["in_operation"]]

    fleet = []
    for registration, code, reasons in drones:
        own = [p for p in in_force if p["cost_centre"] == code and code]
        named = [p for p in own if registration in p["aircraft"]]
        other = [
            p
            for p in rows
            if p["in_force"]
            and p["cost_centre"] != code
            and registration in p["aircraft"]
        ]
        fleet.append(
            {
                "registration": registration,
                "cost_centre": code,
                "operational": not reasons,
                "permit": "in_force"
                if named
                else ("pending" if awaiting.get(code) else None),
                "reasons": copy.deepcopy(reasons),
                "named_in": sorted(p["folio"] for p in named),
                "named_until": max((p["valid_until"] for p in named), default=None),
                "named_elsewhere": sorted(p["folio"] for p in other),
            }
        )
    data["fleet_status"] = {"rows": fleet}

    centres = []
    for code, name in names.items():
        own = [p for p in in_force if p["cost_centre"] == code]
        mine = [r for r in fleet if r["cost_centre"] == code]
        days = min((p["days_remaining"] for p in own), default=None)
        centres.append(
            {
                "code": code,
                "name": name,
                "permits_in_force": len(own),
                "permits_awaiting": awaiting.get(code, 0),
                "permits_lapsed": sum(1 for _f, c, _u in lapsed if c == code),
                "permits_expiring_30d": sum(
                    1 for p in own if p["days_remaining"] <= 30
                ),
                "next_expiry": min((p["valid_until"] for p in own), default=None),
                "days_remaining": days,
                "band": _band(days) if days is not None else None,
                "fleet_total": len(mine),
                "fleet_covered": sum(
                    1 for r in mine if not r["reasons"] and r["named_in"]
                ),
                "fleet_covered_pending": 0,
                "fleet_uncovered": [],
                "enabled_until": max((p["valid_until"] for p in own), default=None),
                "permit_matrix": [
                    {
                        "folio": p["folio"],
                        "valid_until": p["valid_until"],
                        "aircraft": sorted(p["aircraft"]),
                        "operators_count": len(p["operators"]),
                    }
                    for p in own
                ]
                if len(own) > 1
                else [],
            }
        )
    data["cost_centres"] = centres
    data["outside_centres"] = outside_rows

    grounded = sum(1 for r in fleet if r["reasons"])
    unnamed = sum(1 for r in fleet if not r["reasons"] and not r["named_in"])
    values = {
        "cost_centres_with_operation": len(centres),
        "cost_centres_without_permit": sum(
            1 for c in centres if not c["permits_in_force"]
        ),
        "permits_in_force": len(in_force) + len(outside_rows),
        "permits_in_force_operating": len(in_force),
        "permits_in_force_outside": len(outside_rows),
        "permits_awaiting": sum(awaiting.values()),
        "permits_lapsed": len(lapsed),
        "permits_expiring_30d": sum(
            1 for p in rows if p["in_force"] and p["days_remaining"] <= 30
        ),
        "permits_expiring_60d": sum(
            1 for p in rows if p["in_force"] and p["days_remaining"] <= 60
        ),
        "permits_expiring_30d_operating": sum(
            1 for p in in_force if p["days_remaining"] <= 30
        ),
        "permits_expiring_60d_operating": sum(
            1 for p in in_force if p["days_remaining"] <= 60
        ),
        "fleet_total": len(fleet),
        "fleet_flyable": len(fleet) - grounded,
        "aircraft_total": len(fleet),
        "aircraft_not_operational": grounded,
        "aircraft_without_permit": unnamed,
    }
    for key, value in values.items():
        data["kpis"][key]["value"] = value
        data["kpis"][key]["cutoff"] = CUTOFF.isoformat()

    one_person = []
    for code in names:
        union = set()
        for p in in_force:
            if p["cost_centre"] == code:
                union |= set(p["operators"])
        if len(union) == 1:
            one_person.append(code)
    data["concentration"] = {
        "permits_in_force": len(in_force) + len(outside_rows),
        "permits_with_one_operator": sum(
            1 for p in rows if p["in_force"] and len(p["operators"]) == 1
        ),
        "cost_centres_on_one_person": one_person,
        "permits_in_force_operating": len(in_force),
        "permits_with_one_operator_operating": sum(
            1 for p in in_force if len(p["operators"]) == 1
        ),
        "cost_centres_on_one_person_operating": one_person,
    }

    where = external_in or next(iter(names))
    for incident in data["incident_log"]["rows"]:
        incident["cost_centre"] = where
    for late in data["incident_log"]["late"]:
        late["cost_centre"] = where
    return data


def with_notes(data, notes):
    """LV-474: pone la nota de faena (`{código: texto crudo}`) como la deja el builder
    (`fleet_sheet.site_note`: una línea, sin «Registro del …:», recortada)."""
    from apps.reporting.fleet_sheet import site_note

    for centre in data["cost_centres"]:
        if centre["code"] in notes and site_note(notes[centre["code"]]):
            centre["note"] = site_note(notes[centre["code"]])
    return data


def with_previous_month(data, *, figures=True, heavy=False):
    """LV-474: le pone al payload la comparación con octubre (`payload["changes"]`), como la
    congela `builder.collect_changes`. `figures=False` simula un informe anterior que no es
    del diseño 3 (`previous_figures` es `None`: la hoja no compara cifras). `heavy` llena
    cada línea de «Qué cambió» con el máximo de nombres (el peor caso de altura)."""
    many = [f"JEJ-T-{n:03d}" for n in range(40, 49)]
    sites = [f"CC-T{n}" for n in range(1, 8)]
    pairs = (
        (many[:5], many[5:], many[:4], many[4:8], sites[:4], sites[4:])
        if heavy
        else ([many[0]], [many[1]], [many[2]], [], ["CC-T3"], ["CC-T7"])
    )
    entered, left, wait_in, wait_out, without_in, without_out = pairs
    data["changes"] = {
        "against": {
            "period": "2026-10",
            "revision": 0,
            "cutoff": "2026-10-31",
            "layout": 3 if figures else 2,
        },
        "in_force": {"added": entered, "removed": left},
        "awaiting": {"added": wait_in, "removed": wait_out},
        "without_permit": {"added": without_in, "removed": without_out},
        "kpis": {
            "permits_in_force": {"before": 15, "after": 14},
            "permits_awaiting": {"before": 3, "after": 2},
            "cost_centres_without_permit": {"before": 4, "after": 6},
        },
        "previous_figures": {
            "flying": 7,
            "sites": 12,
            "can_operate": 8,
            "drones": 13,
            "expiring_30": 2,
            "incidents": 0,
        }
        if figures
        else None,
    }
    return data


def _permit(folio, code, name, until, days, aircraft, operators):
    return {
        "folio": folio,
        "dgac_number": None,
        "status": "approved",
        "cost_centre": code,
        "operators": [f"Operador {n + 1}" for n in range(operators)],
        "aircraft": list(aircraft),
        "valid_from": _iso(-60),
        "valid_until": until,
        "days_remaining": days,
        "band": _band(days) if days is not None else None,
        "in_force": True,
        "in_operation": True,
        "cost_centre_name": name,
        "outside_reason": None,
    }


# -- el caso del prototipo --------------------------------------------------------------

PROTOTYPE_NAMES = {
    "CC-T1": "Faena Ficticia Uno",
    "CC-T2": "Faena Norte",
    "CC-T3": "Faena Sur",
    "CC-T4": "Faena Pique",
    "CC-T5": "Faena Puerto",
    "CC-T6": "Faena Valle",
    "CC-T7": "Faena Costa",
    "CC-T8": "Faena Altiplano",
    "CC-T9": "Faena Este",
    "CC-T10": "Faena Oeste",
    "CC-T11": "Faena Centro",
    "CC-T12": "Faena Cumbre",
}
PROTOTYPE_PERMITS = [
    ("JEJ-T-002", "CC-T2", "2027-02-25", ["RPA-T1"], 2),
    ("JEJ-T-003", "CC-T3", "2026-12-23", ["RPA-T2"], 1),
    ("JEJ-T-004", "CC-T4", "2027-01-10", ["RPA-T3", "RPA-T5"], 3),
    ("JEJ-T-012", "CC-T5", "2026-12-05", ["RPA-T6", "RPA-T7"], 2),
    ("JEJ-T-013", "CC-T5", "2027-02-20", ["RPA-T6"], 3),
    ("JEJ-T-014", "CC-T5", "2027-02-20", ["RPA-T7"], 1),
    ("JEJ-T-015", "CC-T5", "2027-01-20", ["RPA-T7"], 2),
    ("JEJ-T-016", "CC-T5", "2027-01-14", ["RPA-T6"], 2),
    ("JEJ-T-006", "CC-T6", "2027-01-15", ["RPA-T8"], 2),
    ("JEJ-T-007", "CC-T7", "2027-01-22", ["RPA-T9"], 3),
    ("JEJ-T-009", "CC-T9", "2027-01-28", ["RPA-T11"], 2),
    ("JEJ-T-021", "CC-T12", "2026-12-20", ["RPA-T13"], 1),
]
PROTOTYPE_DRONES = [
    ("RPA-T1", "CC-T2", []),
    ("RPA-T2", "CC-T3", [WORKSHOP]),
    ("RPA-T3", "CC-T4", [INSURANCE]),
    ("RPA-T4", "CC-T4", []),
    ("RPA-T5", "CC-T4", []),
    ("RPA-T6", "CC-T5", []),
    ("RPA-T7", "CC-T5", []),
    ("RPA-T8", "CC-T6", []),
    ("RPA-T9", "CC-T7", []),
    ("RPA-T10", "CC-T8", []),
    ("RPA-T11", "CC-T9", [DAMAGED]),
    ("RPA-T12", "CC-T10", []),
    ("RPA-T13", "CC-T12", []),
]


def prototype_payload(*, extras=True):
    """El caso del prototipo: 12 faenas, 13 drones. Hoy (corte 30-11-2026): 6 de 12 faenas
    pueden volar. `extras` suma una faena sin operación con permiso vigente y un aprobado
    vencido sin cerrar (los bloques de la sección 3)."""
    return build(
        PROTOTYPE_PERMITS,
        PROTOTYPE_DRONES,
        PROTOTYPE_NAMES,
        {"CC-T1": 1, "CC-T8": 1},
        outside=[("JEJ-T-030", "CC-T90", "Faena Cerrada", "2026-12-28")]
        if extras
        else (),
        lapsed=[("JEJ-T-031", "CC-T6", "2026-11-27")] if extras else (),
        external_in="CC-T4",
    )


def heavy_payload():
    """20 faenas y 47 drones, mezcla de casos (para medir alturas)."""
    names, permits, drones, awaiting = {}, [], [], {}
    sizes = [1, 2, 3, 4, 5, 6, 1, 2, 3, 2, 3, 4, 2, 1, 3, 2, 0, 0, 2, 1]
    folio, n = 100, 0
    for i, size in enumerate(sizes, start=1):
        code = f"CC-T{i}"
        names[code] = f"Faena ficticia {i}"
        regs = []
        for j in range(size):
            n += 1
            regs.append(f"RPA-T{n}")
            reasons = []
            if (i + j) % 7 == 0:
                reasons = [INSURANCE]
            elif (i + j) % 11 == 0:
                reasons = [WORKSHOP]
            drones.append((regs[-1], code, reasons))
        if i % 6 == 0:
            awaiting[code] = 1
            continue
        if i in (17, 13):
            continue
        count = 1 + (i % 3 == 0) * 2
        for p in range(count):
            folio += 1
            keep = max(1, len(regs) - (i % 4 == 0))
            named = [
                r
                for k, r in enumerate(regs)
                if (k + p) % (count + 1) != count or count == 1
            ][:keep]
            day = 3 + (i * 9 + p * 23) % 85
            permits.append((f"JEJ-T-{folio}", code, _iso(day), named, 1 + (i + p) % 3))
    return build(permits, drones, names, awaiting, external_in="CC-T4")
