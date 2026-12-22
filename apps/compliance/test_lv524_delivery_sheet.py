"""LV-524: la hoja para entregar (estado documental, catastro y Dato Ejecutivo).

Conclusión, cifras y acciones en la primera hoja, y cada centro de costo con sus drones
**vinculados al servicio**: `Aircraft.cost_center`, activas y no dadas de baja, de la
misma empresa. Datos ficticios.
"""

from datetime import date, timedelta
from io import BytesIO

import pytest
from django.urls import reverse
from django.utils import timezone, translation

from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.registry.models import Aircraft, AircraftAssignment, CostCenter, Operator
from apps.registry.selectors import linked_drones_count
from apps.reporting.brief import brief_sheet, collect_linked_drones
from apps.reporting.models import ReportRun

from .reports import build_compliance_report, compliance_conclusion, pending_items

TODAY = timezone.localdate()
ALL_VIEWS = ("view_document", "view_aircraft", "view_operator")


def _drone(registration, centre, **fields):
    fields.setdefault("tenant", centre.tenant if centre else None)
    if fields["tenant"] is None:
        del fields["tenant"]
    return Aircraft.objects.create(
        registration=registration,
        type="Multirotor",
        model="M300",
        manufacturer="DJI",
        cost_center=centre,
        **fields,
    )


@pytest.fixture
def world(db):
    mine, _ = OperationalTenant.objects.get_or_create(
        slug="default", defaults={"name": "Defecto"}
    )
    other = OperationalTenant.objects.create(name="Otra", slug="otra")
    centre = CostCenter.objects.create(code="CC-901", name="Faena ficticia uno")
    empty = CostCenter.objects.create(code="CC-902", name="Faena ficticia dos")
    theirs = CostCenter.objects.create(code="CC-AJENA", name="Ajena", tenant=other)
    expired = TODAY - timedelta(days=3)
    _drone("RPA-VENCIDA", centre, insurance_expiry=expired)
    _drone("RPA-PRONTO", centre, insurance_expiry=TODAY + timedelta(days=10))
    _drone("RPA-TALLER", centre, status="maintenance")
    _drone("RPA-BAJA", centre, status="retired", insurance_expiry=expired)
    _drone("RPA-ARCHIVADA", centre, is_active=False)
    _drone("RPA-AJENA", theirs, insurance_expiry=expired)
    Operator.objects.create(
        full_name="Persona Ficticia", cost_center=centre, credential_expiry=expired
    )
    return {"mine": mine, "centre": centre, "empty": empty, "theirs": theirs}


def _counts():
    return dict(
        CostCenter.objects.annotate(n=linked_drones_count()).values_list("code", "n")
    )


def _pages(content):
    from pypdf import PdfReader

    return [p.extract_text() for p in PdfReader(BytesIO(content)).pages]


def _sheet_rows(content, name):
    from openpyxl import load_workbook

    sheet = load_workbook(BytesIO(content))[name]
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


# -- la definición ------------------------------------------------------------


def test_linked_drones_are_the_active_not_retired_fleet_of_the_contract(world):
    counts = _counts()

    assert counts["CC-901"] == 3  # la de baja y la archivada no cuentan
    assert counts["CC-902"] == 0


def test_a_planned_assignment_does_not_move_the_drone_until_the_fk_does(world):
    """La definición es la FK (la de la ficha «Drones × permisos» y el mensual), no las
    filas de asignación."""
    drone = Aircraft.objects.get(registration="RPA-PRONTO")
    AircraftAssignment.objects.bulk_create(
        [
            AircraftAssignment(
                aircraft=drone,
                cost_center=world["empty"],
                start_date=TODAY + timedelta(days=30),
                status="planned",
            )
        ]
    )

    assert _counts()["CC-902"] == 0 and _counts()["CC-901"] == 3


def test_a_drone_of_another_tenant_is_not_counted_on_this_contract(world):
    Aircraft.objects.filter(registration="RPA-PRONTO").update(
        tenant=world["theirs"].tenant
    )

    assert _counts()["CC-901"] == 2


# -- estado documental --------------------------------------------------------


@pytest.mark.parametrize("route", ["compliance-report", "compliance-report-pdf"])
def test_the_compliance_sheet_stays_inside_the_tenant(world, route):
    client = login_as(*ALL_VIEWS, member_of=world["mine"])
    response = client.get(reverse(route))

    body = (
        "\n".join(_pages(response.content))
        if route.endswith("pdf")
        else response.content.decode()
    )
    assert "RPA-VENCIDA" in body
    assert "RPA-AJENA" not in body and "CC-AJENA" not in body


def test_the_figures_of_the_report_count_each_contract_once(world):
    client = login_as(*ALL_VIEWS, member_of=world["mine"])
    report = build_compliance_report(user=client.user)

    drones = {row["code"]: row["drones"] for row in report["by_cost_center"]}
    assert drones == {"CC-901": 3, "CC-902": 0}
    assert report["totals"]["drones"] == 3
    items = pending_items(client.user)
    assert len(items) == report["totals"]["expired"] + report["totals"]["due_horizon"]
    assert [item["expired"] for item in items] == sorted(
        (item["expired"] for item in items), reverse=True
    )


def test_without_the_aircraft_permission_there_is_no_fleet_figure(world):
    client = login_as("view_document", member_of=world["mine"])

    report = build_compliance_report(user=client.user)
    assert report["totals"]["drones"] is None
    assert {row["drones"] for row in report["by_cost_center"]} == {None}
    body = client.get(reverse("compliance-report")).content.decode()
    assert "RPA-VENCIDA" not in body.split("data-pending")[1].split("</table>")[0]
    assert "Persona Ficticia" not in body.split("data-pending")[1].split("</table>")[0]


def test_every_export_shows_the_linked_drones_per_contract(world):
    client = login_as(*ALL_VIEWS, member_of=world["mine"])

    rows = _sheet_rows(client.get(reverse("compliance-report-xlsx")).content, "Resumen")
    column = rows[0].index("Drones vinculados")
    assert {r[0]: r[column] for r in rows[1:]}["CC-901"] == 3
    csv = client.get(reverse("compliance-report-csv")).content.decode("utf-8-sig")
    assert "Drones vinculados" in csv
    screen = client.get(reverse("compliance-report")).content.decode()
    assert "Drones vinculados" in screen
    from docx import Document as WordDocument

    word = WordDocument(BytesIO(client.get(reverse("compliance-report-docx")).content))
    headers = [c.text for t in word.tables for c in t.rows[0].cells]
    assert "Drones vinculados" in headers and "Qué es" in headers


def test_the_first_pdf_page_carries_conclusion_figures_and_actions(world):
    """Con veinte faenas y nombres largos la tabla pasa a otra hoja; la conclusión,
    las cifras y lo que hay que resolver no."""
    for n in range(20):
        CostCenter.objects.create(code=f"CC-{n:03d}", name="Faena ficticia " + "x" * 70)
    client = login_as(*ALL_VIEWS, member_of=world["mine"])

    first = _pages(client.get(reverse("compliance-report-pdf")).content)[0]

    assert "Requiere acción" in first
    assert "drones vinculados" in first
    assert "Qué hay que resolver" in first and "RPA-VENCIDA" in first


def test_nothing_to_measure_is_no_data_and_never_green(db):
    report = build_compliance_report()

    with translation.override("es"):
        conclusion = compliance_conclusion(report)
    assert conclusion["level"] == "nodata"
    assert conclusion["headline"].startswith("Sin datos")


# -- catastro -----------------------------------------------------------------


@pytest.fixture
def roster_client(world):
    return login_as("view_aircraft", "view_operator", member_of=world["mine"])


def test_the_roster_shows_each_contract_with_its_linked_drones(roster_client):
    context = roster_client.get(reverse("registry-roster")).context

    contracts = {r["code"]: r for r in context["sheet"]["contracts"]}
    assert set(contracts) == {"CC-901", "CC-902"}  # la ajena no
    assert contracts["CC-901"]["drones"] == 3
    assert contracts["CC-901"]["operators"] == 1
    assert contracts["CC-902"]["drones"] == 0
    assert context["sheet"]["conclusion"]["level"] == "critical"


def test_the_retired_filter_does_not_change_the_linked_drones(roster_client):
    sheet = roster_client.get(
        reverse("registry-roster"), {"include_terminal": "1"}
    ).context["sheet"]

    assert {r["code"]: r["drones"] for r in sheet["contracts"]}["CC-901"] == 3
    assert "RPA-BAJA" not in [r["record"] for r in sheet["pending"]["rows"]]


def test_the_roster_exports_and_first_page(roster_client):
    rows = _sheet_rows(
        roster_client.get(reverse("registry-roster-xlsx")).content, "Por faena"
    )
    assert ["CC-901", "Faena ficticia uno", 3, 1] in rows
    assert "CC-AJENA" not in str(rows)
    csv = roster_client.get(reverse("registry-roster-csv")).content.decode("utf-8-sig")
    assert "Drones vinculados" in csv and "CC-AJENA" not in csv
    first = _pages(roster_client.get(reverse("registry-roster-pdf")).content)[0]
    assert "Requiere acción" in first and "Qué hay que resolver" in first
    assert "Drones vinculados" in first and "CC-AJENA" not in first


def test_the_roster_sheet_is_still_gated(world):
    client = login_as("view_aircraft", member_of=world["mine"])

    assert client.get(reverse("registry-roster")).status_code == 403


# -- Dato Ejecutivo -----------------------------------------------------------


def test_the_brief_of_a_new_payload_shows_drones_per_contract(world):
    client = login_as("view_reportrun", member_of=world["mine"])

    response = client.get(reverse("monthly-report-brief"), {"period": "2030-01"})

    assert response.templates[0].name == "reporting/executive_brief_sheet.html"
    sheet = response.context["sheet"]
    rows = {r["code"]: r["drones"] for r in sheet["rows"]}
    assert rows["CC-901"] == 3 and rows["CC-902"] == 0
    body = response.content.decode()
    assert "Drones vinculados" in body and "data-conclusion" in body
    assert body.index("data-conclusion") < body.index("data-pending")
    assert body.index("data-pending") < body.index("data-contracts")


def test_the_linked_drones_of_the_brief_are_cut_at_the_cutoff(world):
    assert collect_linked_drones(TODAY)["CC-901"] == 3
    assert collect_linked_drones(TODAY - timedelta(days=1)) == {}


def test_a_report_frozen_before_keeps_the_sheet_it_was_issued_with(world):
    ReportRun.objects.create(
        period=date(2026, 8, 1),
        generated_by="test",
        payload={"meta": {"code": "CONGELADO-08"}, "kpis": {}, "cost_centres": []},
    )
    client = login_as("view_reportrun", member_of=world["mine"])

    response = client.get(reverse("monthly-report-brief"), {"period": "2026-08"})

    assert response.templates[0].name == "reporting/executive_brief.html"
    assert "Drones vinculados" not in response.content.decode()


def test_the_brief_never_concludes_green_without_something_to_measure():
    with translation.override("es"):
        sheet = brief_sheet({"linked_drones": {}, "kpis": {}})

    assert sheet["conclusion"]["level"] == "nodata"
