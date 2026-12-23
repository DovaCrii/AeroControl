"""LV-517: fichas con los datos arriba (P5) y una sola forma de tabla de datos (D5).

La suite no tiene navegador: aquí se vigila la estructura que se midió en Edge a 1366×768 (primer
dato en y <= 260): «Qué falta» y el trámite van en el costado, y la hoja la carga cada ficha.
"""

import re
from datetime import date
from pathlib import Path

import pytest
from django.urls import reverse

from apps.maintenance.models import MaintenanceRecord
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
RECORD_TEMPLATES = [
    "compliance/deliverable_detail.html",
    "compliance/nonconformity_detail.html",
    "generic/detail.html",
    "maintenance/record_detail.html",
    "operations/flight_request_detail.html",
    "operations/flightrecord_detail.html",
    "operations/permission_detail.html",
    "registry/aircraft_detail.html",
    "registry/costcenter_detail.html",
    "registry/operator_detail.html",
]


@pytest.mark.parametrize("name", RECORD_TEMPLATES)
def test_every_record_loads_the_record_stylesheet(name):
    assert "css/record.css" in (TEMPLATES / name).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "name", [*RECORD_TEMPLATES, "generic/_fields_detail_table.html"]
)
def test_records_have_one_shape_of_data_table(name):
    """D5: `table-bordered` con la clase `w-25` sólo en la primera fila mezclaba filas con marco."""
    assert "table-bordered" not in (TEMPLATES / name).read_text(encoding="utf-8")


def test_the_facts_rule_covers_every_row():
    css = (ROOT / "static/css/record.css").read_text(encoding="utf-8")
    assert re.search(r"\.ac-facts > tbody > tr > \* \{[^}]*border-width: 0 0 1px", css)


def _aside(content):
    """El costado de la ficha y lo que viene desde su contenido principal."""
    aside, main = content.split('class="ac-record-aside"', 1)[1].split("</aside>", 1)
    return aside, main


@pytest.fixture
def cost_center(db):
    return CostCenter.objects.create(code="CC-517", name="Faena ficticia")


@pytest.fixture
def aircraft(cost_center):
    return Aircraft.objects.create(registration="RPA-517", cost_center=cost_center)


def test_permission_puts_what_is_missing_and_the_journey_aside(
    admin_client, cost_center
):
    permission = FlightPermission.objects.create(
        internal_folio="F-517", cost_center=cost_center
    )

    content = admin_client.get(
        reverse("permission-detail", args=[permission.pk])
    ).content.decode()

    aside, main = _aside(content)
    assert 'id="permit-attention"' in aside
    assert 'id="permission-status-form"' in aside
    assert "permit-journey" in aside
    assert 'id="permit-operation"' in main and "permit-journey" not in main


def test_maintenance_puts_the_workflow_aside(admin_client, aircraft):
    record = MaintenanceRecord.objects.create(
        aircraft=aircraft,
        maintenance_type="preventive",
        scheduled_date=date(2026, 8, 1),
    )

    content = admin_client.get(
        reverse("maintenance-detail", args=[record.pk])
    ).content.decode()

    aside, main = _aside(content)
    assert 'id="status-steps"' in aside
    assert "ac-facts" in main


def test_aircraft_puts_availability_aside_and_data_first(admin_client, aircraft):
    content = admin_client.get(
        reverse("aircraft-detail", args=[aircraft.pk])
    ).content.decode()

    aside, main = _aside(content)
    assert "data-aircraft-readiness" in aside
    assert 'class="entity-nav"' in aside
    assert 'class="fleet-hero"' in main


def test_cost_center_shows_the_data_before_the_drones(
    admin_client, cost_center, aircraft
):
    content = admin_client.get(
        reverse("costcenter-detail", args=[cost_center.pk])
    ).content.decode()

    summary = content.split('id="tab-summary"', 1)[1]
    assert content.index('class="nav nav-tabs') < content.index("ac-facts--2")
    assert "RPA-517" in summary.split("ac-facts--2", 1)[1]
