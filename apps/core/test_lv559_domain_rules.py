"""LV-559: things that could not have happened are no longer recorded."""

from datetime import date, time, timedelta

import pytest
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import (
    Alert,
    AlertRule,
    Deliverable,
    Document,
    DocumentType,
    MonthlyComplianceReview,
    NonConformity,
)
from apps.maintenance.models import MaintenanceRecord
from apps.operations.forms import FlightRecordForm
from apps.operations.models import FlightPermission, FlightRecord, FlightRequest
from apps.registry.forms import AircraftBulkAssignForm, QualificationForm
from apps.registry.models import (
    Aircraft,
    AircraftAssignment,
    Assignment,
    CostCenter,
    Operator,
    Qualification,
    QualificationType,
)
from apps.reporting.models import ReportRun

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()


@pytest.fixture
def admin(client):
    user = User.objects.create_superuser("root-559", password="pw")  # nosec B106
    client.force_login(user)
    return client


@pytest.fixture
def centre():
    return CostCenter.objects.create(code="C559", name="Centre")


@pytest.fixture
def pilot(centre):
    return Operator.objects.create(
        employee_id="P559", full_name="Pilot", cost_center=centre
    )


@pytest.fixture
def aircraft(centre):
    return _aircraft("RPA-559", centre)


def _aircraft(registration, centre, **extra):
    return Aircraft.objects.create(
        registration=registration,
        type="RPA",
        model="M",
        manufacturer="Maker",
        cost_center=centre,
        **extra,
    )


def _permit(centre, status=FlightPermission.STATUS_APPROVED, number="P-559"):
    return FlightPermission.objects.create(
        cost_center=centre,
        permission_number=number,
        purpose="photogrammetry",
        status=status,
        location="Site",
        valid_from=TODAY - timedelta(days=10),
        valid_until=TODAY + timedelta(days=10),
    )


def _flight_data(permit, aircraft, pilot, **changes):
    data = {
        "permission": permit.pk,
        "actual_date": TODAY.isoformat(),
        "departure_time": "09:00",
        "arrival_time": "10:00",
        "pilot": pilot.pk,
        "aircraft": aircraft.pk,
    }
    data.update(changes)
    return data


@pytest.fixture
def permit(centre, aircraft, pilot):
    permit = _permit(centre)
    permit.operators.add(pilot)
    permit.aircraft_fleet.add(aircraft)
    return permit


def _record(permit, aircraft, pilot, day=TODAY):
    return FlightRecord.objects.create(
        permission=permit,
        actual_date=day,
        departure_time=time(9, 0),
        arrival_time=time(10, 0),
        pilot=pilot,
        aircraft=aircraft,
    )


@pytest.mark.parametrize("status", ["requested", "denied"])
def test_no_flight_against_an_unapproved_permit(centre, aircraft, pilot, status):
    permit = _permit(centre, status=status)
    permit.operators.add(pilot)
    permit.aircraft_fleet.add(aircraft)
    form = FlightRecordForm(_flight_data(permit, aircraft, pilot))
    assert not form.is_valid()
    assert "permission" in form.errors


def test_no_flight_in_the_future(permit, aircraft, pilot):
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    form = FlightRecordForm(_flight_data(permit, aircraft, pilot, actual_date=tomorrow))
    assert not form.is_valid()
    assert "actual_date" in form.errors


def test_the_same_flight_is_not_recorded_twice(permit, aircraft, pilot):
    _record(permit, aircraft, pilot)
    form = FlightRecordForm(_flight_data(permit, aircraft, pilot))
    assert not form.is_valid()
    assert form.non_field_errors()


def test_a_retired_aircraft_takes_no_new_flight(permit, aircraft, pilot):
    aircraft.status = "retired"
    aircraft.save()
    record = FlightRecord(
        permission=permit,
        actual_date=TODAY,
        departure_time=time(9, 0),
        arrival_time=time(10, 0),
        pilot=pilot,
        aircraft=aircraft,
    )
    with pytest.raises(ValidationError) as error:
        record.full_clean()
    assert "aircraft" in error.value.message_dict


def test_an_old_flight_stays_editable(centre, permit, aircraft, pilot):
    """Stored before the rules: denied permit and a duplicate of another row."""
    first = _record(permit, aircraft, pilot)
    _record(permit, aircraft, pilot)
    permit.status = "denied"
    permit.save()
    aircraft.status = "retired"
    aircraft.save()
    first.refresh_from_db()
    first.notes = "checked"
    first.full_clean()


def test_a_validated_deliverable_is_not_edited(admin, centre):
    item = Deliverable.objects.create(
        title="Signed", cost_center=centre, status=Deliverable.STATUS_VALIDATED
    )
    url = reverse("deliverable-update", args=[item.pk])
    response = admin.post(
        url, {"title": "Changed", "cost_center": centre.pk}, follow=True
    )
    assert response.redirect_chain
    item.refresh_from_db()
    assert item.title == "Signed"
    detail = admin.get(reverse("deliverable-detail", args=[item.pk]))
    assert f'href="{url}"'.encode() not in detail.content
    item.title = "Changed"
    with pytest.raises(ValidationError):
        item.full_clean()


@pytest.mark.parametrize(
    "field,value",
    [
        ("gsd_achieved_cm", "-1"),
        ("rmse_z_cm", "-0.5"),
        ("coverage_pct", "500"),
        ("overlap_pct", "-3"),
    ],
)
def test_impossible_quality_figures_are_rejected(centre, field, value):
    item = Deliverable(title="D", cost_center=centre, **{field: value})
    with pytest.raises(ValidationError) as error:
        item.full_clean()
    assert field in error.value.message_dict


def test_rejecting_twice_opens_one_finding(admin, centre):
    item = Deliverable.objects.create(title="D", cost_center=centre)
    url = reverse("deliverable-reject", args=[item.pk])
    admin.post(url, {"reason": "bad overlap"})
    opened = NonConformity.objects.count()
    assert opened == 1
    admin.post(url, {"reason": "again"})
    assert NonConformity.objects.count() == opened


def _finding(centre, **extra):
    data = {
        "title": "NC",
        "source": NonConformity.SOURCE_AUDIT_FINDING,
        "cost_center": centre,
        "description": "What happened",
    }
    data.update(extra)
    return NonConformity(**data)


def test_a_closed_finding_keeps_cause_and_action(centre):
    finding = _finding(
        centre,
        status=NonConformity.STATUS_CLOSED,
        root_cause="cause",
        corrective_action="action",
    )
    finding.save()
    finding.root_cause = " "
    finding.corrective_action = ""
    with pytest.raises(ValidationError) as error:
        finding.full_clean()
    assert set(error.value.message_dict) == {"root_cause", "corrective_action"}


def test_finding_dates_have_to_be_possible(centre):
    future = _finding(centre, detected_on=TODAY + timedelta(days=100))
    with pytest.raises(ValidationError) as error:
        future.full_clean()
    assert "detected_on" in error.value.message_dict
    early = _finding(centre, detected_on=TODAY, reported_to_dgac_at=date(1990, 1, 1))
    with pytest.raises(ValidationError) as error:
        early.full_clean()
    assert "reported_to_dgac_at" in error.value.message_dict


def test_a_maintenance_completion_date_has_to_be_possible(aircraft):
    for wrong in (TODAY + timedelta(days=400), date(1900, 1, 1)):
        record = MaintenanceRecord(
            aircraft=aircraft, description="x", completed_date=wrong
        )
        with pytest.raises(ValidationError) as error:
            record.clean()
        assert "completed_date" in error.value.message_dict


def _job(aircraft, status="pending"):
    record = MaintenanceRecord.objects.create(aircraft=aircraft, description="x")
    record.status = status
    record.save()
    return record


def test_a_retired_aircraft_does_not_come_back_from_the_workshop(aircraft):
    aircraft.status = "retired"
    aircraft.save()
    record = _job(aircraft, "sent")
    for status in ("in_transit", "completed"):
        record.status = status
        record.save()
    aircraft.refresh_from_db()
    assert aircraft.status == "retired"


def test_an_incident_does_not_revive_a_retired_aircraft(admin, aircraft):
    aircraft.status = "retired"
    aircraft.save()
    admin.post(reverse("aircraft-report-incident", args=[aircraft.pk]))
    aircraft.refresh_from_db()
    assert aircraft.status == "retired"
    assert not MaintenanceRecord.objects.filter(aircraft=aircraft).exists()


def test_the_aircraft_stays_while_another_job_is_in_the_workshop(aircraft):
    first = _job(aircraft, "sent")
    _job(aircraft, "sent")
    first.status = "in_transit"
    first.save()
    first.status = "completed"
    first.save()
    aircraft.refresh_from_db()
    assert aircraft.status == "maintenance"


def test_archiving_an_aircraft_warns_about_open_maintenance(admin, aircraft):
    _job(aircraft)
    response = admin.post(reverse("aircraft-archive", args=[aircraft.pk]), follow=True)
    levels = [message.level_tag for message in response.context["messages"]]
    assert "warning" in levels


def _document(centre, **extra):
    doc_type = DocumentType.objects.create(name="Policy", code="pol-559")
    return Document.objects.create(
        content_type=ContentType.objects.get_for_model(CostCenter),
        object_id=centre.pk,
        doc_type=doc_type,
        title="Doc",
        file_path="x.pdf",
        **extra,
    )


def test_archiving_a_document_closes_its_alert(admin, centre):
    document = _document(centre, expiry_date=TODAY)
    rule = AlertRule.objects.create(
        name="docs-559", entity_type="document", field_to_watch="expiry_date"
    )
    alert = Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(Document),
        object_id=document.pk,
        message="expiring",
    )
    admin.post(reverse("document-delete", args=[document.pk]))
    alert.refresh_from_db()
    assert alert.is_resolved


def test_a_document_cannot_expire_before_it_is_issued(centre):
    document = _document(centre)
    document.issue_date = TODAY
    document.expiry_date = TODAY - timedelta(days=1)
    with pytest.raises(ValidationError) as error:
        document.full_clean()
    assert "expiry_date" in error.value.message_dict


def test_qualification_dates_and_duplicates(pilot):
    kind = QualificationType.objects.create(name="Kind", code="k559")
    data = {
        "operator": pilot.pk,
        "qualification_type": kind.pk,
        "issue_date": "2026-01-01",
        "expiry_date": "2025-01-01",
    }
    form = QualificationForm(data)
    assert not form.is_valid()
    assert "expiry_date" in form.errors
    Qualification.objects.create(operator=pilot, qualification_type=kind)
    duplicate = QualificationForm({"operator": pilot.pk, "qualification_type": kind.pk})
    assert not duplicate.is_valid()
    assert duplicate.non_field_errors()


def test_leaving_the_company_closes_the_aircraft_pairing(pilot, aircraft, centre):
    pair = Assignment.objects.create(
        operator=pilot,
        aircraft=aircraft,
        cost_center=centre,
        status="confirmed",
        start_date=TODAY - timedelta(days=30),
    )
    pilot.close_open_assignments(TODAY)
    pair.refresh_from_db()
    assert pair.status == "completed"
    assert pair.end_date == TODAY


def test_no_departure_in_1900():
    with pytest.raises(ValidationError) as error:
        Operator.validate_departure(date(1900, 1, 1))
    assert "left_company_on" in error.value.message_dict


def test_no_new_assignment_to_a_closed_contract(centre, aircraft):
    closed = CostCenter.objects.create(
        code="OLD", name="Old", contract_status=CostCenter.CONTRACT_CLOSED
    )
    item = AircraftAssignment(
        aircraft=aircraft, cost_center=closed, status="active", start_date=TODAY
    )
    with pytest.raises(ValidationError) as error:
        item.full_clean()
    assert "cost_center" in error.value.message_dict
    form = AircraftBulkAssignForm(
        {"aircraft": [aircraft.pk], "cost_center": closed.pk, "status": "active"}
    )
    assert not form.is_valid()
    assert "cost_center" in form.errors


def test_bulk_assignment_does_not_offer_retired_aircraft(aircraft, centre):
    old = _aircraft("RPA-OLD", centre, status="retired")
    offered = AircraftBulkAssignForm().fields["aircraft"].queryset
    assert aircraft in offered
    assert old not in offered


def test_impossible_aircraft_figures_are_rejected(aircraft):
    aircraft.year = 9999
    aircraft.max_takeoff_weight_kg = -1
    aircraft.basic_weight_kg = -2
    with pytest.raises(ValidationError) as error:
        aircraft.full_clean()
    assert {"year", "max_takeoff_weight_kg", "basic_weight_kg"} <= set(
        error.value.message_dict
    )


def test_an_old_impossible_year_does_not_block_other_edits(aircraft):
    Aircraft.objects.filter(pk=aircraft.pk).update(year=9999)
    aircraft.refresh_from_db()
    aircraft.notes = "edited"
    aircraft.full_clean()


def test_a_filed_request_is_not_edited_by_url(admin, centre):
    item = FlightRequest.objects.create(
        cost_center=centre,
        title="Filed",
        status=FlightRequest.STATUS_CLOSED,
        center_lat=0,
        center_lon=0,
        radius_m=100,
    )
    response = admin.get(reverse("flight-request-update", args=[item.pk]))
    assert response.status_code == 302


@pytest.mark.parametrize("period", ["2099-01", "1900-01"])
def test_monthly_close_rejects_impossible_months(admin, centre, period):
    response = admin.post(
        reverse("monthly-close-mark"),
        {"status": "completed", "period": period, "cost_center": centre.pk},
    )
    assert response.status_code == 400
    assert not MonthlyComplianceReview.objects.exists()


@pytest.mark.parametrize("period", ["abc", "2026-13"])
def test_a_bad_period_freezes_no_report(admin, period):
    admin.post(reverse("monthly-report-draft"), {"period": period})
    assert not ReportRun.objects.exists()
