"""`LV-676`: la bandeja, el panel y el correo avisan solo de lo que sigue vigente."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.assistant.tools import _expiring_company_documents
from apps.compliance.alerts import renewed_series_document_ids
from apps.compliance.expirations import upcoming_expirations
from apps.compliance.models import (
    Alert,
    AlertRule,
    Document,
    DocumentType,
    MissionReview,
)
from apps.compliance.series import without_renewed
from apps.core.testing import login_as
from apps.maintenance.models import MaintenanceRecord
from apps.registry.models import Aircraft, CostCenter

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()
JAC = "jac-insurance-approval"
INSPECTION = "drone-inspection"


def days(n):
    return TODAY + timedelta(days=n)


@pytest.fixture
def aircraft():
    center = CostCenter.objects.create(
        code="CC676", name="Faena", operates_flights=True
    )
    return Aircraft.objects.create(registration="RPA-676", cost_center=center)


@pytest.fixture
def rule():
    return AlertRule.objects.create(
        name="Documentos",
        entity_type="compliance.document",
        field_to_watch="expiry_date",
        days_before_expiry=30,
    )


def doc(aircraft, code, expiry, **extra):
    doc_type = DocumentType.objects.get_or_create(code=code, defaults={"name": code})[0]
    return Document.objects.create(
        title=f"{code} {expiry}",
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        file_path="x.pdf",
        expiry_date=expiry,
        **extra,
    )


def alert_on(rule, subject, value):
    return Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(subject),
        object_id=subject.pk,
        watched_value=str(value),
        message="x",
    )


def open_ids():
    return set(
        Alert.objects.filter(is_resolved=False).values_list("object_id", flat=True)
    )


def panel_ids():
    return {item["url"] for item in upcoming_expirations(TODAY, days(30))}


def url(document):
    return reverse("document-detail", args=[document.pk])


def test_an_old_version_does_not_alert(aircraft, rule):
    doc(aircraft, "cert676", days(10), is_current_version=False)

    call_command("generate_alerts")

    assert not Alert.objects.exists()


def test_the_night_closes_the_alert_of_an_old_version(aircraft, rule):
    old = doc(aircraft, "cert676", days(10))
    alert = alert_on(rule, old, old.expiry_date)
    Document.objects.filter(pk=old.pk).update(is_current_version=False)

    call_command("generate_alerts")

    alert.refresh_from_db()
    assert alert.is_resolved and alert.resolution_kind == Alert.KIND_SUPERSEDED


@pytest.mark.parametrize("code", [JAC, INSPECTION])
def test_a_renewed_expired_series_document_is_silent_everywhere(aircraft, rule, code):
    old = doc(aircraft, code, days(-5))
    doc(aircraft, code, days(200))

    call_command("generate_alerts")

    assert not Alert.objects.exists()
    assert url(old) not in panel_ids()


def test_two_expired_series_documents_still_alert(aircraft, rule):
    first = doc(aircraft, INSPECTION, days(-5))
    second = doc(aircraft, INSPECTION, days(-2))

    call_command("generate_alerts")

    assert open_ids() == {first.pk, second.pk}
    assert {url(first), url(second)} <= panel_ids()


def test_a_type_outside_the_series_is_unchanged(aircraft, rule):
    old = doc(aircraft, "cert676", days(-5))
    doc(aircraft, "cert676", days(200))

    call_command("generate_alerts")

    assert open_ids() == {old.pk}


def test_the_query_and_without_renewed_agree(aircraft):
    documents = [
        doc(aircraft, JAC, days(-5)),
        doc(aircraft, JAC, days(100)),
        doc(aircraft, INSPECTION, days(-9)),
        doc(aircraft, "aircraft-registration", days(-9)),
        doc(aircraft, "aircraft-registration", None),
        doc(aircraft, "cert676", days(-9)),
        doc(aircraft, "cert676", days(100)),
    ]

    dropped = {d.pk for d in documents} - {
        d.pk for d in without_renewed(documents, TODAY)
    }

    assert dropped == {row["pk"] for row in renewed_series_document_ids(TODAY)}
    assert len(dropped) == 2


def test_uploading_the_new_series_document_closes_the_notice_at_once(aircraft, rule):
    old = doc(aircraft, INSPECTION, days(20))
    alert = alert_on(rule, old, old.expiry_date)

    new = doc(aircraft, INSPECTION, days(380))

    alert.refresh_from_db()
    assert alert.is_resolved
    assert alert.resolution_kind == Alert.KIND_SERIES
    assert alert.resolution_source == new
    call_command("generate_alerts")
    assert open_ids() == set()


def test_a_second_live_jac_resolution_may_be_an_extension(aircraft, rule):
    old = doc(aircraft, JAC, days(20))
    alert = alert_on(rule, old, old.expiry_date)

    doc(aircraft, JAC, days(380))
    call_command("generate_alerts")

    alert.refresh_from_db()
    assert alert.is_resolved is False


def test_archiving_the_newer_document_reopens_the_older_notice(aircraft, rule):
    old = doc(aircraft, INSPECTION, days(20))
    alert = alert_on(rule, old, old.expiry_date)
    new = doc(aircraft, INSPECTION, days(380))
    client = login_as("delete_document", "view_document")

    assert client.post(reverse("document-delete", args=[new.pk])).status_code == 302

    alert.refresh_from_db()
    assert alert.is_resolved is False


def test_the_assistant_list_uses_the_series_rule(aircraft):
    doc(aircraft, INSPECTION, days(-5))
    doc(aircraft, INSPECTION, days(200))
    client = login_as("view_document", "view_aircraft")

    result = _expiring_company_documents(client.user, {"days": 30})

    assert "drone-inspection" not in str(result)


def test_a_new_date_inside_the_window_leaves_one_open_alert(aircraft):
    AlertRule.objects.create(
        name="Seguro",
        entity_type="registry.aircraft",
        field_to_watch="insurance_expiry",
        days_before_expiry=30,
    )
    aircraft.insurance_expiry = days(5)
    aircraft.save()
    call_command("generate_alerts")
    aircraft.insurance_expiry = days(20)
    aircraft.save()
    call_command("generate_alerts")

    assert list(
        Alert.objects.filter(is_resolved=False).values_list("watched_value", flat=True)
    ) == [str(days(20))]

    # Back to the first date: that alert returns instead of leaving silence.
    aircraft.insurance_expiry = days(5)
    aircraft.save()
    call_command("generate_alerts")

    assert list(
        Alert.objects.filter(is_resolved=False).values_list("watched_value", flat=True)
    ) == [str(days(5))]


def test_rescheduling_a_maintenance_closes_its_alert(aircraft):
    record = MaintenanceRecord.objects.create(
        aircraft=aircraft,
        description="x",
        status="pending",
        scheduled_date=days(5),
    )
    rule = AlertRule.objects.create(
        name="Mantención",
        entity_type="maintenance.maintenancerecord",
        field_to_watch="scheduled_date",
        days_before_expiry=30,
    )
    alert = alert_on(rule, record, record.scheduled_date)

    record.scheduled_date = days(60)
    record.save()

    alert.refresh_from_db()
    assert alert.is_resolved


def test_mission_review_and_assessment_are_wired():
    from django.db.models.signals import post_save

    from apps.registry.models import KnowledgeAssessment

    for model in (MissionReview, KnowledgeAssessment):
        names = [r.__name__ for r in post_save._live_receivers(model)[0]]
        assert "resolve_alerts_when_watched_date_is_renewed" in names
