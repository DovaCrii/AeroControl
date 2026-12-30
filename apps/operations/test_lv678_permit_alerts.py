"""`LV-678`: los avisos del permiso siguen su estado sin esperar al trabajo nocturno."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Alert, AlertRule
from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()


@pytest.fixture(autouse=True)
def authorization_on_file(monkeypatch):
    """La compuerta del PDF firmado no es lo que se prueba aquí."""
    monkeypatch.setattr(
        "apps.operations.views.has_dgac_authorization", lambda permit: True
    )


@pytest.fixture
def center():
    return CostCenter.objects.create(code="CC678", name="Faena", operates_flights=True)


def permit(center, number, *, status="approved", end=10, **extra):
    return FlightPermission.objects.create(
        cost_center=center,
        purpose="photogrammetry",
        status=status,
        permission_number=number,
        location="Sitio ficticio",
        area_type="unpopulated",
        valid_from=TODAY - timedelta(days=30),
        valid_until=TODAY + timedelta(days=end),
        **extra,
    )


def alert_on(subject, level=Alert.LEVEL_CRITICAL):
    rule = AlertRule.objects.get_or_create(
        name="T-30",
        defaults={
            "entity_type": "operations.flightpermission",
            "field_to_watch": "valid_until",
            "days_before_expiry": 30,
        },
    )[0]
    return Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(subject),
        object_id=subject.pk,
        watched_value=str(subject.valid_until),
        level=level,
        message="x",
    )


@pytest.fixture
def client_():
    return login_as("change_flightpermission", "delete_flightpermission")


def post(client, name, subject, **data):
    return client.post(reverse(name, args=[subject.pk]), data)


def test_approving_the_covering_permit_lowers_the_level_at_once(center, client_):
    old = permit(center, "P-1")
    alert = alert_on(old)
    new = permit(center, "P-2", status="requested", end=300)

    assert post(client_, "permission-approve", new).status_code == 302

    alert.refresh_from_db()
    assert alert.level == Alert.LEVEL_INFO
    assert alert.is_resolved is False


def test_completing_closes_at_once_and_a_correction_reopens(center, client_):
    subject = permit(center, "P-1")
    alert = alert_on(subject)

    post(client_, "permission-complete", subject)

    alert.refresh_from_db()
    assert alert.is_resolved and alert.resolution_kind == Alert.KIND_FINISHED

    response = post(
        client_, "permission-correct-status", subject, status="approved", reason="error"
    )
    assert response.status_code == 302
    alert.refresh_from_db()
    assert alert.is_resolved is False


def renewal_of(previous):
    """La renovación recién iniciada, con los avisos del anterior ya cerrados."""
    alert = alert_on(previous)
    new = permit(
        previous.cost_center, "P-2", status="requested", end=300, renews=previous
    )
    alert.resolve(reason="x", kind=Alert.KIND_RENEWAL, source=new)
    return alert, new


def test_a_denied_renewal_brings_the_notice_back(center, client_):
    previous = permit(center, "P-1")
    alert, new = renewal_of(previous)

    post(client_, "permission-deny", new)

    alert.refresh_from_db()
    assert alert.is_resolved is False
    assert alert.level == Alert.LEVEL_CRITICAL


def test_archiving_the_renewal_reopens_and_restoring_closes_again(center, client_):
    previous = permit(center, "P-1")
    alert, new = renewal_of(previous)

    post(client_, "permission-archive", new, confirm="1")

    alert.refresh_from_db()
    assert alert.is_resolved is False

    post(client_, "permission-restore", new)

    alert.refresh_from_db()
    assert alert.is_resolved and alert.resolution_kind == Alert.KIND_RENEWAL


def test_a_changed_date_does_not_reopen(center, client_):
    previous = permit(center, "P-1")
    alert, new = renewal_of(previous)
    FlightPermission.objects.filter(pk=previous.pk).update(
        valid_until=TODAY + timedelta(days=200)
    )

    post(client_, "permission-deny", new)

    alert.refresh_from_db()
    assert alert.is_resolved


def test_transition_without_permission_is_403(center):
    subject = permit(center, "P-1", status="requested")

    response = login_as().post(reverse("permission-deny", args=[subject.pk]))

    assert response.status_code == 403
