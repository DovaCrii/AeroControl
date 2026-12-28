"""LV-630: el centro de costo vigente sale de las asignaciones, y sólo de ellas."""

from datetime import timedelta
from io import StringIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.core.models import ImportBatch, JobRun
from apps.core.testing import login_as
from apps.registry.forms import (
    AircraftBulkAssignForm,
    AircraftForm,
    OperatorBulkAssignForm,
    OperatorForm,
)
from apps.registry.models import (
    Aircraft,
    AircraftAssignment,
    CostCenter,
    Operator,
    OperatorAssignment,
    ResourceMovementLog,
)
from apps.registry.services import bulk_assign_aircraft, bulk_assign_operators

pytestmark = pytest.mark.django_db


def today():
    return timezone.localdate()


def _cc(code, **kwargs):
    return CostCenter.objects.create(code=code, name=f"Site {code}", **kwargs)


def _aircraft(registration="RPA-1", **kwargs):
    return Aircraft.objects.create(
        registration=registration, model="M3E", manufacturer="DJI", type="RPA", **kwargs
    )


def _operator(employee_id="E1", **kwargs):
    return Operator.objects.create(
        employee_id=employee_id, full_name=f"Person {employee_id}", **kwargs
    )


def _assign(resource, center, start=0, end=None, status="active"):
    model = OperatorAssignment if isinstance(resource, Operator) else AircraftAssignment
    return model.objects.create(
        **{model.resource_field: resource},
        cost_center=center,
        start_date=today() + timedelta(days=start),
        end_date=None if end is None else today() + timedelta(days=end),
        status=status,
    )


def _center_of(resource):
    resource.refresh_from_db()
    return resource.cost_center


class TestFutureStart:
    def test_a_future_assignment_is_not_current_yet(self):
        plane = _aircraft()
        first, later = _cc("CC1"), _cc("CC2")
        _assign(plane, first, start=-5, end=4)
        _assign(plane, later, start=5, status="planned")
        assert _center_of(plane) == first

    def test_a_planned_assignment_whose_date_arrived_counts(self):
        plane = _aircraft()
        center = _cc("CC1")
        _assign(plane, center, start=0, status="planned")
        assert _center_of(plane) == center

    def test_a_future_assignment_does_not_erase_a_center_nobody_assigned(self):
        legacy, later = _cc("CC1"), _cc("CC2")
        plane = _aircraft(cost_center=legacy)
        _assign(plane, later, start=5, status="planned")
        assert _center_of(plane) == legacy


class TestSyncCommand:
    def _expired_and_started(self):
        first, later = _cc("CC1"), _cc("CC2")
        expired = _aircraft("RPA-1")
        row = _assign(expired, first, start=-10, end=5)
        arrived = _operator("E1")
        _assign(arrived, first, start=-10, end=5)
        future = _assign(arrived, later, start=6, status="planned")
        # Time passes without anybody saving anything.
        AircraftAssignment.objects.filter(pk=row.pk).update(
            end_date=today() - timedelta(days=1)
        )
        OperatorAssignment.objects.filter(operator=arrived).exclude(
            pk=future.pk
        ).update(end_date=today() - timedelta(days=1))
        OperatorAssignment.objects.filter(pk=future.pk).update(start_date=today())
        return expired, arrived, first, later

    def test_dry_run_reports_and_writes_nothing(self):
        expired, arrived, first, later = self._expired_and_started()
        logs = ResourceMovementLog.objects.count()
        out = StringIO()
        call_command("sync_current_assignments", "--dry-run", stdout=out)
        assert _center_of(expired) == first
        assert _center_of(arrived) == first
        assert ResourceMovementLog.objects.count() == logs
        text = out.getvalue()
        assert "[dry-run] 2 change(s)" in text
        assert "CC1 -> CC2" in text
        # Sin nombres ni matrículas: sólo identificadores y códigos.
        assert arrived.full_name not in text
        assert expired.registration not in text

    def test_it_applies_once_and_is_idempotent(self):
        expired, arrived, _first, later = self._expired_and_started()
        call_command("sync_current_assignments", stdout=StringIO())
        assert _center_of(expired) is None
        assert _center_of(arrived) == later
        logs = ResourceMovementLog.objects.count()
        out = StringIO()
        call_command("sync_current_assignments", stdout=out)
        assert "0 change(s)" in out.getvalue()
        assert ResourceMovementLog.objects.count() == logs
        run = JobRun.objects.filter(command="sync_current_assignments").first()
        assert run.result == JobRun.RESULT_OK

    def test_a_center_without_any_assignment_is_left_alone(self):
        center = _cc("CC1")
        plane = _aircraft(cost_center=center)
        call_command("sync_current_assignments", stdout=StringIO())
        assert _center_of(plane) == center


class TestOnlyMoveChangesTheCenter:
    @pytest.mark.parametrize("form_class", [AircraftForm, OperatorForm])
    def test_the_field_is_locked_when_editing(self, form_class):
        center, other = _cc("CC1"), _cc("CC2")
        resource = (
            _aircraft(cost_center=center)
            if form_class is AircraftForm
            else _operator(cost_center=center)
        )
        data = {
            name: ("" if value is None else value)
            for name, value in form_class(instance=resource).initial.items()
        }
        data["cost_center"] = str(other.pk)
        form = form_class(data=data, instance=resource)
        assert form.fields["cost_center"].disabled
        assert form.is_valid(), form.errors
        form.save()
        assert _center_of(resource) == center

    def test_creating_an_aircraft_opens_its_first_assignment(self):
        center = _cc("CC1")
        client = login_as("add_aircraft")
        response = client.post(
            reverse("aircraft-create"),
            {
                "registration": "RPA-9",
                "type": "RPA",
                "model": "M3E",
                "manufacturer": "DJI",
                "status": "active",
                "current_location": "headquarters",
                "cost_center": str(center.pk),
            },
        )
        assert response.status_code == 302, response.context["form"].errors
        plane = Aircraft.objects.get(registration="RPA-9")
        assert plane.cost_center == center
        assert plane.cc_assignments.get().cost_center == center
        assert ResourceMovementLog.objects.get(resource_id=plane.pk).movement == (
            "assigned"
        )

    def test_a_new_record_cannot_go_to_a_closed_contract(self):
        closed = _cc("CC1", contract_status=CostCenter.CONTRACT_CLOSED)
        form = OperatorForm(
            data={"employee_id": "E9", "full_name": "P", "cost_center": str(closed.pk)}
        )
        assert not form.is_valid()
        assert "cost_center" in form.errors

    @pytest.mark.parametrize(
        ("url", "header", "row", "model"),
        [
            (
                "aircraft-import",
                "registration,type,model,manufacturer,year,cost_center,status",
                "RPA-7,RPA,M3E,DJI,,CC1,active",
                Aircraft,
            ),
            (
                "operator-import",
                "employee_id,full_name,email,phone,cost_center",
                "E7,Person Seven,,,CC1",
                Operator,
            ),
        ],
    )
    def test_import_opens_assignments_and_revert_closes_them(
        self, url, header, row, model
    ):
        center = _cc("CC1")
        name = model._meta.model_name
        client = login_as(f"add_{name}", "change_importbatch")
        upload = SimpleUploadedFile("x.csv", f"{header}\n{row}\n".encode())
        response = client.post(reverse(url), {"file": upload, "apply": "1"})
        assert response.status_code == 302
        resource = model.objects.get()
        assert resource.cost_center == center
        assignment = resource.cc_assignments.get()
        assert assignment.is_active
        batch = ImportBatch.objects.get()
        response = client.post(
            reverse("costcenter-import-revert", args=[batch.pk]), HTTP_HX_REQUEST="true"
        )
        assert response.status_code == 204
        assignment.refresh_from_db()
        assert not assignment.is_active


class TestBulk:
    def test_operator_batch_refuses_a_closed_contract(self):
        closed = _cc("CC1", contract_status=CostCenter.CONTRACT_CLOSED)
        form = OperatorBulkAssignForm(
            data={
                "cost_center": str(closed.pk),
                "operators": [str(_operator().pk)],
                "status": "active",
            }
        )
        assert not form.is_valid()
        assert "cost_center" in form.errors

    @pytest.mark.parametrize(
        "form_class", [OperatorBulkAssignForm, AircraftBulkAssignForm]
    )
    def test_the_batch_does_not_offer_states_that_leave_nothing_assigned(
        self, form_class
    ):
        offered = {value for value, _label in form_class().fields["status"].choices}
        assert offered == {"planned", "active"}

    def test_the_view_says_how_many_moved(self):
        center = _cc("CC1")
        here, elsewhere = _operator("E1"), _operator("E2")
        _assign(here, center, start=-2)
        client = login_as("add_operatorassignment")
        response = client.post(
            reverse("operatorassignment-create"),
            {
                "cost_center": str(center.pk),
                "operators": [str(here.pk), str(elsewhere.pk)],
                "status": "active",
            },
            follow=True,
        )
        texts = [str(m) for m in response.context["messages"]]
        assert any(t.startswith(("Moved: 1.", "Movidos: 1.")) for t in texts), texts

    @pytest.mark.parametrize(
        ("make", "service", "keyword"),
        [
            (_aircraft, bulk_assign_aircraft, "aircraft"),
            (_operator, bulk_assign_operators, "operators"),
        ],
    )
    def test_a_future_assignment_closed_today_never_ends_before_it_starts(
        self, make, service, keyword
    ):
        first, planned, target = _cc("CC1"), _cc("CC2"), _cc("CC3")
        resource = make()
        _assign(resource, first, start=-5, end=4)
        future = _assign(resource, planned, start=10, status="planned")
        service(
            **{keyword: [resource]},
            cost_center=target,
            status="active",
            purpose="",
            purpose_detail="",
            user=None,
        )
        future.refresh_from_db()
        assert future.status == "cancelled"
        assert future.end_date >= future.start_date
        assert _center_of(resource) == target
