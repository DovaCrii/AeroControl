"""LV-658: lo que no tiene centro de costo llega a Dirección, y sólo una vez."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.core.management import call_command
from django.utils import timezone
from django.utils.translation import gettext

from apps.compliance.models import Document, DocumentType
from apps.compliance.test_alert_digest import _qualification, cost_center  # noqa: F401
from apps.compliance.test_lv267_digest_fallback import _director
from apps.core.models import JobRun
from apps.registry.models import Aircraft, Operator

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _outbox(settings):
    settings.MAILERS = {
        "default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}
    }


def _soon():
    return timezone.localdate() + timedelta(days=3)


def _loose_fleet():
    """Un operador y una aeronave sin centro, con un documento de la aeronave."""
    Operator.objects.create(
        employee_id="OP-SOLO", full_name="Piloto Suelto", credential_expiry=_soon()
    )
    aircraft = Aircraft.objects.create(
        registration="CC-SOLA",
        type="Multirotor",
        model="M300",
        manufacturer="DJI",
        insurance_expiry=_soon(),
    )
    Document.objects.create(
        title="Papel de CC-SOLA",
        doc_type=DocumentType.objects.create(code="lv658", name="Papel"),
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        file_path="lv658/a.pdf",
        expiry_date=_soon(),
    )


def test_direction_receives_what_has_no_cost_center(cost_center):  # noqa: F811
    _loose_fleet()
    _director("direccion@example.test")

    call_command("send_alert_digest")

    [message] = mail.outbox
    assert message.to == ["direccion@example.test"]
    assert message.subject == gettext("AeroControl · expiries without a cost center")
    for text in ("Piloto Suelto", "CC-SOLA", "Papel de CC-SOLA"):
        assert text in message.body
    assert "1 digests, 3 items" in JobRun.objects.get().summary


def test_items_of_a_cost_center_are_not_repeated(cost_center):  # noqa: F811
    _loose_fleet()
    _director("direccion@example.test")
    qualification = _qualification(cost_center, 0, "Con faena")
    qualification.expiry_date = _soon()
    qualification.save(update_fields=["expiry_date"])

    call_command("send_alert_digest")

    bodies = {message.to[0]: message.body for message in mail.outbox}
    assert set(bodies) == {"ana@example.test", "direccion@example.test"}
    assert "Con faena" in bodies["ana@example.test"]
    assert "Con faena" not in bodies["direccion@example.test"]
    assert "CC-SOLA" not in bodies["ana@example.test"]


def test_without_direction_it_is_reported_as_skipped(db, capsys):
    _loose_fleet()

    call_command("send_alert_digest")

    assert mail.outbox == []
    assert "1 skipped" in JobRun.objects.get().summary
    assert "no cost center" in capsys.readouterr().out
