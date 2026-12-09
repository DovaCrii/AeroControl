"""LV-472 (PR2): la lógica pura de «Habilitación por Centro de Costo».

`habilitation_rows` y `action_rows` leen el payload y nunca la base: cada veredicto, cada
estado de dron y cada tipo de acción tiene su caso, más el borde de una faena sin drones,
con 2 permisos, con drones nombrados en otra faena, con equipo externo y un payload
pesado (20 faenas, 47 drones). Datos ficticios (CC-T*, RPA-T*, JEJ-T-*); corte 30-11-2026.
"""

import json
from datetime import date

import pytest

from apps.reporting import fleet_sheet
from apps.reporting.fleet_sheet import (
    ROLE_CONTRACT,
    ROLE_MAINTENANCE,
    action_rows,
    can_fly_verdict,
    habilitation_rows,
    urgency_of,
)

# -- El payload de papel (sin base de datos) --------------------------------------

PERMITS = [
    # folio, faena, vence, matrículas que nombra, operadores nombrados
    ("JEJ-T-001", "CC-T1", "2027-03-15", ["RPA-T1", "RPA-T2"], 2),
    ("JEJ-T-002", "CC-T2", "2026-12-20", ["RPA-T3", "RPA-T5"], 1),
    ("JEJ-T-003", "CC-T3", "2027-01-31", ["RPA-T4", "RPA-T6"], 3),
    ("JEJ-T-006", "CC-T6", "2027-02-10", [], 1),
    ("JEJ-T-007", "CC-T7", "2026-12-05", ["RPA-T9", "RPA-T10"], 2),
    ("JEJ-T-008", "CC-T7", "2027-02-20", ["RPA-T9"], 1),
]
DAMAGE = [
    {"code": "airframe_damaged", "since": None, "as_of": "built_on"},
]
DRONES = [
    # matrícula, faena, motivos
    ("RPA-T1", "CC-T1", []),
    ("RPA-T2", "CC-T1", []),
    ("RPA-T3", "CC-T2", []),
    (
        "RPA-T4",
        "CC-T2",
        [],
    ),  # operativo; lo nombra el permiso de CC-T3, no el de su faena
    (
        "RPA-T5",
        "CC-T2",
        [
            {"code": "insurance_expired", "since": "2026-11-20", "as_of": "built_on"},
            {"code": "workshop", "since": "2026-11-02", "as_of": "cutoff"},
        ],
    ),
    (
        "RPA-T6",
        "CC-T3",
        [{"code": "workshop", "since": "2026-11-02", "as_of": "cutoff"}],
    ),
    ("RPA-T8", "CC-T4", []),  # su faena sólo tiene una solicitud en trámite
    ("RPA-T9", "CC-T7", []),
    ("RPA-T10", "CC-T7", []),
    ("RPA-T11", "CC-T7", DAMAGE),
    ("RPA-T99", None, []),  # operativo, sin faena
]
SITES = {
    "CC-T1": "Faena Uno",
    "CC-T2": "Faena Dos",
    "CC-T3": "Faena Tres",
    "CC-T4": "Faena Cuatro",
    "CC-T5": "Faena Cinco",
    "CC-T6": "Faena Seis",
    "CC-T7": "Faena Siete",
}
AWAITING = {"CC-T4": 1}
PENDING = {"RPA-T8"}


def make_payload(
    permits=PERMITS, drones=DRONES, sites=SITES, awaiting=AWAITING, pending=PENDING
):
    """El payload nuevo que el builder armaría, escrito a mano (sin base de datos)."""
    permit_rows = [
        {
            "folio": folio,
            "status": "approved",
            "in_force": True,
            "cost_centre": code,
            "valid_until": until,
            "aircraft": list(aircraft),
            "operators": [f"Persona {n}" for n in range(count)],
        }
        for folio, code, until, aircraft, count in permits
    ]
    rows = []
    for registration, code, reasons in drones:
        own = [p for p in permit_rows if p["cost_centre"] == code and code]
        named = [p for p in own if registration in p["aircraft"]]
        other = [
            p
            for p in permit_rows
            if p["cost_centre"] != code and registration in p["aircraft"]
        ]
        rows.append(
            {
                "registration": registration,
                "cost_centre": code,
                "operational": not reasons,
                "permit": "in_force"
                if named
                else ("pending" if registration in pending else None),
                "reasons": reasons,
                "named_in": sorted(p["folio"] for p in named),
                "named_until": max((p["valid_until"] for p in named), default=None),
                "named_elsewhere": sorted(p["folio"] for p in other),
            }
        )
    centres = []
    for code, name in sites.items():
        own = [p for p in permit_rows if p["cost_centre"] == code]
        fleet = [r for r in rows if r["cost_centre"] == code]
        expiries = [p["valid_until"] for p in own]
        centres.append(
            {
                "code": code,
                "name": name,
                "permits_in_force": len(own),
                "permits_awaiting": awaiting.get(code, 0),
                "next_expiry": min(expiries) if expiries else None,
                "enabled_until": max(expiries) if expiries else None,
                "days_remaining": None,
                "permit_matrix": [
                    {
                        "folio": p["folio"],
                        "valid_until": p["valid_until"],
                        "aircraft": p["aircraft"],
                        "operators_count": len(p["operators"]),
                    }
                    for p in own
                ]
                if len(own) > 1
                else [],
                "fleet_total": len(fleet),
                "fleet_covered": sum(
                    1 for r in fleet if not r["reasons"] and r["named_in"]
                ),
            }
        )
    return {
        "meta": {"layout": 3, "cutoff": "2026-11-30"},
        "cost_centres": centres,
        "outside_centres": [],
        "permits": permit_rows,
        "fleet_status": {"rows": rows},
        "incident_log": {
            "rows": [
                {
                    "cost_centre": "CC-T2",
                    "aircraft": "not_registered",
                    "aircraft_external": "Dron prestado",
                }
            ],
            "late": [],
        },
    }


@pytest.fixture
def payload():
    return make_payload()


def site(payload, code):
    return next(r for r in habilitation_rows(payload) if r["code"] == code)


def drone(payload, code, registration):
    return next(
        d for d in site(payload, code)["drones"] if d["registration"] == registration
    )


class TestVerdicts:
    @pytest.mark.parametrize(
        ("total", "can", "permits", "expected"),
        [
            (3, 3, 1, "operates"),
            (3, 1, 2, "partial"),
            (3, 0, 1, "blocked"),
            (0, 0, 1, "no_drones"),
            (3, 3, 0, "no_permit"),
            (0, 0, 0, "no_permit"),
        ],
    )
    def test_can_fly_verdict(self, total, can, permits, expected):
        assert can_fly_verdict(total, can, permits) == expected

    def test_every_verdict_appears_in_the_sheet(self, payload):
        verdicts = {r["code"]: r["verdict"] for r in habilitation_rows(payload)}

        assert verdicts == {
            "CC-T1": "operates",
            "CC-T2": "partial",
            "CC-T3": "blocked",
            "CC-T4": "no_permit",
            "CC-T5": "no_permit",
            "CC-T6": "no_drones",
            "CC-T7": "partial",  # RPA-T11 está dañado
        }

    def test_symbol_word_and_detail_say_it_without_color(self, payload):
        def say(code):
            row = site(payload, code)
            return row["symbol"], row["word"], row["detail"]

        assert say("CC-T1") == ("●", "Opera", "2 de 2 drones")
        assert say("CC-T2") == ("▲", "Opera", "1 de 3 drones")
        assert say("CC-T3") == ("✕", "No opera", "0 de 1 dron")
        assert say("CC-T6") == ("✕", "No opera", "sin drones")
        assert say("CC-T5") == ("✕", "No opera", "sin permiso")
        # una solicitud en trámite no habilita, pero no es lo mismo que no haber pedido
        assert say("CC-T4") == ("○", "No opera", "permiso en trámite")

    def test_a_single_drone_is_singular(self):
        data = make_payload(
            permits=[PERMITS[0]],
            drones=[("RPA-T1", "CC-T1", [])],
            sites={"CC-T1": "Uno"},
            awaiting={},
            pending=set(),
        )

        assert site(data, "CC-T1")["detail"] == "1 de 1 dron"

    def test_the_approved_order_cross_then_circle_then_triangle_then_dot_then_code(
        self, payload
    ):
        # LV-474: ✕ → ○ → ▲ → ●, y dentro de cada grupo el código en orden natural.
        rows = habilitation_rows(payload)
        rank = {"✕": 0, "○": 1, "▲": 2, "●": 3}
        keys = [
            (rank[r["symbol"]], [int(n) for n in r["code"].split("-T")[1:]])
            for r in rows
        ]

        assert keys == sorted(keys)
        assert [r["symbol"] for r in rows].count("✕") >= 1

    def test_natural_code_order_puts_t2_before_t10(self):
        from apps.reporting.fleet_sheet import _natural

        assert sorted(["CC-T10", "CC-T2", "CC-T1"], key=_natural) == [
            "CC-T1",
            "CC-T2",
            "CC-T10",
        ]

    def test_one_row_per_operating_site_only(self, payload):
        payload["outside_centres"] = [{"code": "CC-T9", "name": "Sin operación"}]

        codes = [r["code"] for r in habilitation_rows(payload)]

        assert sorted(codes) == sorted(SITES)  # la faena sin operación no entra


class TestDatesAndUrgency:
    def test_enabled_until_is_the_latest_and_the_first_expiry_the_earliest(
        self, payload
    ):
        row = site(payload, "CC-T7")

        assert row["enabled_until"] == "2027-02-20"
        assert row["first_expiry"] == "2026-12-05"
        assert row["multiple_permits"] is True
        assert row["days_left"] == 82  # 30-11-2026 -> 20-02-2027
        assert row["first_days_left"] == 5
        assert row["urgency"] == "ok"  # el estado de la faena es el máximo
        assert row["first_urgency"] == "renew_now"  # la urgencia de renovar, el mínimo

    @pytest.mark.parametrize(
        ("days", "expected"),
        [
            (-3, "renew_now"),
            (0, "renew_now"),
            (30, "renew_now"),
            (31, "soon"),
            (60, "soon"),
            (61, "ok"),
            (None, None),
        ],
    )
    def test_urgency_bands(self, days, expected):
        assert urgency_of(days) == expected

    def test_a_site_without_a_permit_has_no_date_and_no_urgency(self, payload):
        row = site(payload, "CC-T5")

        assert (row["enabled_until"], row["days_left"], row["urgency"]) == (
            None,
            None,
            None,
        )
        assert row["permits_in_force"] == 0


class TestDrones:
    def test_the_four_states(self, payload):
        assert drone(payload, "CC-T2", "RPA-T3")["state"] == "can_operate"
        assert drone(payload, "CC-T2", "RPA-T4")["state"] == "no_permit"
        assert drone(payload, "CC-T2", "RPA-T5")["state"] == "grounded"
        external = [
            d for d in site(payload, "CC-T2")["drones"] if d["state"] == "external"
        ]
        assert [(d["registration"], d["reason"]) for d in external] == [
            (None, "prestado · no inscrito")
        ]

    def test_the_external_equipment_is_not_counted_as_a_fleet_drone(self, payload):
        row = site(payload, "CC-T2")

        assert row["drones_total"] == 3  # RPA-T3, T4, T5; el prestado no cuenta
        assert len(row["drones"]) == 4

    def test_grounded_drones_come_first_and_external_last(self, payload):
        states = [d["state"] for d in site(payload, "CC-T2")["drones"]]

        assert states == ["grounded", "no_permit", "can_operate", "external"]

    def test_a_grounded_drone_says_the_first_reason_how_many_more_and_since_when(
        self, payload
    ):
        pill = drone(payload, "CC-T2", "RPA-T5")

        assert pill["reason"] == "seguro vencido"
        assert pill["extra"] == 1
        assert pill["since"] == "20-11-2026"
        assert pill["dagger"] is True  # el estado es el de la fecha de emisión

    def test_a_drone_without_history_has_no_date_and_keeps_the_dagger(self, payload):
        pill = drone(payload, "CC-T7", "RPA-T11")

        assert pill["reason"] == "dañado"
        assert (pill["since"], pill["dagger"]) == (None, True)

    def test_a_drone_named_in_another_sites_permit_says_which(self, payload):
        pill = drone(payload, "CC-T2", "RPA-T4")

        assert pill["state"] == "no_permit"
        assert pill["named_elsewhere_in"] == ["CC-T3"]
        assert pill["reason"] == "sin permiso vigente que lo nombre"

    def test_a_pending_permit_does_not_let_it_operate_but_is_said(self, payload):
        pill = drone(payload, "CC-T4", "RPA-T8")

        assert pill["state"] == "no_permit"
        assert pill["reason"].endswith("(en trámite)")

    def test_named_until_reaches_the_pill_to_say_a_shorter_cover(self, payload):
        # RPA-T10 sólo lo nombra el permiso que vence antes que el de la faena
        pill = drone(payload, "CC-T7", "RPA-T10")

        assert pill["state"] == "can_operate"
        assert pill["named_until"] == "2026-12-05"
        assert site(payload, "CC-T7")["enabled_until"] == "2027-02-20"

    def test_a_site_without_drones_has_an_empty_list(self, payload):
        row = site(payload, "CC-T6")

        assert row["drones"] == []
        assert (row["drones_total"], row["can_operate_count"]) == (0, 0)


class TestActions:
    def by_kind(self, payload):
        out = {}
        for row in action_rows(payload):
            out.setdefault(row["kind"], []).append(row)
        return out

    def test_the_three_kinds_come_in_that_order(self, payload):
        kinds = [r["kind"] for r in action_rows(payload)]

        # LV-477: CC-T6 tiene permiso vigente y ningún dron: su fila es `site_no_drones`.
        assert kinds == (
            ["site_no_permit", "site_no_drones", "site_no_permit"]
            + ["grounded"] * 3
            + ["drone_no_permit"] * 3
        )

    def test_a_site_without_a_permit(self, payload):
        none, awaiting = (
            next(
                r
                for r in action_rows(payload)
                if r["cost_centre"] == code and not r["registration"]
            )
            for code in ("CC-T5", "CC-T4")
        )

        assert (none["symbol"], none["issue"], none["action"]) == (
            "✕",
            "Sin permiso de vuelo vigente",
            "Tramitar permiso",
        )
        assert none["owner_role"] == ROLE_CONTRACT
        assert awaiting["symbol"] == "○"
        assert awaiting["issue"].endswith("solicitud en trámite ante la DGAC")
        assert awaiting["action"] == "Seguimiento de la solicitud en SIGO"

    def test_an_expired_insurance_goes_to_the_contract_administrator(self, payload):
        data = make_payload(
            drones=[
                (
                    "RPA-T1",
                    "CC-T1",
                    [
                        {
                            "code": "insurance_expired",
                            "since": "2026-11-20",
                            "as_of": "cutoff",
                        }
                    ],
                )
            ],
            permits=[PERMITS[0]],
            sites={"CC-T1": "Uno"},
            awaiting={},
            pending=set(),
        )

        (row,) = [r for r in action_rows(data) if r["registration"] == "RPA-T1"]

        assert (row["symbol"], row["issue"], row["action"], row["owner_role"]) == (
            "✕",
            "Seguro JAC vencido",
            "Renovar póliza JAC",
            ROLE_CONTRACT,
        )
        assert (row["since"], row["dagger"]) == ("20-11-2026", False)

    @pytest.mark.parametrize(
        ("code", "issue", "action"),
        [
            ("workshop", "En servicio técnico", "Terminar el servicio técnico"),
            ("airframe_damaged", "Dañado", "Reparar o dar de baja"),
            (
                "airframe_maintenance",
                "Fuera de servicio: en mantención",
                "Cerrar la mantención",
            ),
        ],
    )
    def test_workshop_or_damage_goes_to_maintenance(self, code, issue, action):
        data = make_payload(
            drones=[
                (
                    "RPA-T1",
                    "CC-T1",
                    [{"code": code, "since": "2026-11-02", "as_of": "cutoff"}],
                )
            ],
            permits=[PERMITS[0]],
            sites={"CC-T1": "Uno"},
            awaiting={},
            pending=set(),
        )

        (row,) = [r for r in action_rows(data) if r["registration"] == "RPA-T1"]

        assert (row["issue"], row["action"], row["owner_role"]) == (
            issue,
            action,
            ROLE_MAINTENANCE,
        )

    def test_two_reasons_make_one_row_with_both_roles(self, payload):
        rows = [r for r in action_rows(payload) if r["registration"] == "RPA-T5"]

        assert len(rows) == 1
        assert rows[0]["issue"] == "Seguro JAC vencido + En servicio técnico"
        assert rows[0]["action"] == "Renovar póliza JAC · Terminar el servicio técnico"
        assert rows[0]["owner_role"] == f"{ROLE_CONTRACT} / {ROLE_MAINTENANCE}"

    def test_an_operational_drone_without_a_permit_naming_it(self, payload):
        rows = {r["registration"]: r for r in self.by_kind(payload)["drone_no_permit"]}

        # la faena SÍ tiene permiso: hay que nombrarlo en la renovación
        named = rows["RPA-T4"]
        assert named["symbol"] == "▲"
        assert named["action"] == "Nombrarlo en la renovación"
        assert named["owner_role"] == ROLE_CONTRACT
        # y la causa dice dónde SÍ está nombrado
        assert named["issue"] == (
            "Operativo, sin permiso vigente que lo nombre; "
            "nombrado en el permiso de CC-T3"
        )
        # la faena no tiene permiso: hay que tramitarlo
        pending = rows["RPA-T8"]
        assert pending["action"] == "Tramitar permiso"
        assert pending["issue"].endswith("(en trámite)")

    def test_a_drone_without_a_site_has_its_own_row(self, payload):
        rows = [r for r in action_rows(payload) if r["registration"] == "RPA-T99"]

        assert len(rows) == 1
        assert rows[0]["cost_centre"] is None
        assert rows[0]["action"] == "Asignarlo a una faena con permiso"

    def test_the_owner_is_always_a_role_never_a_person(self, payload):
        roles = {r["owner_role"] for r in action_rows(payload)}

        assert roles == {
            ROLE_CONTRACT,
            ROLE_MAINTENANCE,
            f"{ROLE_CONTRACT} / {ROLE_MAINTENANCE}",
        }
        assert "Persona" not in json.dumps(action_rows(payload), ensure_ascii=False)

    def test_the_texts_are_neutral_spanish_without_voseo(self, payload):
        text = json.dumps(
            action_rows(payload) + habilitation_rows(payload), ensure_ascii=False
        )

        for voseo in ("podés", "tenés", "revisá", "nombrá", "renová"):
            assert voseo not in text

    def test_every_drone_that_cannot_operate_appears_exactly_once(self, payload):
        counts = {}
        for row in action_rows(payload):
            if row["registration"]:
                counts[row["registration"]] = counts.get(row["registration"], 0) + 1
        wanted = {
            r["registration"]
            for r in payload["fleet_status"]["rows"]
            if r["reasons"] or r["permit"] != "in_force"
        }

        assert set(counts) == wanted
        assert set(counts.values()) == {1}

    def test_a_clean_fleet_has_no_actions(self):
        data = make_payload(
            permits=[PERMITS[0]],
            drones=[("RPA-T1", "CC-T1", []), ("RPA-T2", "CC-T1", [])],
            sites={"CC-T1": "Uno"},
            awaiting={},
            pending=set(),
        )

        assert action_rows(data) == []


# -- El payload pesado -----------------------------------------------------------------


def heavy_payload():
    """20 faenas y 47 drones, con la mezcla de casos del prototipo."""
    sizes = [1, 2, 3, 4, 5, 6, 1, 2, 3, 2, 3, 4, 2, 1, 3, 2, 0, 0, 2, 1]
    permits, drones, sites, awaiting = [], [], {}, {}
    n = folio = 0
    for index, size in enumerate(sizes, start=1):
        code = f"CC-T{index}"
        sites[code] = f"Faena ficticia {index}"
        regs = []
        for position in range(size):
            n += 1
            regs.append(f"RPA-T{n}")
            reasons = []
            if (index + position) % 7 == 0:
                reasons = [
                    {
                        "code": "insurance_expired",
                        "since": "2026-11-10",
                        "as_of": "cutoff",
                    }
                ]
            elif (index + position) % 11 == 0:
                reasons = [
                    {"code": "workshop", "since": "2026-11-10", "as_of": "cutoff"}
                ]
            drones.append((regs[-1], code, reasons))
        if index % 6 == 0:
            awaiting[code] = 1
            continue
        if index in (13, 17):
            continue
        count = 1 + (index % 3 == 0) * 2
        for p in range(count):
            folio += 1
            named = [
                r
                for i, r in enumerate(regs)
                if (i + p) % (count + 1) != count or count == 1
            ]
            until = date.fromordinal(
                date(2026, 11, 30).toordinal() + 3 + (index * 9 + p * 23) % 85
            )
            permits.append(
                (
                    f"JEJ-T-{100 + folio}",
                    code,
                    until.isoformat(),
                    named,
                    1 + (index + p) % 3,
                )
            )
    return make_payload(permits, drones, sites, awaiting, set())


class TestHeavyPayload:
    def test_twenty_sites_and_forty_seven_drones(self):
        data = heavy_payload()

        assert len(data["cost_centres"]) == 20
        assert len(data["fleet_status"]["rows"]) == 47
        sites = habilitation_rows(data)
        assert len(sites) == 20
        assert sum(r["drones_total"] for r in sites) == 47

    def test_each_drone_is_on_one_site_row_and_the_counts_add_up(self):
        data = heavy_payload()
        sites = habilitation_rows(data)

        listed = [
            d["registration"] for r in sites for d in r["drones"] if d["registration"]
        ]
        assert sorted(listed) == sorted(
            r["registration"] for r in data["fleet_status"]["rows"]
        )
        assert sum(r["can_operate_count"] for r in sites) == sum(
            1 for r in data["fleet_status"]["rows"] if fleet_sheet.can_operate_row(r)
        )

    def test_the_action_list_covers_exactly(self):
        data = heavy_payload()
        rows = action_rows(data)
        no_permit_sites = [
            c["code"] for c in data["cost_centres"] if not c["permits_in_force"]
        ]

        assert sorted(
            r["cost_centre"] for r in rows if not r["registration"]
        ) == sorted(no_permit_sites)
        drones = [r["registration"] for r in rows if r["registration"]]
        assert len(drones) == len(set(drones))
        assert set(drones) == {
            r["registration"]
            for r in data["fleet_status"]["rows"]
            if not fleet_sheet.can_operate_row(r)
        }

    def test_it_sorts_the_sites_that_cannot_fly_first(self):
        sites = habilitation_rows(heavy_payload())
        flies = [r["verdict"] in ("operates", "partial") for r in sites]

        assert flies == sorted(flies)  # False..False, True..True
