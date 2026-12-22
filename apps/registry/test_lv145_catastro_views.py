"""LV-145: the roster's four outputs, their permissions and their exports."""

from io import BytesIO

import pytest
from django.contrib.auth.models import Permission, User
from django.test import Client
from django.urls import reverse

from .catastro import aircraft_rows, build_catastro
from .models import Aircraft, CostCenter, Operator
from .report_views import display_rows

ROUTES = [
    "registry-roster",
    "registry-roster-pdf",
    "registry-roster-xlsx",
    "registry-roster-csv",
]


@pytest.fixture
def world(db):
    center = CostCenter.objects.create(code="CC738", name="Los Pelambres")
    Aircraft.objects.create(
        registration="RPA-7126",
        type="Multirotor",
        # A leading "=" is what a spreadsheet executes on open. It goes in a
        # real field, not a synthetic one, because the export has to neutralize
        # every cell and not the ones someone remembered.
        model="=cmd|' /C calc'!A0",
        manufacturer="DJI",
        cost_center=center,
    )
    Operator.objects.create(
        full_name="Ana Rivas",
        employee_id="E-001",
        operator_type="+piloto",
        cost_center=center,
    )
    return {"cost_center": center}


def _client(username, *codenames):
    user = User.objects.create_user(username, password="password")
    for codename in codenames:
        user.user_permissions.add(Permission.objects.get(codename=codename))
    client = Client()
    assert client.login(username=username, password="password")
    return client


@pytest.fixture
def reader(world):
    """Someone with both halves -- the only shape that may read this report."""
    return _client("reader", "view_aircraft", "view_operator")


@pytest.fixture
def capture(monkeypatch):
    """Record the flowables the view hands the shared PDF helper, and render.

    Patching on `apps.core.pdf` and not on the view is what makes this work: the
    view imports the module inside `get()`, so the attribute is looked up per
    request. LV-164 needs the flowables themselves -- a page break and a
    `keepWithNext` are decisions in the story, and neither survives into the
    compressed output where an assertion could read it.
    """
    from apps.core import pdf as corepdf

    recorded = {}
    real_response = corepdf.pdf_response

    def pdf_response(elements, letterhead, filename, **kwargs):
        recorded["elements"] = list(elements)
        recorded["letterhead"] = letterhead
        # `**kwargs` y no la firma copiada: LV-167 le agregó `pagesize` y una
        # copia de la firma convierte cada parámetro nuevo del helper en dos
        # tests rotos que no tienen nada que ver con lo que afirman.
        recorded["kwargs"] = kwargs
        return real_response(elements, letterhead, filename, **kwargs)

    monkeypatch.setattr(corepdf, "pdf_response", pdf_response)
    return recorded


# -- who may read it -------------------------------------------------------


@pytest.mark.parametrize("route", ROUTES)
def test_an_anonymous_visitor_is_sent_to_the_login_page(world, route):
    response = Client().get(reverse(route))

    assert response.status_code == 302
    assert "/login" in response["Location"]


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("codename", ["view_aircraft", "view_operator"])
def test_half_of_the_permission_is_not_enough(world, route, codename):
    """The document carries a fleet table **and** a personnel table, so holding
    one view permission must not hand over the other half. A single derived
    permission -- what `ModelPermissionRequiredMixin` does by default -- would
    have let `view_aircraft` alone print the whole roster of people."""
    client = _client("half", codename)

    assert client.get(reverse(route)).status_code == 403


@pytest.mark.parametrize("route", ROUTES)
def test_both_permissions_together_open_it(reader, route):
    assert reader.get(reverse(route)).status_code == 200


def test_the_menu_entry_needs_both_permissions_too(world):
    """A link that ends in a 403 teaches people to distrust the screen
    (LV-130), so the sidebar is gated on the same pair the view checks."""
    both = _client("both", "view_aircraft", "view_operator")
    only_fleet = _client("fleet", "view_aircraft")

    assert (
        reverse("registry-roster")
        in both.get(reverse("aircraft-list")).content.decode()
    )
    assert (
        reverse("registry-roster")
        not in only_fleet.get(reverse("aircraft-list")).content.decode()
    )


# -- the outputs -----------------------------------------------------------


@pytest.mark.parametrize(
    "route,content_type",
    [
        ("registry-roster-pdf", "application/pdf"),
        (
            "registry-roster-xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ("registry-roster-csv", "text/csv"),
    ],
)
def test_every_export_is_an_attachment_named_for_the_report(
    reader, route, content_type
):
    response = reader.get(reverse(route))

    assert content_type in response["Content-Type"]
    assert "aerocontrol-catastro" in response["Content-Disposition"]
    assert "attachment" in response["Content-Disposition"]


def test_the_pdf_wears_the_letterhead(reader):
    response = reader.get(reverse("registry-roster-pdf"))

    assert response.content[:5] == b"%PDF-"
    # Metadata is the only part of a reportlab PDF that is not compressed.
    assert b"J.E.J. Ingenier" in response.content
    assert b"Ref. CAT-" in response.content


def test_the_personnel_table_starts_on_a_new_page(reader, capture):
    """LV-164: son dos padrones de cosas distintas, y en un documento que se
    entrega cada tabla se lee y se firma por separado. Con dos filas de fixture
    el PDF cabría en una hoja, así que el salto es lo único que puede producir
    la segunda -- y por eso se cuenta."""
    from reportlab.platypus import PageBreak

    response = reader.get(reverse("registry-roster-pdf"))

    saltos = [e for e in capture["elements"] if isinstance(e, PageBreak)]
    # LV-524: antes de la flota va la primera hoja (conclusión, cifras y acciones).
    assert len(saltos) == 2
    assert response.content.count(b"/Type /Page\n") == 3


def test_no_heading_can_be_orphaned_at_the_foot_of_a_page(reader, capture):
    """El defecto que el usuario vio: "Personal" al pie de la hoja con su tabla
    empezando en la siguiente. Un salto puesto a mano no lo arregla —reaparece
    en cuanto cambian las filas— así que la regla vive en el estilo."""
    reader.get(reverse("registry-roster-pdf"))

    from reportlab.platypus import CondPageBreak

    elements = capture["elements"]
    encabezados = [
        i
        for i, element in enumerate(elements)
        if getattr(getattr(element, "style", None), "name", "")
        in ("Heading2", "HeadingFlowing")
    ]

    assert encabezados, "no se encontró ningún encabezado de sección"
    for i in encabezados:
        # `keepWithNext` (mueve el título con TODA su tabla) o, desde LV-523 (R7), un
        # `CondPageBreak` justo antes: el título pasa a la hoja siguiente sólo si no caben
        # sus primeras filas, y la tabla ya no deja la primera hoja con dos líneas.
        guarded = elements[i].style.keepWithNext or (
            i > 0 and isinstance(elements[i - 1], CondPageBreak)
        )
        assert guarded, f"encabezado {i} sin guarda contra quedar huérfano"


def test_the_screen_shows_the_same_cells_the_pdf_prints(reader, world):
    """One `aircraft_rows` for the screen and the paper. The alternative -- the
    template reading the model directly -- is how a column ends up formatted
    one way on screen and another on the document someone files."""
    root = User.objects.create_superuser("root", "r@test.com", "password")
    response = reader.get(reverse("registry-roster"))

    on_screen = [row for _obj, row in response.context["aircraft_table"]]
    # LV-523: las filas traen la fecha como `date` y la pantalla la escribe DD-MM-AAAA.
    assert on_screen == display_rows(aircraft_rows(build_catastro(root)))


def test_the_cut_off_date_is_declared_on_the_screen_and_in_the_csv(reader):
    from django.utils import timezone

    today = timezone.localdate()

    # Pantalla DD-MM-AAAA (LV-523); el CSV mantiene la fecha ISO.
    assert (
        today.strftime("%d-%m-%Y")
        in reader.get(reverse("registry-roster")).content.decode()
    )
    assert today.isoformat() in reader.get(
        reverse("registry-roster-csv")
    ).content.decode("utf-8")


# -- exports are inert -----------------------------------------------------


def test_a_formula_is_neutralised_in_the_csv(reader):
    body = reader.get(reverse("registry-roster-csv")).content.decode("utf-8")

    # Prefixed with an apostrophe, so the text stays readable and inert.
    assert "'=cmd" in body
    assert ",=cmd" not in body
    assert "'+piloto" in body


def test_a_formula_is_neutralised_in_the_xlsx(reader):
    from openpyxl import load_workbook

    workbook = load_workbook(
        BytesIO(reader.get(reverse("registry-roster-xlsx")).content)
    )

    values = [
        cell.value
        for sheet in workbook.worksheets
        for row in sheet.iter_rows()
        for cell in row
        if isinstance(cell.value, str)
    ]
    dangerous = [value for value in values if value.startswith(("=", "+", "-", "@"))]
    assert not dangerous, f"cells a spreadsheet would execute: {dangerous}"
    assert "'=cmd|' /C calc'!A0" in values


def test_the_xlsx_has_a_sheet_per_table_with_the_filter_on_the_header_row(reader):
    """The compliance report can hand openpyxl `sheet.dimensions` because its
    headers are on row 1. Here the cut-off sentences come first, so an
    auto-filter over the dimensions would take a sentence for a column title.
    """
    from openpyxl import load_workbook

    workbook = load_workbook(
        BytesIO(reader.get(reverse("registry-roster-xlsx")).content)
    )

    assert workbook.sheetnames == ["Flota", "Personal", "Por faena"]
    for sheet in workbook.worksheets:
        header_row = int(sheet.auto_filter.ref.split(":")[0].lstrip("A") or 1)
        assert header_row > 1, "the filter is anchored on the preamble"
        assert sheet.freeze_panes == f"A{header_row + 1}"
        assert sheet.cell(row=header_row, column=1).value


# -- query strings that should not break anything --------------------------


def test_a_malformed_cost_center_is_no_filter_and_not_a_500(reader):
    response = reader.get(reverse("registry-roster"), {"cost_center": "not-a-uuid"})

    assert response.status_code == 200
    assert response.context["catastro"]["totals"]["aircraft"] == 1


def test_an_unknown_status_is_no_filter_and_not_an_empty_roster(reader):
    """A stale bookmark should not answer "you have no aircraft"."""
    response = reader.get(reverse("registry-roster"), {"status": "teleported"})

    assert response.status_code == 200
    assert response.context["catastro"]["filters"].status == ""
    assert response.context["catastro"]["totals"]["aircraft"] == 1


def test_a_cost_center_filter_survives_into_the_export_links(reader, world):
    response = reader.get(
        reverse("registry-roster"), {"cost_center": str(world["cost_center"].pk)}
    )

    body = response.content.decode()
    assert f"cost_center={world['cost_center'].pk}" in body
