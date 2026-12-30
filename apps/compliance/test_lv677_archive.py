"""`LV-677`: archivar un registro cierra sus avisos; restaurarlo los reabre."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry.models import (
    Aircraft,
    CostCenter,
    Operator,
    Qualification,
    QualificationType,
)

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()
SOON = TODAY + timedelta(days=10)


@pytest.fixture
def center():
    return CostCenter.objects.create(code="CC677", name="Faena", operates_flights=True)


@pytest.fixture
def rules():
    for entity, field in (
        ("registry.aircraft", "insurance_expiry"),
        ("registry.operator", "credential_expiry"),
        ("registry.qualification", "expiry_date"),
        ("operations.flightpermission", "valid_until"),
        ("compliance.document", "expiry_date"),
    ):
        AlertRule.objects.create(
            name=entity,
            entity_type=entity,
            field_to_watch=field,
            days_before_expiry=30,
        )


def document(subject, expiry=SOON):
    doc_type = DocumentType.objects.get_or_create(
        code="cert677", defaults={"name": "Certificate"}
    )[0]
    return Document.objects.create(
        title="Cert",
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(subject),
        object_id=subject.pk,
        file_path="x.pdf",
        expiry_date=expiry,
    )


def make_aircraft(center):
    return Aircraft.objects.create(
        registration="RPA-677", cost_center=center, insurance_expiry=SOON
    )


def make_operator(center):
    return Operator.objects.create(
        employee_id="677",
        full_name="Persona Ficticia",
        cost_center=center,
        credential_expiry=SOON,
    )


def make_qualification(center):
    return Qualification.objects.create(
        operator=make_operator(center),
        qualification_type=QualificationType.objects.create(code="q677", name="Q"),
        expiry_date=SOON,
    )


def make_permit(center):
    return FlightPermission.objects.create(
        cost_center=center,
        purpose="photogrammetry",
        status="approved",
        permission_number="P-677",
        location="Sitio ficticio",
        area_type="unpopulated",
        valid_from=TODAY - timedelta(days=30),
        valid_until=SOON,
    )


CASES = {
    "aircraft": (make_aircraft, "aircraft-archive", "aircraft-restore", "aircraft"),
    "operator": (make_operator, "operator-archive", "operator-restore", "operator"),
    "qualification": (
        make_qualification,
        "qualification-archive",
        "qualification-restore",
        "qualification",
    ),
    "permit": (
        make_permit,
        "permission-archive",
        "permission-restore",
        "flightpermission",
    ),
}


def open_count():
    return Alert.objects.filter(is_resolved=False).count()


@pytest.mark.parametrize("case", CASES)
def test_archiving_closes_and_restoring_reopens(center, rules, case):
    build, archive, restore, model = CASES[case]
    record = build(center)
    # Fecha propia: la misma del permiso sería redundante (LV-476).
    document(record, SOON - timedelta(days=1))
    call_command("generate_alerts")
    before = open_count()
    assert before >= 2
    client = login_as(f"delete_{model}", f"change_{model}")

    response = client.post(
        reverse(archive, args=[record.pk]), {"confirm": "1", "reason": "x"}
    )

    assert response.status_code == 302
    closed = Alert.objects.filter(resolution_kind=Alert.KIND_ARCHIVED)
    assert closed.count() >= 2
    assert not Alert.objects.filter(object_id=record.pk, is_resolved=False).exists()
    # The nightly run does not bring back what hangs from an archived record.
    call_command("generate_alerts")
    assert not Alert.objects.filter(object_id=record.pk, is_resolved=False).exists()

    assert client.post(reverse(restore, args=[record.pk])).status_code == 302

    assert open_count() == before


def test_archiving_without_permission_is_403(center, rules):
    aircraft = make_aircraft(center)

    response = login_as().post(reverse("aircraft-archive", args=[aircraft.pk]))

    assert response.status_code == 403


def test_documents_of_an_archived_aircraft_do_not_alert(center, rules):
    aircraft = make_aircraft(center)
    document(aircraft)
    Aircraft.objects.filter(pk=aircraft.pk).update(is_active=False)

    call_command("generate_alerts")

    assert not Alert.objects.exists()


def test_the_night_covers_an_archive_made_outside_the_screens(center, rules):
    aircraft = make_aircraft(center)
    document(aircraft)
    call_command("generate_alerts")
    Aircraft.objects.filter(pk=aircraft.pk).update(is_active=False)

    call_command("generate_alerts")

    assert open_count() == 0
    assert all(a.resolution_source == aircraft for a in Alert.objects.all())


def test_rejoining_still_reopens_the_departure_closures(center, rules):
    operator = make_operator(center)
    call_command("generate_alerts")
    operator.register_departure(TODAY)
    assert open_count() == 0

    operator.rejoin()

    assert open_count() == 1
