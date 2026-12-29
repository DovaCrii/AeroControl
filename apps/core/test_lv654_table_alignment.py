"""LV-654: encabezado y celda llevan siempre la misma alineación.

Cada lista se dibuja con una fila de verdad y se lee el HTML: la alineación de cada `th` se compara
con la de su `td`, y las columnas esperadas se afirman una a una (`L` izquierda, `C` centro, `R`
derecha). Las hojas de estilo no se miran acá salvo que `tables.css` exista y sea sólo de pantalla.
"""

from datetime import date, time, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from apps.compliance.models import (
    Alert,
    AlertRule,
    Deliverable,
    Document,
    DocumentType,
    MissionReview,
    NonConformity,
)
from apps.geo.models import GeoPlan
from apps.maintenance.models import MaintenanceRecord
from apps.operations.models import (
    FlightLogAnalysis,
    FlightPermission,
    FlightRecord,
    FlightRequest,
)
from apps.registry.models import (
    Aircraft,
    AircraftAssignment,
    Assignment,
    Battery,
    CostCenter,
    Operator,
    OperatorAssignment,
    Qualification,
    QualificationType,
    ResourceMovementLog,
)
from apps.workboard.models import KanbanBoard, KanbanStage, KanbanTask

DAY = date(2026, 6, 15)


class _Tables(HTMLParser):
    """Por cada tabla: las clases del encabezado y las de la primera fila completa del cuerpo."""

    def __init__(self):
        super().__init__()
        self.tables = []
        self._section = None
        self._row = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.tables.append({"head": [], "rows": []})
        elif tag in ("thead", "tbody"):
            self._section = tag
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("th", "td") and self._row is not None:
            classes = set((attrs.get("class") or "").split())
            self._row.append((classes, attrs.get("colspan")))

    def handle_endtag(self, tag):
        if tag == "tr" and self._row is not None:
            if self._section == "thead":
                self.tables[-1]["head"] = self._row
            else:
                self.tables[-1]["rows"].append(self._row)
            self._row = None


def _side(classes):
    if classes & {"cell-center", "cell-status", "text-center"}:
        return "C"
    if classes & {"text-end", "cell-numeric"}:
        return "R"
    return "L"


def _table(html):
    parser = _Tables()
    parser.feed(html)
    for table in parser.tables:
        head = table["head"]
        rows = [r for r in table["rows"] if not any(span for _, span in r)]
        if head and rows:
            return (
                "".join(_side(c) for c, _ in head),
                "".join(_side(c) for c, _ in rows[0]),
            )
    raise AssertionError("no hay tabla con encabezado y una fila")


@pytest.fixture
def world(db, admin_user):
    centre = CostCenter.objects.create(
        code="CC900", name="Centro ficticio", operates_flights=True
    )
    aircraft = Aircraft.objects.create(
        registration="RPA-9001",
        type="RPA",
        model="M3",
        manufacturer="DJI",
        cost_center=centre,
    )
    operator = Operator.objects.create(
        employee_id="E900", full_name="Persona Ficticia", cost_center=centre
    )
    permit = FlightPermission.objects.create(
        cost_center=centre,
        purpose="Prueba",
        location="Lugar ficticio",
        valid_from=DAY,
        valid_until=DAY + timedelta(days=30),
    )
    permit.operators.add(operator)
    permit.aircraft_fleet.add(aircraft)
    FlightRecord.objects.create(
        permission=permit,
        actual_date=DAY,
        departure_time=time(9, 0),
        arrival_time=time(10, 0),
        pilot=operator,
        aircraft=aircraft,
    )
    doc_type = DocumentType.objects.create(code="t900", name="Tipo ficticio")
    document = Document.objects.create(
        title="Documento ficticio",
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(CostCenter),
        object_id=centre.pk,
        file_path="x.pdf",
        issue_date=DAY,
        expiry_date=DAY,
    )
    rule = AlertRule.objects.create(
        name="Regla ficticia",
        entity_type="registry.aircraft",
        field_to_watch="insurance_expiry",
    )
    Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        level="critical",
    )
    NonConformity.objects.create(
        title="Hallazgo ficticio", source="audit", cost_center=centre
    )
    Deliverable.objects.create(title="Entregable ficticio", cost_center=centre)
    MissionReview.objects.create(
        cost_center=centre, mission_date=DAY, due_on=DAY, document=document
    )
    GeoPlan.objects.create(
        title="Plan ficticio", cost_center=centre, created_by=admin_user
    )
    FlightRequest.objects.create(
        title="Solicitud ficticia",
        cost_center=centre,
        center_lat=-31.7,
        center_lon=-70.6,
    )
    MaintenanceRecord.objects.create(
        aircraft=aircraft, maintenance_type="scheduled", description="x"
    )
    FlightLogAnalysis.objects.create(
        cost_center=centre, aircraft=aircraft, document=document
    )
    Battery.objects.create(serial_number="BAT-900")
    Assignment.objects.create(
        operator=operator, aircraft=aircraft, cost_center=centre, start_date=DAY
    )
    AircraftAssignment.objects.create(
        aircraft=aircraft, cost_center=centre, start_date=DAY
    )
    OperatorAssignment.objects.create(
        operator=operator, cost_center=centre, start_date=DAY
    )
    Qualification.objects.create(
        operator=operator,
        qualification_type=QualificationType.objects.create(name="Habilitación X"),
    )
    ResourceMovementLog.objects.create(
        resource_kind="aircraft",
        resource_id=aircraft.pk,
        movement=ResourceMovementLog.MOVEMENT_CHOICES[0][0],
        to_cost_center=centre,
    )
    board = KanbanBoard.objects.create(name="Tablero ficticio")
    stage = KanbanStage.objects.create(board=board, name="Pendiente", order=1)
    KanbanTask.objects.create(
        board=board, stage=stage, title="Tarea ficticia", due_date=DAY
    )
    return centre


# Las listas con casillas injertadas por JS no cambian nada: el servidor dibuja sólo estas columnas.
LISTS = [
    ("permission-list", "LCLLCCC"),
    ("aircraft-list", "LCCLCC"),
    ("operator-list", "LCCCCLC"),
    ("alert-list", "CLLCLCC"),
    ("alert-list?is_resolved=all", "CLLCLCLC"),
    ("document-list", "LCLCCC"),
    ("nonconformity-list", "LCCCCC"),
    ("deliverable-list", "LCCCC"),
    ("mission-review-list", "LCCCLLC"),
    ("geo-plan-list", "LLCCCCC"),
    ("maintenance-list", "LCCCC"),
    ("flight-request-list", "LCRLCC"),
    ("flight-log-list", "LCLRRRRCCC"),
    ("record-list", "LCLLRC"),
    ("battery-list", "LCRLCCC"),
    ("costcenter-list", "LLCCC"),
    ("assignment-list", "LLCCCC"),
    ("aircraftassignment-list", "LCCCLC"),
    ("operatorassignment-list", "LCCCCC"),
    ("qualification-list", "LCCLC"),
    ("resourcemovementlog-list", "LCLLC"),
    ("documenttype-list", "LCCC"),
    ("workboard-list", "LCCLCCC"),
]


@pytest.mark.parametrize("name,expected", LISTS)
def test_header_and_cell_share_the_alignment(client, admin_user, world, name, expected):
    client.force_login(admin_user)
    url_name, _, query = name.partition("?")

    response = client.get(reverse(url_name) + (f"?{query}" if query else ""))

    assert response.status_code == 200
    head, row = _table(response.content.decode())
    # Solicitudes hereda de `generic/list.html` un encabezado «Acciones» sin celda (previo a
    # LV-654, pregunta abierta): se compara hasta donde hay celdas.
    if url_name == "flight-request-list":
        assert head == expected + "C"
        head = head[: len(row)]
    assert head == row, f"{name}: encabezado {head}, celdas {row}"
    assert head == expected, name


def test_the_sheet_is_screen_only_and_leaves_fact_tables_alone():
    base = (Path(settings.BASE_DIR) / "templates" / "base.html").read_text("utf-8")
    css = (Path(settings.BASE_DIR) / "static" / "css" / "tables.css").read_text("utf-8")

    assert 'href="{% static \'css/tables.css\' %}" media="screen"' in base
    assert "@media (min-width: 768px)" in css
    assert ".table:not(.ac-facts)" in css


def test_the_document_row_keeps_delete_behind_its_permission(client, world):
    from apps.core.testing import login_as

    document = Document.objects.get()
    delete_url = reverse("document-delete", args=[document.pk])
    replace_url = reverse("document-replace", args=[document.pk])

    reader = login_as("view_document").get(reverse("document-list")).content.decode()
    deleter = login_as("view_document", "delete_document")
    deleter_html = deleter.get(reverse("document-list")).content.decode()

    assert delete_url not in reader and replace_url not in reader
    assert "id-rowmenu" not in reader
    assert (
        f'id-rowmenu-item--danger" role="menuitem" href="{delete_url}"' in deleter_html
    )
    assert replace_url not in deleter_html


def test_insurance_shows_one_date_badge_and_the_filing_below(client, admin_user, world):
    Aircraft.objects.update(
        insurance_expiry=DAY, insurance_status=Aircraft.INSURANCE_STATUS_FILED
    )
    client.force_login(admin_user)

    html = client.get(reverse("aircraft-list")).content.decode()

    cell = html.split("wt-c-validity")[1].split("</td>")[0]
    assert cell.count('class="badge') == 1
    assert cell.index('class="badge') < cell.index("wt-insurance-filing")
