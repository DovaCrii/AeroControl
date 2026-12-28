"""LV-631: the assignment screens say which equipment and where it is.

Move, release and locate without the full record; every one of them guarded by
permission and tenant. All data is fictitious.
"""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.registry.models import (
    Aircraft,
    AircraftAssignment,
    CostCenter,
    Operator,
    OperatorAssignment,
    ResourceMovementLog,
)
from apps.maintenance.models import MaintenanceRecord, WorkshopIntake

pytestmark = pytest.mark.django_db

MOVE = ("add_aircraftassignment", "change_aircraftassignment")


def _today():
    return timezone.localdate()


@pytest.fixture
def centers():
    return (
        CostCenter.objects.create(code="CC901", name="Faena Demo Norte"),
        CostCenter.objects.create(code="CC902", name="Faena Demo Sur"),
    )


def _aircraft(registration="RPA-9001", **kwargs):
    return Aircraft.objects.create(
        registration=registration,
        model="Matrice 300",
        serial_number=f"DEMO-{registration}",
        **kwargs,
    )


def _assign(aircraft, center, days_ago=10, **kwargs):
    kwargs.setdefault("status", "active")
    return AircraftAssignment.objects.create(
        aircraft=aircraft,
        cost_center=center,
        start_date=_today() - timedelta(days=days_ago),
        **kwargs,
    )


def _move_data(aircraft, center, **kwargs):
    data = {
        "resource": [str(aircraft.pk)],
        "cost_center": str(center.pk),
        "date": _today().isoformat(),
        "reason": "Relevo de prueba",
        "location": "headquarters",
        "location_site": "",
    }
    data.update(kwargs)
    return data


# ---------------------------------------------------------------- model ----


def test_set_location_logs_the_change_and_keeps_the_cost_center(centers):
    north, south = centers
    aircraft = _aircraft(cost_center=north)

    assert aircraft.set_location("on_site", south) is True
    assert aircraft.set_location("on_site", south) is False

    aircraft.refresh_from_db()
    assert (aircraft.current_site, aircraft.cost_center) == (south, north)
    assert ResourceMovementLog.objects.filter(movement="location_changed").count() == 1


@pytest.mark.parametrize(
    "start, end, status, expected",
    [
        (-5, None, "active", "current"),
        (-5, None, "planned", "current"),
        (5, None, "planned", "future"),
        (-9, -1, "active", "ended"),
        (-9, None, "ended", "ended"),
        (-9, None, "cancelled", "cancelled"),
    ],
)
def test_the_situation_reads_status_and_dates(centers, start, end, status, expected):
    assignment = AircraftAssignment(
        aircraft=_aircraft(),
        cost_center=centers[0],
        start_date=_today() + timedelta(days=start),
        end_date=None if end is None else _today() + timedelta(days=end),
        status=status,
    )
    assert assignment.situation == expected


# ----------------------------------------------------------------- list ----


def test_the_list_says_which_equipment_where_and_offers_the_actions(centers):
    north, south = centers
    aircraft = _aircraft()
    _assign(aircraft, north)
    _aircraft("RPA-9002")
    client = login_as(
        "view_aircraftassignment", "view_aircraft", *MOVE, "change_aircraft"
    )

    page = client.get(reverse("aircraftassignment-list")).content.decode()

    for expected in (
        "Matrice 300",
        "S/N DEMO-RPA-9001",
        "Faena Demo Norte",
        "as-situation--current",
        reverse("aircraftassignment-move") + f"?resource={aircraft.pk}",
        reverse("aircraft-location", args=[aircraft.pk]),
        "as-unassigned",
        "RPA-9002",
    ):
        assert expected in page


def test_the_list_hides_the_actions_from_a_reader(centers):
    aircraft = _aircraft()
    assignment = _assign(aircraft, centers[0])
    client = login_as("view_aircraftassignment")

    page = client.get(reverse("aircraftassignment-list")).content.decode()

    assert reverse("aircraftassignment-move") not in page
    assert reverse("aircraftassignment-release", args=[assignment.pk]) not in page
    assert reverse("aircraft-location", args=[aircraft.pk]) not in page
    # Model and serial belong to the aircraft record.
    assert "S/N DEMO-RPA-9001" not in page


def test_the_list_filters_by_cost_center_situation_and_location(centers):
    north, south = centers
    first, second = _aircraft("RPA-9001"), _aircraft("RPA-9002")
    a = _assign(first, north)
    b = _assign(second, south, status="ended", end_date=_today() - timedelta(days=1))
    first.set_location("maintenance")
    client = login_as("view_aircraftassignment", "view_aircraft")

    def listed(query):
        response = client.get(reverse("aircraftassignment-list") + query)
        return {row.pk for row in response.context["objects"]}

    assert listed(f"?cost_center={north.pk}") == {a.pk}
    assert listed("?situation=current") == {a.pk}
    assert listed("?situation=ended") == {b.pk}
    assert listed("?location=maintenance") == {a.pk}
    assert listed("?cost_center=nonsense") == set()


# ----------------------------------------------------------------- move ----


@pytest.mark.parametrize("name", ["aircraftassignment-move", "operatorassignment-move"])
def test_moving_needs_both_permissions(centers, name):
    client = login_as("view_aircraftassignment", "view_operatorassignment")
    assert client.get(reverse(name)).status_code == 403
    assert client.post(reverse(name), {}).status_code == 403


def test_move_changes_the_center_and_the_location(centers):
    north, south = centers
    aircraft = _aircraft()
    _assign(aircraft, north)
    client = login_as(*MOVE, "change_aircraft")

    response = client.post(
        reverse("aircraftassignment-move"),
        _move_data(aircraft, south, location="destination"),
    )

    assert response.status_code == 302
    aircraft.refresh_from_db()
    assert aircraft.cost_center == south
    assert (aircraft.current_location, aircraft.current_site) == ("on_site", south)


def test_move_can_leave_the_equipment_where_it_is(centers):
    north, south = centers
    aircraft = _aircraft()
    _assign(aircraft, north)
    aircraft.set_location("on_site", north)
    client = login_as(*MOVE, "change_aircraft")

    client.post(
        reverse("aircraftassignment-move"),
        _move_data(aircraft, south, location="site", location_site=str(north.pk)),
    )

    aircraft.refresh_from_db()
    assert (aircraft.cost_center, aircraft.current_site) == (south, north)


def test_move_without_change_aircraft_does_not_touch_the_location(centers):
    north, south = centers
    aircraft = _aircraft()
    _assign(aircraft, north)
    client = login_as(*MOVE)

    client.post(
        reverse("aircraftassignment-move"),
        _move_data(aircraft, south, location="maintenance"),
    )

    aircraft.refresh_from_db()
    assert (aircraft.cost_center, aircraft.current_location) == (south, "headquarters")


def test_move_opened_from_selected_rows_takes_their_aircraft(centers):
    first, second = _aircraft("RPA-9001"), _aircraft("RPA-9002")
    rows = [_assign(first, centers[0]), _assign(second, centers[0])]
    client = login_as(*MOVE)

    response = client.get(
        reverse("aircraftassignment-move"), {"ids": [str(r.pk) for r in rows]}
    )

    content = response.content.decode()
    assert str(first.pk) in content and str(second.pk) in content


def test_move_cannot_reach_another_organization(centers):
    other = OperationalTenant.objects.create(name="Otra org demo", slug="other-demo")
    mine = OperationalTenant.objects.create(name="Org demo", slug="mine-demo")
    foreign = _aircraft("RPA-9100", tenant=other)
    client = login_as(*MOVE, member_of=mine)

    url = reverse("aircraftassignment-move")
    assert client.get(url, {"resource": str(foreign.pk)}).status_code == 404
    assert client.post(url, _move_data(foreign, centers[1])).status_code == 404
    assert not AircraftAssignment.objects.filter(aircraft=foreign).exists()


def test_move_operators_from_the_list(centers):
    person = Operator.objects.create(full_name="Persona Ficticia")
    client = login_as("add_operatorassignment", "change_operatorassignment")

    response = client.post(
        reverse("operatorassignment-move"),
        {
            "resource": [str(person.pk)],
            "cost_center": str(centers[1].pk),
            "date": _today().isoformat(),
        },
    )

    assert response.status_code == 302
    person.refresh_from_db()
    assert person.cost_center == centers[1]


# -------------------------------------------------------------- release ----


def test_release_needs_change_permission_and_post(centers):
    assignment = _assign(_aircraft(), centers[0])
    url = reverse("aircraftassignment-release", args=[assignment.pk])

    assert login_as("view_aircraftassignment").post(url).status_code == 403
    assert login_as("change_aircraftassignment").get(url).status_code == 405


def test_release_ends_it_today_and_clears_the_cost_center(centers):
    aircraft = _aircraft()
    assignment = _assign(aircraft, centers[0])

    login_as("change_aircraftassignment").post(
        reverse("aircraftassignment-release", args=[assignment.pk])
    )

    assignment.refresh_from_db()
    aircraft.refresh_from_db()
    assert (assignment.status, assignment.end_date) == ("ended", _today())
    assert aircraft.cost_center is None


def test_releasing_a_future_one_never_ends_before_it_starts(centers):
    assignment = _assign(_aircraft(), centers[0], days_ago=-7, status="planned")

    login_as("change_aircraftassignment").post(
        reverse("aircraftassignment-release", args=[assignment.pk])
    )

    assignment.refresh_from_db()
    assert assignment.status == "cancelled"
    assert assignment.end_date == assignment.start_date


def test_release_cannot_reach_another_organization(centers):
    person = Operator.objects.create(full_name="Persona Ficticia")
    assignment = OperatorAssignment.objects.create(
        operator=person,
        cost_center=centers[0],
        start_date=_today(),
        status="active",
    )
    mine = OperationalTenant.objects.create(name="Org demo", slug="mine-demo")
    client = login_as("change_operatorassignment", member_of=mine)

    response = client.post(reverse("operatorassignment-release", args=[assignment.pk]))

    assignment.refresh_from_db()
    assert response.status_code == 404
    assert assignment.status == "active"


# ------------------------------------------------------------- location ----


def test_updating_the_location_needs_change_aircraft(centers):
    url = reverse("aircraft-location", args=[_aircraft().pk])
    client = login_as("view_aircraft")
    assert client.get(url).status_code == 403
    assert client.post(url, {"location": "maintenance"}).status_code == 403


def test_updating_the_location_keeps_the_cost_center(centers):
    north, south = centers
    aircraft = _aircraft()
    _assign(aircraft, north)

    response = login_as("change_aircraft").post(
        reverse("aircraft-location", args=[aircraft.pk]),
        {"location": "site", "location_site": str(south.pk)},
    )

    assert response.status_code == 302
    aircraft.refresh_from_db()
    assert (aircraft.current_site, aircraft.cost_center) == (south, north)


def test_a_cost_center_location_needs_the_center(centers):
    aircraft = _aircraft()
    response = login_as("change_aircraft").post(
        reverse("aircraft-location", args=[aircraft.pk]),
        {"location": "site", "location_site": ""},
    )
    assert response.status_code == 200
    assert "location_site" in response.context["form"].errors


def test_the_location_cannot_reach_another_organization():
    other = OperationalTenant.objects.create(name="Otra org demo", slug="other-demo")
    mine = OperationalTenant.objects.create(name="Org demo", slug="mine-demo")
    foreign = _aircraft("RPA-9100", tenant=other)
    client = login_as("change_aircraft", member_of=mine)

    url = reverse("aircraft-location", args=[foreign.pk])
    assert client.post(url, {"location": "maintenance"}).status_code == 404


# ----------------------------------------------------------- the forms ------


def test_edit_draws_every_field_and_prefills_the_location(centers):
    north, south = centers
    aircraft = _aircraft()
    assignment = _assign(aircraft, north)
    aircraft.set_location("on_site", south)
    client = login_as("change_aircraftassignment", "change_aircraft", "view_aircraft")

    response = client.get(reverse("aircraftassignment-update", args=[assignment.pk]))

    form = response.context["form"]
    content = response.content.decode()
    for name in form.fields:
        assert f'name="{name}"' in content, name
    assert form["location"].value() == "site"
    assert str(form["location_site"].value()) == str(south.pk)
    assert "as-summary" in content


def test_saving_the_edit_untouched_does_not_move_anything(centers):
    aircraft = _aircraft()
    assignment = _assign(aircraft, centers[0])
    client = login_as("change_aircraftassignment", "change_aircraft")

    client.post(
        reverse("aircraftassignment-update", args=[assignment.pk]),
        {
            "aircraft": str(aircraft.pk),
            "cost_center": str(centers[0].pk),
            "start_date": assignment.start_date.isoformat(),
            "status": "active",
            "location": "headquarters",
        },
    )

    assert not ResourceMovementLog.objects.filter(movement="location_changed").exists()


def test_adding_an_assignment_can_say_where_the_equipment_is(centers):
    aircraft = _aircraft()
    client = login_as("add_aircraftassignment", "change_aircraft")

    client.post(
        reverse("aircraftassignment-create"),
        {
            "aircraft": [str(aircraft.pk)],
            "cost_center": str(centers[0].pk),
            "status": "active",
            "location": "destination",
        },
    )

    aircraft.refresh_from_db()
    assert aircraft.current_site == centers[0]


@pytest.mark.parametrize(
    "template, codenames",
    [
        ("aircraft-detail", ("view_aircraft", *MOVE, "change_aircraft")),
    ],
)
def test_the_aircraft_record_offers_move_and_location(centers, template, codenames):
    aircraft = _aircraft()
    page = login_as(*codenames).get(reverse(template, args=[aircraft.pk]))
    content = page.content.decode()
    assert "data-movement-actions" in content
    assert reverse("aircraft-location", args=[aircraft.pk]) in content


# ------------------------------------------------------- workshop hold -------


def _held_aircraft(center):
    """An aircraft sent to the workshop by an open maintenance record."""
    aircraft = _aircraft()
    assignment = _assign(aircraft, center)
    record = MaintenanceRecord.objects.create(
        aircraft=aircraft,
        maintenance_type="unscheduled",
        description="Orden de prueba",
        scheduled_date=_today(),
    )
    record.status = "sent"
    record.save()
    aircraft.refresh_from_db()
    assert aircraft.current_location == "maintenance"
    return aircraft, assignment, record


def _assert_still_held(response, aircraft, record):
    assert response.status_code == 200
    link = f'href="{reverse("maintenance-detail", args=[record.pk])}"'
    assert link in response.content.decode()
    aircraft.refresh_from_db()
    assert (aircraft.current_location, aircraft.status) == (
        "maintenance",
        "maintenance",
    )


HOLD_PERMS = ("change_aircraft", "view_aircraft", "view_maintenancerecord")


def test_the_model_keeps_a_held_aircraft_in_maintenance(centers):
    aircraft, _assignment, _record = _held_aircraft(centers[0])

    with pytest.raises(ValidationError):
        aircraft.set_location("headquarters")
    aircraft.current_location = "headquarters"
    with pytest.raises(ValidationError) as error:
        aircraft.full_clean()
    assert "current_location" in error.value.message_dict

    aircraft.refresh_from_db()
    aircraft.status = "active"
    with pytest.raises(ValidationError) as error:
        aircraft.full_clean()
    assert "status" in error.value.message_dict


def test_update_location_refuses_and_links_the_record(centers):
    aircraft, _assignment, record = _held_aircraft(centers[0])

    response = login_as(*HOLD_PERMS).post(
        reverse("aircraft-location", args=[aircraft.pk]),
        {"location": "headquarters"},
    )

    _assert_still_held(response, aircraft, record)


def test_the_link_needs_permission_to_see_the_record(centers):
    aircraft, _assignment, record = _held_aircraft(centers[0])

    response = login_as("change_aircraft").post(
        reverse("aircraft-location", args=[aircraft.pk]),
        {"location": "headquarters"},
    )

    assert response.context["form"].errors["location"]
    assert reverse("maintenance-detail", args=[record.pk]) not in (
        response.content.decode()
    )


def test_move_refuses_to_take_it_out_but_can_change_the_center(centers):
    north, south = centers
    aircraft, _assignment, record = _held_aircraft(north)
    client = login_as(*MOVE, *HOLD_PERMS)
    url = reverse("aircraftassignment-move")

    refused = client.post(url, _move_data(aircraft, south, location="destination"))
    _assert_still_held(refused, aircraft, record)
    assert aircraft.cost_center == north

    client.post(url, _move_data(aircraft, south, location="maintenance"))
    aircraft.refresh_from_db()
    assert (aircraft.cost_center, aircraft.current_location) == (south, "maintenance")


def test_the_assignment_forms_refuse_too(centers):
    north, _south = centers
    aircraft, assignment, record = _held_aircraft(north)
    client = login_as(
        "add_aircraftassignment", "change_aircraftassignment", *HOLD_PERMS
    )

    edit = client.post(
        reverse("aircraftassignment-update", args=[assignment.pk]),
        {
            "aircraft": str(aircraft.pk),
            "cost_center": str(north.pk),
            "start_date": assignment.start_date.isoformat(),
            "status": "active",
            "location": "headquarters",
        },
    )
    _assert_still_held(edit, aircraft, record)

    add = client.post(
        reverse("aircraftassignment-create"),
        {
            "aircraft": [str(aircraft.pk)],
            "cost_center": str(north.pk),
            "status": "active",
            "location": "headquarters",
        },
    )
    _assert_still_held(add, aircraft, record)


@pytest.mark.parametrize(
    "change", [{"current_location": "headquarters"}, {"status": "active"}]
)
def test_the_aircraft_record_refuses_too(centers, change):
    aircraft, _assignment, record = _held_aircraft(centers[0])
    client = login_as(*HOLD_PERMS)
    url = reverse("aircraft-update", args=[aircraft.pk])
    form = client.get(url).context["form"]
    data = {name: form[name].value() for name in form.fields}
    data = {name: value for name, value in data.items() if value is not None}
    data.update(change)

    response = client.post(url, data)

    _assert_still_held(response, aircraft, record)


def test_closing_the_record_still_releases_the_aircraft(centers):
    aircraft, _assignment, record = _held_aircraft(centers[0])

    record.status = "in_transit"
    record.save()
    record.status = "completed"
    record.save()

    aircraft.refresh_from_db()
    assert (aircraft.current_location, aircraft.status) == ("headquarters", "active")
    assert aircraft.set_location("on_site", centers[0]) is True


def test_voiding_the_record_still_releases_the_aircraft(centers):
    aircraft, _assignment, record = _held_aircraft(centers[0])

    WorkshopIntake.objects.create(record=record, workshop_name="Taller Demo")
    record.void()

    aircraft.refresh_from_db()
    assert aircraft.current_location == "headquarters"


def test_the_row_keeps_move_and_puts_the_rest_in_a_menu(centers):
    aircraft = _aircraft()
    assignment = _assign(aircraft, centers[0])
    client = login_as(
        "view_aircraftassignment", "view_aircraft", *MOVE, "change_aircraft"
    )

    page = client.get(reverse("aircraftassignment-list")).content.decode()
    menu = page.split('<ul class="dropdown-menu dropdown-menu-end">')[1]
    menu = menu.split("</ul>")[0]

    assert reverse("aircraftassignment-move") not in menu
    for expected in (
        reverse("aircraftassignment-release", args=[assignment.pk]),
        reverse("aircraft-location", args=[aircraft.pk]),
        reverse("aircraftassignment-update", args=[assignment.pk]),
    ):
        assert expected in menu


def test_the_refusal_names_the_record_type_in_spanish(centers):
    aircraft, _assignment, _record = _held_aircraft(centers[0])
    client = login_as(*HOLD_PERMS)
    client.cookies["django_language"] = "es"

    response = client.post(
        reverse("aircraft-location", args=[aircraft.pk]),
        {"location": "headquarters"},
    )

    error = str(response.context["form"].errors["location"])
    assert "No programad" in error
    assert "unscheduled" not in error.lower()
