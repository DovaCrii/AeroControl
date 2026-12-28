"""LV-611: the no-JavaScript table travels only when it is asked for."""

from datetime import date

import pytest
from django.contrib.auth.models import Permission, User
from django.urls import reverse

from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter

MONTH = {"month": "2026-07"}


def _permit():
    return FlightPermission.objects.create(
        cost_center=CostCenter.objects.create(code="CC611", name="Table"),
        purpose="Survey",
        location="Site",
        valid_from=date(2026, 7, 5),
        valid_until=date(2026, 7, 8),
    )


def _login(client, *codenames):
    user = User.objects.create_user("planner", password="password")
    user.user_permissions.add(*Permission.objects.filter(codename__in=codenames))
    client.force_login(user)


@pytest.mark.django_db
def test_the_default_page_links_to_the_table_instead_of_sending_it(client):
    permit = _permit()
    _login(client, "view_flightpermission")

    response = client.get(reverse("calendar"), {**MONTH, "cost_center": "x"})

    html = response.content.decode()
    assert "<table" not in html
    assert reverse("permission-detail", args=[permit.pk]) not in html
    assert response.context["events"] == {}
    assert 'href="?month=2026-07&amp;cost_center=x&amp;table=1"' in html


@pytest.mark.django_db
def test_the_table_is_served_on_request_and_keeps_the_query_between_months(client):
    permit = _permit()
    _login(client, "view_flightpermission")

    response = client.get(
        reverse("calendar"), {**MONTH, "table": "1", "cost_center": "x"}
    )

    html = response.content.decode()
    assert "<table" in html
    assert reverse("permission-detail", args=[permit.pk]) in html
    assert 'href="?month=2026-06&amp;table=1&amp;cost_center=x"' in html
    assert 'href="?month=2026-08&amp;table=1&amp;cost_center=x"' in html


@pytest.mark.django_db
def test_asking_for_the_table_needs_the_same_permission(client):
    _login(client)

    response = client.get(reverse("calendar"), {"table": "1"})

    assert response.status_code == 403
