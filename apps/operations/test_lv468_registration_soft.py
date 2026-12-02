"""LV-468: el certificado de inscripción de la aeronave no se exige mientras
`ENFORCE_AIRCRAFT_REGISTRATION` esté apagado (por defecto).

Problema visto en producción tras LV-462: 9 de 13 drones salían «no operativos» en el
informe de noviembre, y «¿Puedo volar?» los bloqueaba, solo porque el certificado
(`aircraft-registration`) aún no está cargado. Lo que se afirma:

- apagado: no hay motivo `registration_missing`, la aeronave es operativa, «¿Puedo
  volar?» y el asistente lo muestran como AVISO (no bloqueo), el informe no lo cuenta
  como no operativo y lo cuenta aparte con una nota; los otros motivos siguen igual;
- encendido: todo se comporta como en LV-462 (bloquea, cuenta, sin llave nueva).

Datos ficticios (CC8xx, RPA-T…); fechas fijas.
"""

import datetime

import pytest
from django.contrib.contenttypes.models import ContentType
from django.utils import translation

from apps.compliance.models import Document, DocumentType
from apps.core.testing import pin_now
from apps.operations import grounding
from apps.operations.readiness import _check_aircraft, check_aircraft_for_assistant
from apps.registry.models import Aircraft, CostCenter
from apps.reporting import fleet as fleet_module, invariants
from apps.reporting.builder import build
from apps.reporting.manual_case import CUTOFF, PERIOD
from apps.reporting.test_lv463_fleet_incidents_collect import _permit

D = datetime.date
TODAY = D(2026, 11, 30)
FAR = TODAY + datetime.timedelta(days=300)
BUILT = datetime.datetime(2026, 12, 1, 15, 0, tzinfo=datetime.UTC)


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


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


@pytest.fixture
def on(settings):
    settings.ENFORCE_AIRCRAFT_REGISTRATION = True


def _aircraft(centre, n=1):
    return Aircraft.objects.create(
        registration=f"RPA-T{n}",
        type="RPA",
        model="Zeta 468",
        manufacturer="Test",
        cost_center=centre,
        insurance_expiry=FAR,
    )


def _certificate(aircraft, reg_type):
    return Document.objects.create(
        title="inscripcion",
        doc_type=reg_type,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        issue_date=D(2026, 1, 1),
        file_path=f"a/{aircraft.pk}/inscripcion.pdf",
    )


def _codes(aircraft):
    return {
        r.code
        for r in grounding.fleet_grounding([aircraft], TODAY, {aircraft.pk})[
            aircraft.pk
        ]
    }


def _labels(items):
    return {str(item.label) for item in items}


def test_the_switch_is_off_by_default(settings):
    assert settings.ENFORCE_AIRCRAFT_REGISTRATION is False


class TestSwitchOff:
    def test_a_missing_certificate_is_not_a_reason(self, centre, reg_type):
        aircraft = _aircraft(centre)
        assert "registration_missing" not in _codes(aircraft)
        reasons, _docs, _levels = grounding.aircraft_grounding(aircraft, TODAY)
        assert "registration_missing" not in {r.code for r in reasons}

    def test_can_i_fly_warns_but_does_not_block(self, centre, reg_type):
        check = _check_aircraft(_aircraft(centre), TODAY)
        assert "Registration certificate" not in _labels(check.blockers)
        warning = next(
            w for w in check.warnings if str(w.label) == "Registration certificate"
        )
        assert str(warning.detail) == (
            "No registration certificate is on file for this aircraft."
        )

    def test_the_assistant_gets_a_warning_not_a_blocker(self, centre, reg_type):
        data = check_aircraft_for_assistant(_aircraft(centre), TODAY)
        assert "registration" not in {b["item"] for b in data["blockers"]}
        warning = next(w for w in data["warnings"] if w["item"] == "registration")
        assert warning["flag"] == "missing"

    def test_with_the_certificate_there_is_no_warning(self, centre, reg_type):
        aircraft = _aircraft(centre)
        _certificate(aircraft, reg_type)
        check = _check_aircraft(aircraft, TODAY)
        assert "Registration certificate" not in _labels(check.warnings)
        assert "Registration certificate" not in _labels(check.blockers)

    def test_without_the_type_there_is_no_warning_either(self, centre):
        DocumentType.objects.filter(code="aircraft-registration").delete()
        check = _check_aircraft(_aircraft(centre), TODAY)
        assert "Registration certificate" not in _labels(
            check.warnings + check.blockers
        )

    def test_the_other_reasons_still_block(self, centre, reg_type):
        aircraft = _aircraft(centre)
        aircraft.insurance_expiry = D(2026, 11, 1)
        aircraft.save()
        assert "insurance_expired" in _codes(aircraft)
        check = _check_aircraft(aircraft, TODAY)
        assert check.blockers  # el seguro vencido sigue bloqueando


class TestSwitchOn:
    def test_a_missing_certificate_is_a_reason_again(self, centre, reg_type, on):
        aircraft = _aircraft(centre)
        assert "registration_missing" in _codes(aircraft)

    def test_can_i_fly_blocks_again(self, centre, reg_type, on):
        check = _check_aircraft(_aircraft(centre), TODAY)
        assert "Registration certificate" in _labels(check.blockers)
        assert "Registration certificate" not in _labels(check.warnings)

    def test_the_assistant_blocks_again(self, centre, reg_type, on):
        data = check_aircraft_for_assistant(_aircraft(centre), TODAY)
        assert "registration" in {b["item"] for b in data["blockers"]}
        assert "registration" not in {w["item"] for w in data["warnings"]}

    def test_with_the_certificate_it_is_clean(self, centre, reg_type, on):
        aircraft = _aircraft(centre)
        _certificate(aircraft, reg_type)
        assert "registration_missing" not in _codes(aircraft)


class TestReport:
    """El informe (`apps.reporting.fleet`) usa una lista blanca: solo seguro, servicio
    técnico y daño/baja dejan a un dron «no operativo» (decisión del usuario, LV-468)."""

    @pytest.fixture(autouse=True)
    def december(self, monkeypatch):
        pin_now(monkeypatch, BUILT)

    def _build(self):
        payload, _missing = build(PERIOD, cutoff=CUTOFF)
        return payload

    def _drone(self, centre, n, **fields):
        from apps.reporting.manual_case import aircraft

        item = aircraft(f"RPA-T{n}", centre)
        Aircraft.objects.filter(pk=item.pk).update(
            **{"insurance_expiry": FAR, **fields}
        )
        return item

    def _rows(self, payload):
        return {r["registration"]: r for r in payload["fleet_status"]["rows"]}

    @pytest.mark.parametrize("enforced", [False, True])
    def test_a_missing_certificate_never_grounds_a_drone_in_the_report(
        self, centre, reg_type, settings, enforced
    ):
        settings.ENFORCE_AIRCRAFT_REGISTRATION = enforced
        drone = self._drone(centre, 1)
        _permit(centre, [drone])
        payload = self._build()

        row = self._rows(payload)["RPA-T1"]
        assert row["operational"] is True and row["reasons"] == []
        assert payload["kpis"]["aircraft_not_operational"]["value"] == 0
        assert "registration_missing_count" not in payload["fleet_status"]
        assert invariants.violations(payload) == []

    def test_the_other_families_are_not_report_reasons(self, centre, reg_type):
        """Nivel vencido, documento vencido, sin permiso y sin faena: nada de eso."""
        from apps.reporting.manual_case import at, document

        a = self._drone(centre, 1)  # sin permiso
        b = self._drone(centre, 2)  # documento vencido
        c = self._drone(centre, 3)  # sin faena
        Aircraft.objects.filter(pk=c.pk).update(cost_center=None)
        other = DocumentType.objects.create(code="x-468", name="Otro")
        document(other, b, expiry=D(2026, 11, 10), loaded=at(D(2026, 10, 3)))
        _permit(centre, [b])
        payload = self._build()

        rows = self._rows(payload)
        assert all(r["operational"] and not r["reasons"] for r in rows.values())
        assert payload["kpis"]["aircraft_not_operational"]["value"] == 0
        assert a.registration in payload["cost_centres"][0]["fleet_uncovered"]

    def test_insurance_workshop_and_damage_still_ground(self, centre):
        expired = self._drone(centre, 1, insurance_expiry=D(2026, 11, 1))
        missing = self._drone(centre, 2, insurance_expiry=None)
        damaged = self._drone(centre, 3, status="damaged")
        retired = self._drone(centre, 4, status="retired")
        maintenance = self._drone(centre, 5, status="maintenance")
        healthy = self._drone(centre, 6)
        _permit(centre, [expired, missing, damaged, retired, maintenance, healthy])
        payload = self._build()

        rows = self._rows(payload)
        codes = {k: {r["code"] for r in v["reasons"]} for k, v in rows.items()}
        assert "insurance_expired" in codes["RPA-T1"]
        assert "insurance_missing" in codes["RPA-T2"]
        assert "airframe_damaged" in codes["RPA-T3"]
        assert "airframe_maintenance" in codes["RPA-T5"]
        assert all(c <= fleet_module.REPORT_GROUNDING_CODES for c in codes.values())
        assert rows["RPA-T6"]["operational"] is True

    def test_covered_means_operational_and_named_by_a_permit(self, centre):
        ok = self._drone(centre, 1)
        lapsed = self._drone(centre, 2, insurance_expiry=D(2026, 11, 1))
        bare = self._drone(centre, 3)
        _permit(centre, [ok, lapsed])
        payload = self._build()

        group = payload["cost_centres"][0]
        assert group["fleet_total"] == 3
        assert group["fleet_covered"] == 1  # solo `ok`: operativo Y nombrado
        assert group["fleet_uncovered"] == [bare.registration]
        assert payload["kpis"]["aircraft_not_operational"]["value"] == 1


def test_the_grounding_layer_still_reports_everything(centre, reg_type, settings):
    """La lista blanca es solo del informe: `grounding` sigue dando `no_permit` etc."""
    settings.ENFORCE_AIRCRAFT_REGISTRATION = True
    aircraft = _aircraft(centre)
    codes = {
        r.code for r in grounding.fleet_grounding([aircraft], TODAY, set())[aircraft.pk]
    }
    assert {"registration_missing", "no_permit"} <= codes
