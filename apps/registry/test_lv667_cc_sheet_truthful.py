"""LV-667: the cost center sheet states the condition, roster and credentials as they are."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import login_as
from apps.registry.models import (
    Aircraft,
    AircraftAssignment,
    CostCenter,
    Operator,
    OperatorAssignment,
    Qualification,
    QualificationType,
)

pytestmark = pytest.mark.django_db

PERMS = ("view_costcenter", "view_operatorassignment", "view_aircraftassignment")


def _day(offset):
    return timezone.localdate() + timedelta(days=offset)


def _cc(code="CC1"):
    return CostCenter.objects.create(code=code, name=code)


def _aircraft(registration, **extra):
    return Aircraft.objects.create(
        registration=registration,
        type="RPA",
        model="M3",
        manufacturer="DJI",
        **extra,
    )


def _operator(code, **extra):
    return Operator.objects.create(employee_id=code, full_name=code, **extra)


def _get(cc):
    return login_as(*PERMS).get(reverse("costcenter-detail", args=[cc.pk]))


def _ids(response, key, field):
    return [getattr(row, f"{field}_id") for row in response.context[key]]


@pytest.mark.parametrize("status", ["active", "damaged", "maintenance", "retired"])
def test_fleet_condition_is_the_aircraft_own_status(status):
    cc = _cc()
    aircraft = _aircraft("RPA-1", cost_center=cc, status=status)

    content = _get(cc).content.decode()
    fleet = content.split('id="tab-fleet"')[1].split("</table>")[0]

    tone = {"active": "ok", "damaged": "critical", "maintenance": "warning"}
    assert str(aircraft.get_status_display()) in fleet
    assert f"id-chip--{tone.get(status, 'neutral')}" in fleet


# (status, start offset, end offset, listed)
PERIODS = [
    ("active", -10, None, True),
    ("active", -10, 0, True),
    ("planned", 10, None, True),
    ("active", -10, -1, False),
    ("ended", -10, None, False),
    ("cancelled", -10, None, False),
]


@pytest.mark.parametrize("status,start,end,listed", PERIODS)
@pytest.mark.parametrize(
    "model,field,make,key",
    [
        (OperatorAssignment, "operator", _operator, "operator_assignments"),
        (AircraftAssignment, "aircraft", _aircraft, "aircraft_assignments"),
    ],
)
def test_tabs_list_only_current_and_upcoming(
    model, field, make, key, status, start, end, listed
):
    cc = _cc()
    resource = make("R1")
    model.objects.create(
        cost_center=cc,
        start_date=_day(start),
        end_date=None if end is None else _day(end),
        status=status,
        **{field: resource},
    )

    assert _ids(_get(cc), key, field) == ([resource.pk] if listed else [])


@pytest.mark.parametrize(
    "model,field,make,key",
    [
        (OperatorAssignment, "operator", _operator, "operator_assignments"),
        (AircraftAssignment, "aircraft", _aircraft, "aircraft_assignments"),
    ],
)
def test_direct_link_backup_is_per_resource_and_revives_nothing(
    model, field, make, key
):
    cc, other = _cc(), _cc("CC2")
    assigned, imported, finished, moved = (
        make(name) for name in ("A1", "B2", "C3", "D4")
    )
    for resource, center, end in (
        (assigned, cc, None),
        (finished, cc, _day(-1)),
        (moved, other, None),
    ):
        model.objects.create(
            cost_center=center,
            start_date=_day(-30),
            end_date=end,
            status="active",
            **{field: resource},
        )
    # A stale or imported direct link, which the assignment signal did not release.
    type(assigned).objects.filter(pk__in=[imported.pk, finished.pk, moved.pk]).update(
        cost_center=cc
    )

    assert _ids(_get(cc), key, field) == [assigned.pk, imported.pk]


def test_expired_dgac_credential_marks_the_operator():
    cc = _cc()
    lapsed = _operator("E1", cost_center=cc, credential_expiry=_day(-1))
    _operator("E2", cost_center=cc, credential_expiry=_day(0))
    _operator("E3", cost_center=cc)

    assert _get(cc).context["expired_operator_ids"] == {lapsed.pk}


def test_archived_qualification_does_not_mark_the_operator():
    cc = _cc()
    operator = _operator("E1", cost_center=cc, credential_expiry=_day(30))
    Qualification.objects.create(
        operator=operator,
        qualification_type=QualificationType.objects.create(code="rpa", name="RPA"),
        expiry_date=_day(-1),
        is_active=False,
    )

    assert _get(cc).context["expired_operator_ids"] == set()
