# ruff: noqa: F811
"""LV-477: los defectos que una auditoría independiente halló en el informe del diseño 3.

Cada prueba reproduce un defecto y falla sin su arreglo. Fechas fijas (LV-223); datos
ficticios (CC8xx, RPA-T…).
"""

import json
from datetime import date

import pytest

from apps.compliance.models import NonConformity
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, Operator
from apps.reporting import checks, fleet_sheet, invariants, layout3_case
from apps.reporting.builder import build
from apps.reporting.compare import baselines_for, compare_flight, compare_narrative
from apps.reporting.fleet_sheet import (
    action_rows,
    fmt_day_month,
    incident_card,
    matrix_blocks,
)
from apps.reporting.forms import FINDING_TEXT_MAX, FindingForm
from apps.reporting.manual_case import CUTOFF, PERIOD, at
from apps.reporting.models import ReportRun
from apps.reporting.summary import executive_summary_v3
from apps.reporting.test_lv463_fleet_incidents_collect import (  # noqa: F401
    _drone,
    _incident,
    _permit,
    december,
    make_operator,
    reg_type,
    site,
)


def _build():
    return build(PERIOD, cutoff=CUTOFF)[0]


def proto():
    return layout3_case.prototype_payload()


class TestIncidentNamedByAPermitThatExpiredBeforeTheCutoff:
    """(1) El permiso cubría el día del hecho y venció antes del corte."""

    def _expired_permit(self, site, drone, person):
        permit = _permit(site, [drone], [person])
        FlightPermission.objects.filter(pk=permit.pk).update(
            valid_from=date(2026, 10, 15),
            valid_until=date(2026, 11, 10),
            status="expired",
        )
        return permit

    def test_aircraft_and_pilot_are_named_the_day_of_the_event(self, site, reg_type):  # noqa: F811
        drone = _drone(site, 1, reg_type)
        person = make_operator("OP801", site)
        Operator.objects.filter(pk=person.pk).update(
            credential_expiry=date(2027, 6, 30)
        )
        self._expired_permit(site, drone, person)
        _incident(site, date(2026, 11, 5), aircraft=drone, pilot=person)

        row = _build()["incident_log"]["rows"][0]

        assert row["aircraft"] == "registered"
        assert row["pilot"] == "registered"

    def test_an_event_after_the_permit_ended_is_still_not_named(self, site, reg_type):  # noqa: F811
        drone = _drone(site, 1, reg_type)
        person = make_operator("OP801", site)
        Operator.objects.filter(pk=person.pk).update(
            credential_expiry=date(2027, 6, 30)
        )
        self._expired_permit(site, drone, person)
        _incident(site, date(2026, 11, 20), aircraft=drone, pilot=person)

        row = _build()["incident_log"]["rows"][0]

        assert row["aircraft"] == "not_named"
        assert row["pilot"] == "not_named"


def _cards(data):
    return {c["key"]: c for c in executive_summary_v3(data)["cards"]}


class TestIncidentCardCountsThePeriodOnly:
    """(2) `incidents_open` es el acumulado; la tarjeta dice los del período y aparte los previos."""

    def test_open_of_earlier_months_are_said_apart(self):
        data = proto()
        data["kpis"]["incidents_open"]["value"] = 3  # 1 del período + 2 anteriores
        note = _cards(data)["incidents"]["note"]
        assert "1 abierto" in note and "2 abiertos de meses anteriores" in note
        assert "3 abiertos" not in note

    def test_zero_incidents_with_old_open_ones_does_not_say_just_none(self):
        data = proto()
        data["incident_log"]["rows"] = []
        data["kpis"]["incidents"]["value"] = 0
        data["kpis"]["incidents_open"]["value"] = 2
        card = _cards(data)["incidents"]
        assert card["note"] == (
            "Ninguno en el período · 2 abiertos de meses anteriores"
        )
        assert card["tone"] == "warning"

    def test_zero_everything_still_says_none(self):
        data = proto()
        data["incident_log"]["rows"] = []
        data["kpis"]["incidents"]["value"] = 0
        data["kpis"]["incidents_open"]["value"] = 0
        assert _cards(data)["incidents"]["note"] == "Ninguno en el período"


class TestAPreviousReportOfAnotherDesignIsSaid:
    """(7c) Sin cifras del informe anterior, la hoja lo dice en vez de callar."""

    def test_the_line_is_there(self):
        data = layout3_case.with_previous_month(proto(), figures=False)
        lines = executive_summary_v3(data)["changes"]["lines"]
        assert len(lines) <= 4
        assert lines[-1]["text"] == (
            "Sin cifras comparables: el informe anterior es de otro diseño."
        )

    def test_not_there_when_the_figures_do_compare(self):
        data = layout3_case.with_previous_month(proto())
        lines = executive_summary_v3(data)["changes"]["lines"]
        assert all("Sin cifras comparables" not in line["text"] for line in lines)


def _codes(data):
    return {code for code, _info in invariants.violations(data)}


def _stray_drone(centre):
    return {
        "registration": "RPA-T99",
        "cost_centre": centre,
        "operational": True,
        "permit": "in_force",
        "reasons": [],
        "named_in": ["JEJ-T-002"],
        "named_until": "2027-02-25",
        "named_elsewhere": [],
    }


class TestASiteWithAPermitAndNoDronesHasAnAction:
    """(3) «No opera» sin fila en «Qué hay que resolver» dejaba la faena sin responsable."""

    def _data(self):
        data = proto()
        data["fleet_status"]["rows"] = [
            r for r in data["fleet_status"]["rows"] if r["cost_centre"] != "CC-T7"
        ]
        return data

    def test_the_site_has_exactly_one_action_for_the_contract_administrator(self):
        rows = [a for a in action_rows(self._data()) if a["cost_centre"] == "CC-T7"]
        assert [a["kind"] for a in rows] == ["site_no_drones"]
        assert rows[0]["owner_role"] == "Administrador de contrato"
        assert rows[0]["registration"] is None

    def test_invariant_i15_requires_it(self):
        assert "I15" not in _codes(self._data())

    def test_invariant_i15_complains_if_the_row_were_missing(self, monkeypatch):
        real = action_rows

        def without(payload):
            return [a for a in real(payload) if a["kind"] != "site_no_drones"]

        monkeypatch.setattr(fleet_sheet, "action_rows", without)
        assert "I15" in _codes(self._data())


class TestTotalsAreComparedAgainstTheSitesTheSheetDraws:
    """(4) I13/I14 contra las faenas dibujadas, sin saltarse la suma entera."""

    def test_a_drone_of_a_closed_site_is_not_a_false_alarm(self):
        data = proto()
        data["fleet_status"]["rows"].append(
            _stray_drone("CC-T90")
        )  # faena sin operación
        assert not {"I13", "I14"} & _codes(data)

    def test_a_stray_drone_no_longer_switches_the_comparison_off(self):
        data = proto()
        data["fleet_status"]["rows"].append(_stray_drone("CC-TZZ"))  # en ninguna lista
        next(c for c in data["cost_centres"] if c["code"] == "CC-T7")[
            "fleet_covered"
        ] += 1  # una suma mal hecha en una faena dibujada
        assert "I13" in _codes(data)


class TestExternalAircraftOwnerIsNotPrinted:
    """(5) El campo libre puede traer el dueño; la tarjeta imprime sólo «Equipo externo»."""

    def test_the_card_does_not_print_the_free_text(self):
        row = proto()["incident_log"]["rows"][0]
        row["aircraft_external"] = "Modelo Z, propiedad de Persona Ficticia"
        card = incident_card(row, show_external=False)
        printed = json.dumps(card, ensure_ascii=False)
        assert "Persona Ficticia" not in printed and "propiedad de" not in printed
        # El diseño 2 se dibuja como se emitió.
        assert "Persona Ficticia" in json.dumps(incident_card(row), ensure_ascii=False)
        assert "Equipo externo — NO INSCRITO en la flota" in printed

    def test_the_help_does_not_ask_for_the_owner(self):
        from apps.compliance.forms import NonConformityForm

        text = str(NonConformityForm().fields["external_aircraft"].help_text).lower()
        assert "owner" in text and "do not" in text  # lo nombra sólo para prohibirlo
        assert "model and owner" not in text

    def test_the_warning_covers_title_and_place_of_every_incident(self):
        data = proto()
        warnings = checks.incident_warnings(data, None)
        assert any("title and place" in w for w in warnings)

    def test_no_warning_when_there_are_no_incidents(self):
        data = proto()
        data["incident_log"]["rows"] = []
        assert not [w for w in checks.incident_warnings(data, None) if "title" in w]


class TestAnIncidentWithoutASiteIsNotNone:
    """(7g) «(None)» en el aviso de datos pendientes."""

    def test_the_warning_says_no_cost_centre(self):
        data = proto()
        row = data["incident_log"]["rows"][0]
        row["cost_centre"] = None
        row["injuries"] = None
        text = " ".join(checks.incident_warnings(data, None))
        assert "(None)" not in text and "no cost centre" in text


class TestLapsedInsuranceHasItsOwnWords:
    """(7e) «NO INSCRITO en la flota» era falso: el equipo estaba, el seguro no."""

    def test_the_card_says_the_insurance_had_lapsed(self, site, reg_type):  # noqa: F811
        drone = _drone(site, 1, reg_type)
        Aircraft.objects.filter(pk=drone.pk).update(insurance_expiry=date(2026, 11, 1))
        _incident(site, date(2026, 11, 20), aircraft=drone)

        row = _build()["incident_log"]["rows"][0]

        assert row["aircraft"] == "not_registered"  # sigue siendo crítico
        assert row["aircraft_why"] == "insurance"
        card = json.dumps(incident_card(row), ensure_ascii=False)
        assert "Seguro vencido" in card and "NO INSCRITO en la flota" not in card

    def test_a_genuinely_unregistered_one_keeps_its_words(self, site, reg_type):  # noqa: F811
        _incident(site, date(2026, 11, 20), external_aircraft="Modelo Z")
        row = _build()["incident_log"]["rows"][0]
        assert "aircraft_why" not in row
        assert "NO INSCRITO en la flota" in json.dumps(
            incident_card(row), ensure_ascii=False
        )


class TestALateIncidentIsNotCountedTwice:
    """(7a) Ya está en las filas del informe de su mes si éste se congeló después de cargarlo."""

    def _loaded(self, site):
        return _incident(
            site, date(2026, 10, 20), loaded=at(date(2026, 11, 5))
        )  # de octubre, cargado en noviembre

    def test_listed_as_late_when_october_was_frozen_before_it_was_loaded(self, site):
        self._loaded(site)
        run = ReportRun.objects.create(
            period=date(2026, 10, 1), revision=0, status="approved", payload={}
        )
        ReportRun.objects.filter(pk=run.pk).update(created_at=at(date(2026, 11, 2)))
        assert len(_build()["incident_log"]["late"]) == 1

    def test_not_listed_when_october_was_frozen_after_it_was_loaded(self, site):
        self._loaded(site)
        run = ReportRun.objects.create(
            period=date(2026, 10, 1), revision=1, status="approved", payload={}
        )
        ReportRun.objects.filter(pk=run.pk).update(created_at=at(date(2026, 11, 20)))
        assert _build()["incident_log"]["late"] == []


class TestThePreviousMonthIsTheApprovedOne:
    """(7b) La «revisión más alta» podía ser un borrador en edición."""

    def _runs(self):
        approved = ReportRun.objects.create(
            period=date(2026, 10, 1), revision=0, status="superseded", payload={}
        )
        approved2 = ReportRun.objects.create(
            period=date(2026, 10, 1), revision=1, status="approved", payload={}
        )
        draft = ReportRun.objects.create(
            period=date(2026, 10, 1), revision=2, status="draft", payload={}
        )
        return approved, approved2, draft

    def test_the_approved_wins_over_a_higher_draft(self, db):
        _old, approved, _draft = self._runs()
        assert ReportRun.previous_month_run(date(2026, 11, 1)) == approved

    def test_without_an_approved_the_highest_revision_is_used(self, db):
        _old, approved, _draft = self._runs()
        ReportRun.objects.filter(pk=approved.pk).update(status="superseded")
        assert ReportRun.previous_month_run(date(2026, 11, 1)).revision == 2

    def test_an_archived_one_never_counts(self, db):
        _old, approved, draft = self._runs()
        ReportRun.objects.filter(pk__in=[approved.pk, draft.pk]).update(is_active=False)
        assert ReportRun.previous_month_run(date(2026, 11, 1)).revision == 0

    def test_the_comparison_uses_it_and_the_warning_says_when_it_is_not_approved(
        self, db
    ):
        _old, approved, _draft = self._runs()
        november = ReportRun.objects.create(
            period=date(2026, 11, 1), revision=0, payload={}
        )
        assert baselines_for(november)["month"] == approved
        data = proto()
        warn = checks.pre_issue_warnings(data, None, previous=_draft)
        assert any("not approved" in w for w in warn)
        assert not any(
            "not approved" in w
            for w in checks.pre_issue_warnings(data, None, previous=approved)
        )


class TestDatesFromAnotherYearCarryTheYear:
    """(7d) `05-01` sin año, un año después, se lee como del año del corte."""

    def test_same_year_stays_short(self):
        assert fmt_day_month("2026-12-05", date(2026, 11, 30)) == "05-12"

    def test_another_year_gets_the_year(self):
        assert fmt_day_month("2027-01-05", date(2026, 11, 30)) == "05-01-2027"

    def test_without_cutoff_it_is_as_before(self):
        assert fmt_day_month("2027-01-05") == "05-01"

    def test_the_matrix_uses_it(self):
        blocks = matrix_blocks(proto())
        assert blocks and all(
            len(c["until"]) in (5, 10) for b in blocks for c in b["permits"]
        )
        data = proto()
        for block_centre in data["cost_centres"]:
            for permit in block_centre.get("permit_matrix") or []:
                permit["valid_until"] = "2027-01-05"
        assert any(
            c["until"] == "05-01-2027"
            for b in matrix_blocks(data)
            for c in b["permits"]
        )


class TestALongFindingIsClippedWithAnEllipsis:
    """(7f) Antes se cortaba en seco, sin «…», y la frase quedaba como si estuviera completa."""

    def test_it_ends_with_the_ellipsis_and_fits(self):
        form = FindingForm(
            data={
                "severity": "warning",
                "title": "Titulo",
                "text": " ".join(["palabra"] * 60),
            }
        )
        assert form.is_valid(), form.errors
        text = form.cleaned_data["text"]
        assert text.endswith("…") and len(text) <= FINDING_TEXT_MAX
        assert form.truncated is True

    def test_a_short_one_is_untouched(self):
        form = FindingForm(data={"severity": "warning", "title": "T", "text": "Breve."})
        assert form.is_valid() and form.cleaned_data["text"] == "Breve."
        assert form.truncated is False


class TestComparingTwoLayout3Reports:
    """(6) La comparación v3→v3 ve lo que el diseño 3 agrega."""

    def _pair(self):
        before = proto()
        after = proto()
        for row in after["fleet_status"]["rows"]:
            if row["registration"] == "RPA-T1":
                row["reasons"] = [{"code": "workshop", "since": "2026-11-20"}]
        next(c for c in after["cost_centres"] if c["code"] == "CC-T2")[
            "enabled_until"
        ] = "2027-05-01"
        return before, after

    def test_a_v2_payload_gives_nothing(self):
        assert compare_flight({"meta": {"layout": 2}}, proto()) is None

    def test_identical_reports_have_no_changes(self):
        flight = compare_flight(proto(), proto())
        assert flight["drone_changes"] == [] and flight["enabled_until"] == []
        assert flight["sites"][0] == flight["sites"][1]

    def test_a_drone_grounded_and_a_changed_date_are_seen(self):
        flight = compare_flight(*self._pair())
        assert [c[0] for c in flight["drone_changes"]] == ["RPA-T1"]
        assert flight["drones"][1] == flight["drones"][0] - 1
        assert [c[0] for c in flight["enabled_until"]] == ["CC-T2"]

    def test_the_site_note_and_manual_note_are_in_the_written_text(self, db):
        before, after = proto(), proto()
        after["cost_centres"][0]["note"] = "En proceso de la DAN 151."
        runs = [
            ReportRun(period=date(2026, 11, 1), revision=r, payload=p, manual_note=n)
            for r, p, n in ((0, before, ""), (1, after, "Nota nueva."))
        ]
        keys = {b["key"] for b in compare_narrative(*runs)}
        assert {"site_notes", "manual_note"} <= keys


_ = NonConformity  # re-exportado para las pruebas siguientes
_ = pytest
