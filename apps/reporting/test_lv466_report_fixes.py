"""LV-466: tres ajustes del informe de noviembre tras la revision de Opus.

Datos ficticios (CC801, RPA-T1). Se reutilizan las ayudas de la prueba LV-463.
"""

from datetime import date

import pytest
from django.utils import translation

from apps.compliance.models import DocumentType, NonConformity
from apps.core.testing import pin_now
from apps.registry.models import Aircraft, CostCenter
from apps.reporting.manual_case import at, document
from apps.reporting.test_lv463_fleet_incidents_collect import (
    BUILT,
    _build,
    _drone,
    _incident,
    _kpi,
    _permit,
    _reasons,
)


@pytest.fixture(autouse=True)
def december(monkeypatch):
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


class TestAnExpiredPolicyIsOneReason:
    def _insurance(self):
        return DocumentType.objects.create(
            code="liability-insurance", name="Seguro", is_insurance=True
        )

    def test_the_expired_policy_counts_once(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        Aircraft.objects.filter(pk=drone.pk).update(insurance_expiry=date(2026, 11, 20))
        _permit(site, [drone])
        document(
            self._insurance(),
            drone,
            expiry=date(2026, 11, 20),
            loaded=at(date(2026, 10, 3)),
        )

        reasons = _reasons(_build()[0], "RPA-T1")

        assert "insurance_expired" in reasons
        assert "document_expired" not in reasons

    def test_another_expired_document_is_not_a_report_reason(self, site, reg_type):
        drone = _drone(site, 1, reg_type)
        Aircraft.objects.filter(pk=drone.pk).update(insurance_expiry=date(2026, 11, 20))
        _permit(site, [drone])
        document(
            self._insurance(),
            drone,
            expiry=date(2026, 11, 20),
            loaded=at(date(2026, 10, 3)),
        )
        other = DocumentType.objects.create(code="manual-x", name="Otro")
        document(other, drone, expiry=date(2026, 11, 10), loaded=at(date(2026, 10, 3)))

        reasons = _reasons(_build()[0], "RPA-T1")

        # LV-468: solo el seguro vencido deja a un dron no operativo en el informe.
        assert "insurance_expired" in reasons
        assert "document_expired" not in reasons


class TestTheIncidentStatusAtTheCutoff:
    def _closed(self, site, closed_on, **fields):
        return _incident(
            site,
            date(2026, 11, 10),
            status=NonConformity.STATUS_CLOSED,
            closed_at=at(closed_on) if closed_on else None,
            **fields,
        )

    def test_closed_in_december_is_open_at_the_cutoff(self, site, reg_type):
        self._closed(site, date(2026, 12, 5))

        payload = _build()[0]

        assert payload["incident_log"]["rows"][0]["status"] == "open"
        assert _kpi(payload, "incidents_open") == 1

    def test_closed_before_the_cutoff_is_closed(self, site, reg_type):
        self._closed(site, date(2026, 11, 20))

        payload = _build()[0]

        assert payload["incident_log"]["rows"][0]["status"] == "closed"
        assert _kpi(payload, "incidents_open") == 0

    def test_without_closed_at_the_status_decides(self, site, reg_type):
        self._closed(site, None)

        payload = _build()[0]

        assert payload["incident_log"]["rows"][0]["status"] == "closed"
        assert _kpi(payload, "incidents_open") == 0
