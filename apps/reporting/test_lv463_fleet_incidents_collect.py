"""LV-463 (B3): la recolección de la flota al corte y del registro de incidentes.

El informe de noviembre se arma el 01-12 con corte 30-11. Lo que se afirma:

1. **Todo al corte**: una aeronave, un permiso o una mantención del 02-12 no mueven una
   cifra de noviembre; el incidente, en cambio, cuenta por la fecha del hecho aunque se
   cargue en diciembre.
2. **Sin dato es Pendiente (`None`), nunca 0**, y lo que la app no guarda con historial
   lleva `as_of="built_on"` («†»).
3. Los invariantes I11 e I12 cuadran el payload nuevo y **no juzgan** al congelado.
4. Los payloads congelados no traen ninguna llave nueva y se dibujan como se emitieron.

Fechas fijas (la fecha es andamio, LV-223) y datos ficticios: CC8xx, RPA-T…, «Persona».
"""

import json
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import translation

from apps.compliance.models import DocumentType, NonConformity
from apps.core.testing import pin_now
from apps.maintenance.models import MaintenanceProgram, MaintenanceRecord
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter, Operator
from apps.reporting import checks, compare, fleet as fleet_module, invariants
from apps.reporting.builder import build
from apps.reporting.manual_case import (
    CUTOFF,
    PERIOD,
    aircraft as make_aircraft,
    at,
    born,
    document,
    operator as make_operator,
)
from apps.reporting.models import ReportRun

SNAPSHOTS = Path(__file__).parent / "snapshots"
BUILT = datetime(2026, 12, 1, 15, 0, tzinfo=dt_timezone.utc)
FAR = date(2027, 6, 30)


@pytest.fixture(autouse=True)
def december(monkeypatch):
    """Hoy es el 01-12: el informe de noviembre se arma un día después de su corte."""
    pin_now(monkeypatch, BUILT)
    with translation.override("en"):
        yield


@pytest.fixture
def site(db):
    return CostCenter.objects.create(
        code="CC801", name="Faena ficticia", operates_flights=True
    )


@pytest.fixture
def reg_type(db):
    return DocumentType.objects.get_or_create(
        code="aircraft-registration",
        defaults={"name": "Registration", "requires_expiry": False},
    )[0]


def _drone(site, n, reg_type=None, **fields):
    """Una aeronave de noviembre con seguro vigente y, si se pide, su certificado."""
    item = make_aircraft(f"RPA-T{n}", site)
    Aircraft.objects.filter(pk=item.pk).update(insurance_expiry=FAR, **fields)
    item.refresh_from_db()
    if reg_type is not None:
        document(reg_type, item, loaded=at(date(2026, 10, 2)))
    return item


def _permit(
    site, aircraft=(), operators=(), status="approved", born_on=date(2026, 10, 2)
):
    permit = FlightPermission.objects.create(
        cost_center=site,
        purpose="photogrammetry",
        status=status,
        location="Sector ficticio",
        area_type="unpopulated",
        valid_from=date(2026, 10, 15) if status == "approved" else None,
        valid_until=date(2027, 3, 1) if status == "approved" else None,
    )
    permit.aircraft_fleet.set(aircraft)
    permit.operators.set(operators)
    born(permit, at(born_on))
    return permit


def _incident(site, detected, loaded=None, **fields):
    fields.setdefault("title", "Incidente ficticio")
    fields.setdefault("description", "Hecho de prueba.")
    item = NonConformity.objects.create(
        cost_center=site,
        source=NonConformity.SOURCE_INCIDENT,
        detected_on=detected,
        **fields,
    )
    if loaded is not None:
        NonConformity.objects.filter(pk=item.pk).update(created_at=loaded)
        item.refresh_from_db()
    return item


def _build():
    return build(PERIOD, cutoff=CUTOFF)


def _kpi(payload, key):
    return payload["kpis"][key]["value"]


def _rows(payload):
    return {row["registration"]: row for row in payload["fleet_status"]["rows"]}


def _reasons(payload, registration):
    return {r["code"]: r for r in _rows(payload)[registration]["reasons"]}


class TestEverythingIsMeasuredAtTheCutoff:
    def test_the_meta_says_when_it_was_built(self, site):
        payload, _missing = _build()

        assert payload["meta"]["cutoff"] == "2026-11-30"
        assert payload["meta"]["built_on"] == "2026-12-01"

    def test_an_incident_loaded_on_the_5th_with_a_november_date_is_in_november(
        self, site
    ):
        _incident(site, date(2026, 11, 28), loaded=at(date(2026, 12, 5)))
        _incident(site, date(2026, 12, 2), loaded=at(date(2026, 12, 5)))

        payload, _missing = _build()

        assert _kpi(payload, "incidents") == 1
        assert [row["detected_on"] for row in payload["incident_log"]["rows"]] == [
            "2026-11-28"
        ]

    def test_an_aircraft_created_on_the_2nd_is_not_in_the_fleet(self, site, reg_type):
        _drone(site, 1, reg_type)
        late = make_aircraft("RPA-T2", site)
        Aircraft.objects.filter(pk=late.pk).update(created_at=at(date(2026, 12, 2)))

        payload, _missing = _build()

        assert list(_rows(payload)) == ["RPA-T1"]
        assert _kpi(payload, "aircraft_total") == 1
        assert payload["cost_centres"][0]["fleet_total"] == 1

    def test_a_permit_created_on_the_2nd_does_not_cover_the_drone(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        _permit(site, [drone], born_on=date(2026, 12, 2))

        payload, _missing = _build()

        # LV-468: el permiso ya no es motivo de «no operativo» del informe, pero el
        # dron no cuenta como cubierto: lo que no existía al corte no lo cubre.
        assert _rows(payload)["RPA-T1"]["permit"] is None
        assert _rows(payload)["RPA-T1"]["operational"] is True
        assert payload["cost_centres"][0]["fleet_covered"] == 0
        assert payload["cost_centres"][0]["fleet_uncovered"] == ["RPA-T1"]
        assert _kpi(payload, "aircraft_without_permit") == 1

    def test_an_overdue_level_is_not_a_report_reason_even_with_a_maintenance_on_the_2nd(
        self, site, reg_type
    ):
        MaintenanceProgram.objects.create(
            name="Programa ficticio",
            model_keywords="zeta",
            level="basic",
            interval_hours=200,
            interval_months=6,
        )
        drone = _drone(site, 1, reg_type, model="Zeta 463")
        _permit(site, [drone])
        for completed in (date(2026, 1, 10), date(2026, 12, 2)):
            MaintenanceRecord.objects.create(
                aircraft=drone,
                maintenance_type="scheduled",
                description="basic",
                level="basic",
                status="completed",
                completed_date=completed,
            )

        payload, _missing = _build()

        # LV-468: el nivel vencido (medido al corte en `grounding`, ver LV-462) no es
        # motivo de «no operativo» en el informe: el dron sigue operativo.
        assert "level_overdue" not in _reasons(payload, "RPA-T1")
        assert _rows(payload)["RPA-T1"]["operational"] is True
        assert _kpi(payload, "aircraft_not_operational") == 0

    def test_a_document_loaded_after_the_cutoff_does_not_show_up(
        self, site, reg_type, settings
    ):
        settings.ENFORCE_AIRCRAFT_REGISTRATION = True  # LV-468: mide la regla encendida
        drone = _drone(site, 1)  # sin certificado al corte
        _permit(site, [drone])
        document(reg_type, drone, loaded=at(date(2026, 12, 2)))

        payload, _missing = _build()

        # LV-468: aun con la exigencia encendida, el informe no la cuenta.
        assert "registration_missing" not in _reasons(payload, "RPA-T1")
        assert _rows(payload)["RPA-T1"]["operational"] is True

    def test_a_workshop_entered_on_the_2nd_is_not_in_the_workshop_at_the_cutoff(
        self, site, reg_type
    ):
        drone = _drone(site, 1, reg_type)
        _permit(site, [drone])
        record = MaintenanceRecord.objects.create(
            aircraft=drone,
            maintenance_type="corrective",
            description="taller",
            status="at_workshop",
        )
        MaintenanceRecord.objects.filter(pk=record.pk).update(
            created_at=at(date(2026, 12, 2))
        )

        payload, _missing = _build()

        assert _rows(payload)["RPA-T1"]["reasons"] == []


class TestWhatTheAppDoesNotKeepIsMarked:
    def test_the_airframe_state_has_no_history_so_it_is_built_on(self, site, reg_type):
        drone = _drone(site, 1, reg_type, status="damaged")
        _permit(site, [drone])

        payload, _missing = _build()

        assert _reasons(payload, "RPA-T1")["airframe_damaged"]["as_of"] == "built_on"
        assert _reasons(payload, "RPA-T1")["airframe_damaged"]["since"] is None

    def test_a_policy_document_at_the_cutoff_decides_the_insurance(
        self, site, reg_type
    ):
        insurance = DocumentType.objects.create(
            code="liability-insurance", name="Seguro", is_insurance=True
        )
        drone = _drone(site, 1, reg_type)  # hoy el seguro figura vigente
        _permit(site, [drone])
        document(
            insurance, drone, expiry=date(2026, 11, 20), loaded=at(date(2026, 10, 3))
        )

        payload, _missing = _build()

        reason = _reasons(payload, "RPA-T1")["insurance_expired"]
        assert reason["since"] == "2026-11-20"
        assert reason["as_of"] == "cutoff"

    def test_without_a_policy_document_the_insurance_reason_is_built_on(
        self, site, reg_type
    ):
        drone = _drone(site, 1, reg_type)
        Aircraft.objects.filter(pk=drone.pk).update(insurance_expiry=date(2026, 11, 1))
        _permit(site, [drone])

        payload, _missing = _build()

        reason = _reasons(payload, "RPA-T1")["insurance_expired"]
        assert reason["as_of"] == "built_on"

    def test_a_healthy_drone_has_no_reasons_and_is_operational(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        _permit(site, [drone])

        payload, _missing = _build()

        row = _rows(payload)["RPA-T1"]
        assert row["operational"] is True and row["reasons"] == []
        assert row["permit"] == "in_force"
        assert _kpi(payload, "aircraft_not_operational") == 0


class TestWithoutDataItIsPendingNeverZero:
    def test_an_empty_fleet_is_a_real_zero_not_a_gap(self, site):
        # Se miró y no hay ninguna aeronave al corte: es un dato, no un hueco.
        payload, missing = _build()

        for key in (
            "aircraft_total",
            "aircraft_not_operational",
            "aircraft_without_permit",
        ):
            assert _kpi(payload, key) == 0
            assert f"kpis.{key}" not in missing
        assert invariants.violations(payload) == []
        assert payload["fleet_status"] == {"rows": []}
        assert "fleet_total" not in payload["cost_centres"][0]

    def test_an_incident_without_injuries_declared_leaves_that_figure_pending(
        self, site
    ):
        _incident(site, date(2026, 11, 10), property_damage=True)

        payload, missing = _build()

        assert _kpi(payload, "incidents_with_injuries") is None
        assert "kpis.incidents_with_injuries" in missing
        assert _kpi(payload, "incidents_with_damage") == 1

    def test_declared_incidents_are_counted(self, site):
        _incident(site, date(2026, 11, 10), property_damage=True, injuries=False)
        _incident(site, date(2026, 11, 12), property_damage=False, injuries=True)

        payload, _missing = _build()

        assert _kpi(payload, "incidents_with_damage") == 1
        assert _kpi(payload, "incidents_with_injuries") == 1

    def test_no_incidents_is_a_declared_zero(self, site):
        payload, _missing = _build()

        assert _kpi(payload, "incidents") == 0
        assert _kpi(payload, "incidents_with_damage") == 0
        assert payload["incident_log"] == {"rows": [], "late": []}


class TestTheCoverageOfTheFleet:
    def test_in_force_covers_and_pending_is_counted_apart(self, site, reg_type):
        covered = _drone(site, 1, reg_type)
        waiting = _drone(site, 2, reg_type)
        bare = _drone(site, 3, reg_type)
        _permit(site, [covered])
        _permit(site, [waiting], status="requested")

        payload, _missing = _build()
        row = payload["cost_centres"][0]

        assert row["fleet_total"] == 3
        assert row["fleet_covered"] == 1
        assert row["fleet_covered_pending"] == 1
        assert sorted(row["fleet_uncovered"]) == ["RPA-T2", "RPA-T3"]
        assert _rows(payload)["RPA-T2"]["permit"] == "pending"
        assert _rows(payload)[bare.registration]["permit"] is None
        assert _kpi(payload, "aircraft_without_permit") == 2
        assert invariants.violations(payload) == []

    def test_a_permit_of_another_site_does_not_cover(self, site, reg_type):
        other = CostCenter.objects.create(
            code="CC802", name="Otra faena", operates_flights=True
        )
        drone = _drone(site, 1, reg_type)
        _permit(other, [drone])

        payload, _missing = _build()

        # Un permiso de otra faena no cubre: sin cobertura, aunque el dron es operativo.
        assert _rows(payload)["RPA-T1"]["permit"] is None
        assert payload["cost_centres"][0]["fleet_covered"] == 0
        assert payload["cost_centres"][0]["fleet_uncovered"] == ["RPA-T1"]
        assert _rows(payload)["RPA-T1"]["operational"] is True

    def test_an_aircraft_without_a_site_is_in_no_row(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        Aircraft.objects.filter(pk=drone.pk).update(cost_center=None)

        payload, _missing = _build()

        assert "no_site" not in _reasons(payload, "RPA-T1")  # LV-468: no es motivo
        assert _rows(payload)["RPA-T1"]["operational"] is True
        assert payload["cost_centres"][0]["fleet_total"] == 0
        assert invariants.violations(payload) == []


class TestTheIncidentLog:
    def _world(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        person = make_operator("OP801", site)
        Operator.objects.filter(pk=person.pk).update(credential_expiry=FAR)
        _permit(site, [drone], [person])
        return drone, person

    def test_a_registered_aircraft_and_pilot_named_by_a_permit(self, site, reg_type):
        drone, person = self._world(site, reg_type)
        _incident(
            site,
            date(2026, 11, 20),
            aircraft=drone,
            pilot=person,
            location="Sector Norte",
            injuries=False,
            property_damage=False,
        )

        row = _build()[0]["incident_log"]["rows"][0]

        assert row["aircraft"] == "registered"
        assert row["pilot"] == "registered"
        assert row["aircraft_registration"] == "RPA-T1"
        assert row["location"] == "Sector Norte"

    def test_the_log_names_no_person(self, site, reg_type):
        drone, person = self._world(site, reg_type)
        _incident(site, date(2026, 11, 20), aircraft=drone, pilot=person)

        text = json.dumps(_build()[0]["incident_log"], ensure_ascii=False)

        assert person.full_name not in text

    def test_external_pilot_and_aircraft_are_not_registered(self, site, reg_type):
        self._world(site, reg_type)
        _incident(
            site,
            date(2026, 11, 20),
            external_aircraft="Modelo Z, prestado por proveedor",
            external_pilot="Persona Externa",
        )

        row = _build()[0]["incident_log"]["rows"][0]

        assert row["aircraft"] == "not_registered"
        assert row["pilot"] == "not_registered"
        assert row["aircraft_external"] == "Modelo Z, prestado por proveedor"
        assert "Persona Externa" not in json.dumps(row)

    def test_a_pilot_on_the_roster_that_no_permit_names_is_not_named(
        self, site, reg_type
    ):
        drone, _person = self._world(site, reg_type)
        stranger = make_operator("OP802", site)
        Operator.objects.filter(pk=stranger.pk).update(credential_expiry=FAR)
        _incident(site, date(2026, 11, 20), aircraft=drone, pilot=stranger)

        row = _build()[0]["incident_log"]["rows"][0]

        assert row["pilot"] == "not_named"

    def test_a_pilot_with_a_lapsed_credential_is_not_registered(self, site, reg_type):
        drone, person = self._world(site, reg_type)
        Operator.objects.filter(pk=person.pk).update(
            credential_expiry=date(2026, 11, 1)
        )
        _incident(site, date(2026, 11, 20), aircraft=drone, pilot=person)

        assert _build()[0]["incident_log"]["rows"][0]["pilot"] == "not_registered"

    def test_a_drone_that_no_permit_names_is_not_named(self, site, reg_type):
        self._world(site, reg_type)
        other = _drone(site, 2, reg_type)
        _incident(site, date(2026, 11, 20), aircraft=other)

        assert _build()[0]["incident_log"]["rows"][0]["aircraft"] == "not_named"

    def test_neither_aircraft_nor_pilot_loaded_is_pending(self, site):
        _incident(site, date(2026, 11, 20))

        row = _build()[0]["incident_log"]["rows"][0]

        assert row["aircraft"] is None and row["pilot"] is None
        assert row["injuries"] is None and row["property_damage"] is None
        assert row["occurred_time"] is None

    def test_the_deadlines_are_measured_from_the_date_of_the_event(self, site):
        _incident(site, date(2026, 11, 20), written_report_on=date(2026, 11, 23))
        _incident(site, date(2026, 11, 22), written_report_on=date(2026, 11, 23))
        _incident(site, date(2026, 11, 24))

        rows = _build()[0]["incident_log"]["rows"]
        report = [row["deadlines"]["report_24h"] for row in rows]

        assert [r["on_time"] for r in report] == [False, True, None]
        assert report[0]["due"] == "2026-11-21"
        assert rows[0]["deadlines"]["analysis_5d"]["due"] == "2026-11-25"
        assert rows[0]["deadlines"]["notice_1h"] is None

    def test_the_late_list_has_incidents_of_earlier_months_loaded_this_month(
        self, site
    ):
        _incident(site, date(2026, 10, 20), loaded=at(date(2026, 11, 5)))  # tardío
        _incident(site, date(2026, 10, 21), loaded=at(date(2026, 10, 22)))  # en su mes
        _incident(
            site, date(2026, 10, 22), loaded=at(date(2026, 12, 5))
        )  # tras el corte

        late = _build()[0]["incident_log"]["late"]

        assert [(r["detected_on"], r["loaded_on"]) for r in late] == [
            ("2026-10-20", "2026-11-05")
        ]
        # No cuenta como incidente de noviembre.
        assert _kpi(_build()[0], "incidents") == 0

    def test_archived_and_other_sources_are_not_incidents(self, site):
        _incident(site, date(2026, 11, 3), is_active=False)
        NonConformity.objects.create(
            cost_center=site,
            source=NonConformity.SOURCE_REFLIGHT,
            detected_on=date(2026, 11, 4),
            title="Otro hallazgo",
            description="x",
        )

        payload, _missing = _build()

        assert payload["incident_log"]["rows"] == []
        assert _kpi(payload, "incidents") == 0


class TestTheInvariants:
    def _good(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        _permit(site, [drone])
        _incident(site, date(2026, 11, 20), property_damage=True, injuries=False)
        payload, _missing = _build()
        assert invariants.violations(payload) == []
        return payload

    def _codes(self, payload):
        return {code for code, _data in invariants.violations(payload)}

    def test_i11_fleet_rows_must_equal_the_total(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["kpis"]["aircraft_total"]["value"] = 2

        assert "I11" in self._codes(payload)

    def test_i11_the_sites_cannot_hold_more_than_the_fleet(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["cost_centres"][0]["fleet_total"] = 5

        assert "I11" in self._codes(payload)

    def test_i11_covered_cannot_exceed_the_total(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["cost_centres"][0]["fleet_covered"] = 9

        assert "I11" in self._codes(payload)

    def test_i11_not_operational_must_be_the_rows_with_reasons(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["kpis"]["aircraft_not_operational"]["value"] = 1

        assert "I11" in self._codes(payload)

    def test_i12_the_log_rows_must_equal_the_incidents(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["incident_log"]["rows"].append(dict(payload["incident_log"]["rows"][0]))

        assert "I12" in self._codes(payload)

    def test_i12_with_damage_and_injuries_are_the_marked_rows(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["kpis"]["incidents_with_damage"]["value"] = 3

        assert "I12" in self._codes(payload)

    def test_the_messages_read_in_plain_words(self, site, reg_type):
        payload = self._good(site, reg_type)
        payload["kpis"]["aircraft_total"]["value"] = 2
        payload["kpis"]["incidents_with_injuries"]["value"] = 4

        text = " ".join(invariants.check(payload))

        assert "The fleet does not add up" in text
        assert "The incidents do not add up" in text

    def test_a_pending_figure_is_not_compared(self, site):
        _incident(site, date(2026, 11, 10))  # sin daños ni lesiones declarados
        payload, _missing = _build()
        assert _kpi(payload, "incidents_with_damage") is None

        assert invariants.violations(payload) == []


class TestFrozenPayloadsDoNotChange:
    NEW_KEYS = (
        "fleet_status",
        "incident_log",
        "built_on",
        "aircraft_total",
        "fleet_covered",
        "fleet_uncovered",
    )

    @pytest.mark.parametrize(
        "name", ["payload_2026_08", "payload_2026_10_v2", "payload_2026_11_manual"]
    )
    def test_the_snapshot_payloads_carry_no_new_key(self, name):
        text = (SNAPSHOTS / f"{name}.json").read_text("utf-8")

        for key in self.NEW_KEYS:
            assert f'"{key}"' not in text, (name, key)

    @pytest.mark.parametrize(
        "name", ["payload_2026_08", "payload_2026_10_v2", "payload_2026_11_manual"]
    )
    def test_the_new_invariants_do_not_judge_them(self, name):
        payload = json.loads((SNAPSHOTS / f"{name}.json").read_text("utf-8"))

        assert not {"I11", "I12"} & {c for c, _d in invariants.violations(payload)}
        assert checks.incident_warnings(payload, None) == []

    def test_the_comparison_shows_a_dash_for_a_report_without_the_keys(self):
        old = json.loads((SNAPSHOTS / "payload_2026_10_v2.json").read_text("utf-8"))
        rows = {r["key"]: r for r in compare.compare_kpis(old, old)}

        for key in (
            "aircraft_total",
            "aircraft_not_operational",
            "aircraft_without_permit",
            "incidents_with_damage",
            "incidents_with_injuries",
        ):
            assert rows[key]["before"] is None and rows[key]["after"] is None

    def test_a_new_payload_does_carry_them(self, site):
        payload, _missing = _build()

        assert {"fleet_status", "incident_log"} <= set(payload)
        assert payload["meta"]["built_on"]


class TestThePreIssueWarnings:
    def _run(self, payload):
        run = ReportRun.objects.create(
            period=PERIOD, revision=2, generated_by="test", payload=payload
        )
        return run

    def test_an_incident_loaded_after_freezing_warns(self, site):
        payload, _missing = _build()
        run = self._run(payload)
        # El incidente del período se carga **después** de congelar la revisión.
        _incident(site, date(2026, 11, 20), loaded=at(date(2026, 12, 3)))
        ReportRun.objects.filter(pk=run.pk).update(created_at=at(date(2026, 12, 1)))
        run.refresh_from_db()

        found = checks.incident_warnings(payload, run)

        assert any(
            "incident of period 2026-11 recorded after freezing revision 2" in text
            for text in found
        )

    def test_an_incident_already_in_the_payload_does_not_warn(self, site):
        _incident(site, date(2026, 11, 20), loaded=at(date(2026, 11, 25)))
        payload, _missing = _build()
        run = self._run(payload)
        ReportRun.objects.filter(pk=run.pk).update(created_at=at(date(2026, 12, 1)))
        run.refresh_from_db()

        assert not any(
            "after freezing" in text for text in checks.incident_warnings(payload, run)
        )

    def test_an_incident_with_pending_data_warns(self, site):
        _incident(site, date(2026, 11, 20))
        payload, _missing = _build()

        found = checks.incident_warnings(payload, None)

        assert any("has pending data" in text and "CC801" in text for text in found)

    def test_the_warnings_reach_the_pre_issue_list(self, site):
        _incident(site, date(2026, 11, 20))
        payload, _missing = _build()

        assert any(
            "has pending data" in text
            for text in checks.pre_issue_warnings(payload, None)
        )


class TestTheCost:
    def test_with_no_aircraft_the_block_costs_three_fixed_queries(self, site):
        payload, _missing = _build()  # calienta cachés
        permits = payload["permits"]

        with CaptureQueriesContext(connection) as queries:
            built = fleet_module.collect_fleet(CUTOFF, permits)
            fleet_module.collect_incident_log(CUTOFF, built, permits)

        # flota (1) + incidentes del período (1) + registrados tarde (1)
        assert len(queries) == 3

    def test_only_the_level_check_grows_with_the_aircraft(self, site, reg_type):
        def cost():
            payload, _missing = _build()
            permits = payload["permits"]
            with CaptureQueriesContext(connection) as queries:
                built = fleet_module.collect_fleet(CUTOFF, permits)
                fleet_module.collect_incident_log(CUTOFF, built, permits)
            return len(queries)

        one = _drone(site, 1, reg_type)
        _permit(site, [one])
        _incident(site, date(2026, 11, 20), aircraft=one)
        cost()
        small = cost()
        for n in range(2, 5):
            extra = _drone(site, n, reg_type)
            _incident(site, date(2026, 11, 20 + n), aircraft=extra)

        large = cost()

        # Lo único por aeronave es `level_statuses` (3 consultas medidas: horas de la
        # bitácora y programas; ya era por aeronave en la sección del Manual). Ni los
        # documentos, ni el taller, ni la cobertura, ni los incidentes suman una consulta
        # por aeronave o por incidente.
        assert large - small <= 3 * 3, (small, large)
