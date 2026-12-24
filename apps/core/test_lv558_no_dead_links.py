"""LV-558: the panel shows each block only to who can read it, and no screen offers
a link or button that ends in a 403."""

import re
from datetime import time, timedelta
from html import unescape
from urllib.parse import urljoin

import pytest
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.core.testing import login_as
from apps.geo.models import GeoPlan
from apps.maintenance.models import MaintenanceRecord
from apps.operations.models import FlightPermission, FlightRecord
from apps.registry.models import Aircraft, Assignment, CostCenter, Operator

pytestmark = pytest.mark.django_db

PAGES = [
    "/",
    "/bandeja/",
    "/compliance/alert/",
    "/compliance/document/",
    "/compliance/deliverable/",
    "/compliance/nonconformity/",
    "/operations/permissions/",
    "/operations/records/",
    "/operations/requests/",
    "/registry/aircraft/",
    "/registry/operator/",
    "/registry/costcenter/",
    "/registry/assignment/",
    "/maintenance/records/",
    "/geo/plans/",
]


@pytest.fixture
def world():
    call_command("bootstrap_roles", verbosity=0)
    today = timezone.localdate()
    cc = CostCenter.objects.create(code="CC777", name="Zeta Site")
    operator = Operator.objects.create(
        employee_id="P1",
        full_name="Pilot One",
        cost_center=cc,
        credential_expiry=today + timedelta(days=5),
    )
    aircraft = Aircraft.objects.create(
        registration="RPA-777",
        type="Fixed",
        model="A",
        manufacturer="Maker",
        cost_center=cc,
        insurance_expiry=today + timedelta(days=5),
    )
    permit = FlightPermission.objects.create(
        cost_center=cc,
        permission_number="PERM-1",
        purpose="photogrammetry",
        valid_from=today - timedelta(days=1),
        valid_until=today + timedelta(days=5),
        location="Somewhere",
        status="approved",
    )
    permit.operators.add(operator)
    permit.aircraft_fleet.add(aircraft)
    FlightRecord.objects.create(
        permission=permit,
        actual_date=today,
        departure_time=time(10),
        arrival_time=time(11),
        pilot=operator,
        aircraft=aircraft,
    )
    Assignment.objects.create(aircraft=aircraft, operator=operator, start_date=today)
    MaintenanceRecord.objects.create(
        aircraft=aircraft, maintenance_type="to_be_defined", status="pending"
    )
    doc_type = DocumentType.objects.create(code="x-doc", name="Doc type")
    document = Document.objects.create(
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(CostCenter),
        object_id=cc.pk,
        title="A document",
        issue_date=today,
        expiry_date=today + timedelta(days=5),
        file_path="x/a.pdf",
    )
    rule = AlertRule.objects.create(
        name="Rule",
        entity_type="flightpermission",
        field_to_watch="valid_until",
    )
    Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(FlightPermission),
        object_id=permit.pk,
        watched_value=str(permit.valid_until),
        level=Alert.LEVEL_CRITICAL,
    )
    GeoPlan.objects.create(
        title="Plan",
        cost_center=cc,
        created_by=User.objects.create_user("planner-558"),
    )
    return {
        "details": [
            reverse("permission-detail", args=[permit.pk]),
            reverse("aircraft-detail", args=[aircraft.pk]),
            reverse("operator-detail", args=[operator.pk]),
            reverse("costcenter-detail", args=[cc.pk]),
            reverse("document-detail", args=[document.pk]),
        ],
    }


def _links(page, html):
    for match in re.finditer(r'\b(?:href|hx-get)="([^"]*)"', html):
        link = unescape(match[1]).split("#")[0]
        if not link or link.startswith(("http", "mailto:", "tel:", "data:")):
            continue
        link = urljoin(page, link)
        if link.startswith(("/static/", "/admin/", "/media/")) or "logout" in link:
            continue
        yield link


@pytest.mark.parametrize(
    "role", ["Viewer", "Operations", "Compliance", "Maintenance", None]
)
def test_no_page_offers_a_forbidden_link(world, role):
    client = login_as(groups=[role] if role else ())
    dead, checked = {}, {}
    for page in PAGES + world["details"]:
        response = client.get(page)
        if response.status_code != 200:
            continue
        for link in _links(page, response.content.decode()):
            if link not in checked:
                checked[link] = client.get(link).status_code
            if checked[link] == 403:
                dead.setdefault(re.sub(r"[0-9a-f-]{36}", "<id>", link), page)
    assert not dead, "\n".join(f"{page} -> {link}" for link, page in dead.items())


def test_the_panel_shows_nothing_to_a_user_without_permissions(world):
    content = login_as().get(reverse("dashboard")).content.decode()
    for secret in ("CC777", "Zeta Site", "RPA-777", "Pilot One"):
        assert secret not in content, secret
    for css in ("kpi-fleet", "kpi-insurance", "kpi-credentials", "kpi-permits"):
        assert css not in content, css
    assert 'data-attention="' not in content
    assert 'id="chart-monthly-flights"' not in content


@pytest.mark.parametrize(
    "codename, shown, hidden",
    [
        ("view_aircraft", ["kpi-fleet", "kpi-insurance"], ["kpi-permits"]),
        ("view_operator", ["kpi-credentials"], ["kpi-fleet"]),
        ("view_flightpermission", ["kpi-permits"], ["kpi-credentials"]),
        ("view_flightrecord", ['id="chart-monthly-flights"'], ["kpi-permits"]),
        ("view_costcenter", ['id="id-filter-cost_center"'], ["kpi-fleet"]),
    ],
)
def test_each_panel_block_follows_its_permission(world, codename, shown, hidden):
    content = login_as(codename).get(reverse("dashboard")).content.decode()
    for text in shown:
        assert text in content, text
    for text in hidden:
        assert text not in content, text
