"""LV-462 (B2): una sola definición de «no operativo» (`apps.operations.grounding`).

Lo que se afirma: un motivo por código, con su «desde» (o `None`, nunca 0); el lote da lo
mismo que la unidad; `_check_aircraft` conserva lo que ya bloqueaba y bloquea los dos
casos nuevos (nivel vencido, falta el certificado de inscripción); sin el tipo de
documento sembrado no se bloquea; todo se puede evaluar AL CORTE; y el costo del lote no
crece por aeronave. Datos ficticios (CC8xx, RPA-T…).
"""

import datetime

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.utils import translation
from django.test.utils import CaptureQueriesContext

from apps.compliance.models import Document, DocumentType
from apps.maintenance.models import (
    MaintenanceHistory,
    MaintenanceProgram,
    MaintenanceRecord,
)
from apps.operations import grounding
from apps.operations.readiness import _check_aircraft, check_aircraft_for_assistant
from apps.registry.models import Aircraft, CostCenter

D = datetime.date
TODAY = D(2026, 11, 30)
FAR = TODAY + datetime.timedelta(days=300)


@pytest.fixture(autouse=True)
def english():
    """Los textos fuente son en inglés; los tests los comparan sin el catálogo."""
    with translation.override("en"):
        yield


@pytest.fixture(autouse=True)
def registration_enforced(settings):
    """LV-468: este archivo mide la regla ENCENDIDA (el interruptor viene apagado)."""
    settings.ENFORCE_AIRCRAFT_REGISTRATION = True


@pytest.fixture
def centre(db):
    return CostCenter.objects.create(
        code="CC801", name="Faena ficticia", operates_flights=True
    )


@pytest.fixture
def reg_type(db):
    return DocumentType.objects.get_or_create(
        code="aircraft-registration",
        defaults={"name": "Registration", "requires_expiry": False},
    )[0]


def _aircraft(centre, n=1, **kwargs):
    kwargs.setdefault("insurance_expiry", FAR)
    return Aircraft.objects.create(
        registration=f"RPA-T{n}",
        type="RPA",
        model="Zeta 462",
        manufacturer="Test",
        cost_center=centre,
        **kwargs,
    )


def _doc(aircraft, doc_type, expiry=None, title="doc", **kwargs):
    return Document.objects.create(
        title=title,
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        issue_date=D(2026, 1, 1),
        expiry_date=expiry,
        file_path=f"a/{aircraft.pk}/{title}.pdf",
        **kwargs,
    )


def _with_registration(aircraft, reg_type):
    return _doc(aircraft, reg_type, title="inscripcion")


def _reasons(aircraft, as_of=None, covered=None):
    """Los códigos de la unidad, por el mismo camino que usa el lote."""
    return {
        r.code: r
        for r in grounding.fleet_grounding(
            [aircraft], TODAY, set() if covered is None else covered, as_of=as_of
        )[aircraft.pk]
    }


def _overdue_level(aircraft, completed=D(2026, 1, 10), done_status="completed"):
    MaintenanceProgram.objects.get_or_create(
        name="Zeta programme",
        defaults={
            "model_keywords": "zeta",
            "level": "basic",
            "interval_hours": 200,
            "interval_months": 6,
        },
    )
    return MaintenanceRecord.objects.create(
        aircraft=aircraft,
        maintenance_type="scheduled",
        description="basic",
        level="basic",
        status=done_status,
        completed_date=completed,
    )


class TestOneCodePerReason:
    def test_a_healthy_aircraft_has_no_reasons(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _with_registration(aircraft, reg_type)
        assert (
            grounding.fleet_grounding([aircraft], TODAY, {aircraft.pk})[aircraft.pk]
            == []
        )

    @pytest.mark.parametrize(
        "status,code",
        [
            ("damaged", "airframe_damaged"),
            ("maintenance", "airframe_maintenance"),
            ("retired", "airframe_retired"),
        ],
    )
    def test_airframe_status_has_no_history_so_it_is_built_on(
        self, centre, status, code
    ):
        reasons = _reasons(_aircraft(centre, status=status))
        assert reasons[code].since is None  # Pendiente, nunca 0
        assert reasons[code].as_of == "built_on"

    def test_workshop_since_the_first_workshop_transition(self, centre):
        aircraft = _aircraft(centre)
        record = MaintenanceRecord.objects.create(
            aircraft=aircraft,
            maintenance_type="scheduled",
            description="taller",
            status="at_workshop",
        )
        MaintenanceHistory.objects.create(
            record=record, previous_status="pending", new_status="sent", changed_by="t"
        )
        reasons = _reasons(aircraft)
        assert "airframe_maintenance" not in reasons
        assert reasons["workshop"].since is not None
        assert reasons["workshop"].as_of == "built_on"

    def test_workshop_is_not_repeated_when_the_status_already_says_it(self, centre):
        aircraft = _aircraft(centre, status="maintenance")
        MaintenanceRecord.objects.create(
            aircraft=aircraft,
            maintenance_type="scheduled",
            description="taller",
            status="sent",
        )
        reasons = _reasons(aircraft)
        assert "airframe_maintenance" in reasons and "workshop" not in reasons
        assert reasons["airframe_maintenance"].since is not None

    def test_insurance_missing_and_expired(self, centre):
        assert (
            _reasons(_aircraft(centre, 1, insurance_expiry=None))[
                "insurance_missing"
            ].since
            is None
        )
        expired = _aircraft(centre, 2, insurance_expiry=D(2026, 11, 1))
        assert _reasons(expired)["insurance_expired"].since == D(2026, 11, 1)

    def test_registration_missing_when_the_type_exists(self, centre, reg_type):
        reasons = _reasons(_aircraft(centre))
        assert reasons["registration_missing"].since is None

    def test_registration_present_clears_it(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _with_registration(aircraft, reg_type)
        assert "registration_missing" not in _reasons(aircraft)

    def test_document_expired_since_the_oldest_expiry(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _with_registration(aircraft, reg_type)
        other = DocumentType.objects.create(code="x-462", name="Other")
        _doc(aircraft, other, expiry=D(2026, 10, 5), title="a")
        _doc(aircraft, other, expiry=D(2026, 11, 20), title="b")
        _doc(aircraft, other, expiry=D(2027, 5, 1), title="c")
        assert _reasons(aircraft)["document_expired"].since == D(2026, 10, 5)

    def test_level_overdue_since_its_due_date(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _with_registration(aircraft, reg_type)
        _overdue_level(aircraft, D(2026, 1, 10))  # 6 meses: vence el 10-07
        assert _reasons(aircraft)["level_overdue"].since == D(2026, 7, 10)

    def test_no_site_and_no_permit(self, centre):
        orphan = Aircraft.objects.create(
            registration="RPA-T9", type="RPA", model="Zeta 462", insurance_expiry=FAR
        )
        assert _reasons(orphan, covered=set())["no_site"].since is None
        assert "no_permit" not in _reasons(orphan, covered=set())
        aircraft = _aircraft(centre)
        assert "no_permit" in _reasons(aircraft, covered=set())
        assert "no_permit" not in _reasons(aircraft, covered={aircraft.pk})

    def test_unit_screen_never_judges_permit_or_site(self, centre):
        reasons, _docs, _levels = grounding.aircraft_grounding(_aircraft(centre), TODAY)
        assert not {"no_permit", "no_site"} & {r.code for r in reasons}


class TestWithoutTheTypeThereIsNoBlock:
    def test_no_registration_type_in_the_catalogue_is_not_a_blocker(self, centre):
        DocumentType.objects.filter(code="aircraft-registration").delete()
        aircraft = _aircraft(centre)
        assert "registration_missing" not in _reasons(aircraft)
        items = {
            b["item"] for b in check_aircraft_for_assistant(aircraft, TODAY)["blockers"]
        }
        assert items <= {
            "site_permit"
        }  # sin permiso de faena: otra regla, no la del tipo
        assert _check_aircraft(aircraft, TODAY).blockers == []


class TestScreenAndAssistantUseTheCodes:
    def test_old_cases_keep_their_findings(self, centre, reg_type):
        aircraft = _aircraft(centre, status="damaged", insurance_expiry=D(2026, 11, 1))
        _with_registration(aircraft, reg_type)
        check = _check_aircraft(aircraft, TODAY)
        assert [b.label for b in check.blockers] == ["Airframe status", "JAC insurance"]
        assert "«" in check.blockers[0].detail
        assert check.blockers[1].detail.startswith("Expired on 01-11-2026")

    def test_a_missing_insurance_date_still_blocks_with_its_old_text(
        self, centre, reg_type
    ):
        aircraft = _aircraft(centre, insurance_expiry=None)
        _with_registration(aircraft, reg_type)
        (blocker,) = _check_aircraft(aircraft, TODAY).blockers
        assert blocker.detail.startswith("No expiry date on file")

    def test_the_two_new_blockers(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _overdue_level(aircraft, D(2026, 1, 10))
        check = _check_aircraft(aircraft, TODAY)
        labels = {b.label for b in check.blockers}
        assert labels == {"Registration certificate", "Maintenance level"}
        level = next(b for b in check.blockers if b.label == "Maintenance level")
        assert "Basic" in level.detail or "basic" in level.detail.lower()
        items = {
            (b["item"], b["flag"])
            for b in check_aircraft_for_assistant(aircraft, TODAY)["blockers"]
            if b["item"] != "site_permit"
        }
        assert items == {("registration", "missing"), ("maintenance_level", "overdue")}

    def test_screen_and_batch_agree_on_blocking_codes(self, centre, reg_type):
        aircraft = _aircraft(centre, status="damaged", insurance_expiry=D(2026, 11, 1))
        batch = {r.code for r in _reasons(aircraft).values()}
        unit, _docs, _levels = grounding.aircraft_grounding(aircraft, TODAY)
        assert batch - {"no_permit", "no_site"} == {r.code for r in unit}

    def test_warnings_are_untouched(self, centre, reg_type):
        aircraft = _aircraft(
            centre, insurance_expiry=TODAY + datetime.timedelta(days=10)
        )
        _with_registration(aircraft, reg_type)
        check = _check_aircraft(aircraft, TODAY)
        assert check.blockers == [] and [w.label for w in check.warnings] == [
            "JAC insurance"
        ]


class TestAtTheCutoff:
    def test_maintenance_finished_after_the_cutoff_does_not_clear_an_overdue_level(
        self, centre, reg_type
    ):
        aircraft = _aircraft(centre)
        _with_registration(aircraft, reg_type)
        _overdue_level(aircraft, D(2026, 1, 10))
        _overdue_level(aircraft, D(2026, 12, 2))  # terminada DESPUÉS del corte 30-11
        assert "level_overdue" in _reasons(aircraft, as_of=TODAY)
        assert "level_overdue" not in _reasons(aircraft)  # sin corte sí cuenta

    def test_a_document_created_after_the_cutoff_does_not_count(self, centre, reg_type):
        aircraft = _aircraft(centre)
        document = _with_registration(aircraft, reg_type)
        Document.objects.filter(pk=document.pk).update(
            created_at=datetime.datetime(2026, 12, 2, 12, tzinfo=datetime.UTC)
        )
        assert "registration_missing" in _reasons(aircraft, as_of=TODAY)
        assert "registration_missing" not in _reasons(aircraft)

    def test_the_last_version_at_the_cutoff_decides_the_expiry(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _with_registration(aircraft, reg_type)
        kind = DocumentType.objects.create(code="x-462", name="Other")
        old = _doc(aircraft, kind, expiry=D(2026, 10, 5), title="old")
        Document.objects.filter(pk=old.pk).update(
            created_at=datetime.datetime(2026, 9, 1, tzinfo=datetime.UTC)
        )
        new = _doc(aircraft, kind, expiry=D(2027, 9, 5), title="new")
        Document.objects.filter(pk=new.pk).update(
            created_at=datetime.datetime(2026, 12, 2, tzinfo=datetime.UTC)
        )
        # al corte la vigente era la vieja (vencida); la renovación es posterior
        assert _reasons(aircraft, as_of=TODAY)["document_expired"].since == D(
            2026, 10, 5
        )

    def test_state_without_history_is_marked_built_on_and_the_rest_cutoff(self, centre):
        aircraft = _aircraft(centre, status="damaged", insurance_expiry=D(2026, 11, 1))
        reasons = _reasons(aircraft, as_of=TODAY)
        assert reasons["airframe_damaged"].as_of == "built_on"
        assert reasons["insurance_expired"].as_of == "cutoff"

    def test_workshop_at_rebuilt_by_the_caller_is_cutoff(self, centre):
        aircraft = _aircraft(centre)
        holds = {str(aircraft.pk): grounding.Hold(since=D(2026, 11, 3))}
        result = grounding.fleet_grounding(
            [aircraft], TODAY, set(), as_of=TODAY, workshop_at=holds
        )[aircraft.pk]
        workshop = next(r for r in result if r.code == "workshop")
        assert (workshop.since, workshop.as_of) == (D(2026, 11, 3), "cutoff")

    def test_as_of_in_the_model_and_in_level_statuses(self, centre):
        from apps.maintenance.levels import level_statuses

        aircraft = _aircraft(centre)
        _overdue_level(aircraft, D(2026, 1, 10))
        _overdue_level(aircraft, D(2026, 12, 2))
        assert MaintenanceRecord.last_completed_for_level(
            aircraft, "basic"
        ).completed_date == D(2026, 12, 2)
        assert MaintenanceRecord.last_completed_for_level(
            aircraft, "basic", D(2026, 11, 30)
        ).completed_date == D(2026, 1, 10)
        (status,) = level_statuses(aircraft, TODAY, as_of=TODAY)
        assert status.state == "overdue"


class TestBatchEqualsUnitAndCost:
    def test_batch_equals_unit(self, centre, reg_type):
        fleet = [
            _aircraft(centre, 1, status="damaged"),
            _aircraft(centre, 2, insurance_expiry=None),
            _aircraft(centre, 3),
        ]
        _with_registration(fleet[0], reg_type)
        batch = grounding.fleet_grounding(fleet, TODAY, {a.pk for a in fleet})
        for aircraft in fleet:
            unit, _d, _l = grounding.aircraft_grounding(aircraft, TODAY)
            assert batch[aircraft.pk] == unit

    def _count(self, fleet):
        # el costo por aeronave de `level_statuses` ya existía y se inyecta aparte
        levels = {aircraft.pk: [] for aircraft in fleet}
        ContentType.objects.get_for_model(Aircraft)  # calienta la caché
        with CaptureQueriesContext(connection) as queries:
            grounding.fleet_grounding(fleet, TODAY, set(), levels_by_pk=levels)
        return len(queries)

    def test_the_batch_cost_does_not_grow_per_aircraft(self, centre, reg_type):
        small = [_aircraft(centre, n) for n in range(1, 3)]
        cost_small = self._count(small)
        big = small + [_aircraft(centre, n) for n in range(3, 13)]
        assert self._count(big) == cost_small
        assert cost_small <= 3
