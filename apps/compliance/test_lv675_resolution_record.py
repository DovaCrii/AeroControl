"""`LV-675`: una alerta cerrada dice cómo, quién y con qué registro."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.core.testing import login_as
from apps.maintenance.models import MaintenanceRecord
from apps.registry.models import Aircraft, CostCenter

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()


@pytest.fixture
def aircraft():
    center = CostCenter.objects.create(code="CC675", name="Faena")
    return Aircraft.objects.create(registration="RPA-675", cost_center=center)


def _document(aircraft, title="Seguro antiguo"):
    doc_type = DocumentType.objects.get_or_create(
        code="cert675", defaults={"name": "Certificate", "requires_expiry": False}
    )[0]
    return Document.objects.create(
        title=title,
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        file_path="cert/old.pdf",
        issue_date=TODAY - timedelta(days=300),
        expiry_date=TODAY + timedelta(days=5),
    )


def _alert(subject, field="expiry_date"):
    rule = AlertRule.objects.get_or_create(
        name=f"Rule {field}",
        defaults={
            "entity_type": subject._meta.label_lower,
            "field_to_watch": field,
            "days_before_expiry": 30,
        },
    )[0]
    return Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(subject),
        object_id=subject.pk,
        watched_value=str(getattr(subject, field)),
        message="x",
    )


def test_replacing_a_document_records_how_who_and_with_what(
    aircraft, settings, tmp_path
):
    settings.DOCUMENTS_ROOT = str(tmp_path)
    old = _document(aircraft)
    alert = _alert(old)
    client = login_as("change_document", "view_document", "view_aircraft")

    response = client.post(
        reverse("document-replace", args=[old.pk]),
        {
            "title": "Seguro nuevo",
            "doc_type": old.doc_type_id,
            "entity_type": old.content_type_id,
            "object_id": str(aircraft.pk),
            "issue_date": TODAY,
            "file": SimpleUploadedFile(
                "new.pdf", b"%PDF-1.4\n%%EOF\n", content_type="application/pdf"
            ),
        },
    )

    assert response.status_code == 302
    new = Document.objects.get(title="Seguro nuevo")
    alert.refresh_from_db()
    assert alert.resolution_reason == gettext(
        "Replaced by a newer version (automatic closure)"
    )
    assert alert.resolution_kind == Alert.KIND_SUPERSEDED
    assert alert.resolved_by == client.user
    assert alert.resolution_source == new


def test_voiding_a_maintenance_record_leaves_a_reason(aircraft):
    record = MaintenanceRecord.objects.create(
        aircraft=aircraft,
        description="x",
        status="pending",
        scheduled_date=TODAY + timedelta(days=3),
    )
    alert = _alert(record, "scheduled_date")

    record.void()

    alert.refresh_from_db()
    assert alert.is_resolved
    assert alert.resolution_reason
    assert alert.resolution_kind == Alert.KIND_ARCHIVED


def test_reopening_clears_the_record_of_the_resolution(aircraft):
    document = _document(aircraft)
    alert = _alert(document)
    alert.resolve(reason="r", kind=Alert.KIND_SERIES, source=document)

    alert.reopen()

    alert.refresh_from_db()
    assert alert.resolution_kind == ""
    assert alert.resolved_by is None
    assert alert.resolution_source_type is None
    assert alert.resolution_source_id is None


def test_the_source_is_named_and_linked_only_for_who_may_view_it(aircraft):
    document = _document(aircraft, title="Titulo reservado")
    alert = _alert(aircraft, "created_at")
    alert.resolve(reason="r", kind=Alert.KIND_SUPERSEDED, source=document)
    url = reverse("document-detail", args=[document.pk])
    query = "?is_resolved=true"

    blind = login_as("view_alert").get(reverse("alert-list") + query)
    assert blind.status_code == 200
    html = blind.content.decode()
    assert "Titulo reservado" not in html
    assert url not in html
    assert 'class="mt-1 alert-source small"' in html

    seeing = login_as("view_alert", "view_document").get(reverse("alert-list") + query)
    html = seeing.content.decode()
    assert "Titulo reservado" in html
    assert url in html


def test_a_record_without_permission_on_alerts_is_403():
    assert login_as().get(reverse("alert-list")).status_code == 403
