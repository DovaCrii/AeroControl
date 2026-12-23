"""LV-523: las correcciones R1 a R4 del informe de estado documental.

Cada prueba falla sin su arreglo (se comprobó rompiéndolo una vez):

- **R1** ninguna tabla del PDF se sale de la hoja, con nombres de 80 y más caracteres.
- **R2** «por vencer en 30 días» es **una** definición (0-30 días) en el resumen, en la
  comparación y en el período anterior que viene de una instantánea.
- **R3** los tramos se rotulan como lo que son (0-7, 8-15 y 16-30 días).
- **R4** el PDF no lleva el apóstrofo de `neutralize`; la variación se lee `0`, `+2`, `−1`.
- La frase «14 de 18 documentos están al día», y las fechas del PDF en DD-MM-AAAA.
"""

from datetime import date, timedelta
from io import BytesIO

import pytest
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.test import Client
from django.urls import reverse
from django.utils import timezone, translation

from apps.core import pdf as corepdf
from apps.registry.models import Aircraft, CostCenter

from .models import ComplianceSnapshot, Document, DocumentType
from .report_views import _summary_sentence
from .reports import (
    COST_CENTER_HEADERS,
    build_compliance_report,
    compare_periods,
    format_delta,
    totals_from_snapshot,
)

TODAY = timezone.localdate()
LONG_NAME = (
    "Faena ficticia de levantamiento topografico y control geometrico del sector "
    "norte de la mina, etapa dos"
)
UNBROKEN = "X" * 90  # sin espacios: lo peor que puede llegar a una celda


@pytest.fixture
def world(db):
    centre = CostCenter.objects.create(code="CC-LARGO-901", name=LONG_NAME)
    other = CostCenter.objects.create(code="CC-902", name=UNBROKEN)
    aircraft = Aircraft.objects.create(
        registration="CC-AAA",
        type="Multirotor",
        model="M300",
        manufacturer="DJI",
        cost_center=centre,
    )
    doc_type = DocumentType.objects.create(code="SEG", name="Seguro")
    content_type = ContentType.objects.get_for_model(Aircraft)
    # Uno por tramo: 0-7, 8-15 y 16-30 días; más uno vencido.
    for title, offset in (("vencido", -5), ("en 3", 3), ("en 10", 10), ("en 25", 25)):
        Document.objects.create(
            title=title,
            doc_type=doc_type,
            content_type=content_type,
            object_id=aircraft.pk,
            file_path=f"seg/{title}.pdf",
            issue_date=date(2026, 1, 1),
            expiry_date=TODAY + timedelta(days=offset),
        )
    return {"centre": centre, "other": other}


@pytest.fixture
def admin(world):
    User.objects.create_superuser("admin", "a@test.com", "password")
    client = Client()
    assert client.login(username="admin", password="password")
    return client


@pytest.fixture
def pdf_elements(monkeypatch):
    """Lo que la vista entrega a `apps.core.pdf`, sin dejar de generar el PDF."""
    recorded = {}
    real = corepdf.pdf_response

    def pdf_response(elements, letterhead, filename, **kwargs):
        recorded["elements"] = list(elements)
        recorded["letterhead"] = letterhead
        recorded["response"] = real(elements, letterhead, filename, **kwargs)
        return recorded["response"]

    monkeypatch.setattr(corepdf, "pdf_response", pdf_response)
    return recorded


def _tables(elements):
    return [element for element in elements if hasattr(element, "_cellvalues")]


def _cell_text(cell):
    """El texto de una celda; reportlab guarda el flowable dentro de una secuencia."""
    while isinstance(cell, (list, tuple)):
        cell = cell[0]
    return cell.getPlainText() if hasattr(cell, "getPlainText") else str(cell)


def _pdf_text(content):
    from pypdf import PdfReader

    return "\n".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)


def _table_headed(elements, *first_cells):
    """LV-524: la hoja abre con cifras y «qué hay que resolver»; cada tabla se busca
    por su encabezado y no por su posición."""
    return next(
        table
        for table in _tables(elements)
        if tuple(_cell_text(c) for c in table._cellvalues[0])[: len(first_cells)]
        == first_cells
    )


def _by_centre(elements):
    return _table_headed(elements, "Centro de costo", "Nombre")


# -- R1 ---------------------------------------------------------------------


def test_no_table_of_the_pdf_leaves_the_page(admin, pdf_elements):
    """Lo midido: la tabla por faena se cortaba a ambos lados y perdía el código y la
    última columna. Ahora cada tabla cabe en el ancho útil, con nombres de 80+ caracteres
    (con espacios y sin ellos)."""
    response = admin.get(reverse("compliance-report-pdf"))
    assert response.status_code == 200

    usable = corepdf.usable_width()
    tables = _tables(pdf_elements["elements"])
    assert len(tables) >= 2
    for table in tables:
        width, _height = table.wrap(usable, 10**6)
        assert width <= usable + 0.01, f"{width} pt en una hoja de {usable} pt"
        assert sum(table._colWidths) <= usable + 0.01


def test_the_long_names_wrap_instead_of_widening_the_table(admin, pdf_elements):
    admin.get(reverse("compliance-report-pdf"))

    by_cost_center = _by_centre(pdf_elements["elements"])
    names = [_cell_text(row[1]) for row in by_cost_center._cellvalues[1:]]
    assert LONG_NAME in names and UNBROKEN in names
    heights = [by_cost_center._rowHeights[i] for i in (1, 2)]
    assert max(heights) > 2 * 9.5  # la fila creció hacia abajo, no hacia los lados


def test_the_cost_center_code_and_the_last_column_reach_the_paper(admin, pdf_elements):
    """El defecto visible: «CC901» y «Vence <=30d» se iban de la página."""
    text = _pdf_text(admin.get(reverse("compliance-report-pdf")).content)

    assert "CC-LARGO" in text.replace("\n", "")
    assert "16–30" in text


# -- R2 ---------------------------------------------------------------------


def test_expiring_within_30_days_is_the_sum_of_the_three_buckets(world):
    report = build_compliance_report()

    totals = report["totals"]
    assert (totals["due_7"], totals["due_15"], totals["due_30"]) == (1, 1, 1)
    assert totals["due_horizon"] == 3
    # El resumen, la comparación y la tabla por faena cuentan lo mismo.
    assert str(totals["due_horizon"]) in _summary_sentence(report)
    row = report["by_cost_center"][0]
    assert row["due_horizon"] == row["due_7"] + row["due_15"] + row["due_30"]


def test_the_comparison_reads_the_same_number_as_the_summary(world):
    report = build_compliance_report()
    comparison = compare_periods(report, report)

    expiring = next(r for r in comparison if r["label"] == "Por vencer en 30 días")
    assert expiring["current"] == report["totals"]["due_horizon"] == 3
    assert expiring["current"] != report["totals"]["due_30"]  # el tramo 16-30 es 1


def test_the_previous_period_from_a_snapshot_is_the_same_accumulated_number(world):
    """Las instantáneas guardan los **tres tramos por separado** (`due_7`, `due_15`,
    `due_30`): el acumulado del período anterior se reconstruye exacto, y se compara con
    el acumulado de hoy."""
    snapshot = ComplianceSnapshot.objects.create(
        date=TODAY - timedelta(days=40),
        cost_center=None,
        total=10,
        valid=8,
        expired=2,
        due_7=2,
        due_15=1,
        due_30=1,
    )
    report = build_compliance_report()
    previous = {
        "totals": totals_from_snapshot(snapshot),
        "resolution": report["resolution"],
    }

    assert previous["totals"]["due_horizon"] == 4
    expiring = next(
        r
        for r in compare_periods(report, previous)
        if r["label"] == "Por vencer en 30 días"
    )
    assert (expiring["current"], expiring["previous"], expiring["delta"]) == (3, 4, -1)
    assert expiring["direction"] == "better"  # menos por vencer es mejor


def test_the_screen_and_the_pdf_show_the_accumulated_figure(admin, pdf_elements, world):
    context = admin.get(reverse("compliance-report")).context
    expiring = next(
        r for r in context["comparison"] if r["label"] == "Por vencer en 30 días"
    )
    assert expiring["current"] == 3

    admin.get(reverse("compliance-report-pdf"))
    comparison = _table_headed(pdf_elements["elements"], "KPI")
    rows = {_cell_text(r[0]): _cell_text(r[1]) for r in comparison._cellvalues[1:]}
    assert rows["Por vencer en 30 días"] == "3"


# -- R3 ---------------------------------------------------------------------

BUCKET_LABELS = ["Vence 0–7 d", "Vence 8–15 d", "Vence 16–30 d"]


def test_the_buckets_are_labelled_as_what_they_are():
    assert COST_CENTER_HEADERS[-3:] == BUCKET_LABELS
    assert not [h for h in COST_CENTER_HEADERS if "<=" in h]


@pytest.mark.parametrize("route", ["compliance-report-csv", "compliance-report-xlsx"])
def test_the_exports_carry_the_bucket_labels(admin, route):
    content = admin.get(reverse(route)).content
    if route.endswith("csv"):
        text = content.decode("utf-8-sig")
    else:
        from openpyxl import load_workbook

        sheet = load_workbook(BytesIO(content))["Resumen"]
        text = ",".join(str(cell.value) for cell in sheet[1])
    for label in BUCKET_LABELS:
        assert label in text


def test_the_screen_labels_its_columns_with_the_same_ranges(admin):
    html = admin.get(reverse("compliance-report")).content.decode()

    for label in ("0–7 d", "8–15 d", "16–30 d"):
        assert label in html
    assert "≤7 d" not in html and "≤15 d" not in html and "≤30 d" not in html


def test_the_pdf_and_the_word_carry_the_bucket_labels(admin, pdf_elements):
    from docx import Document as WordDocument

    admin.get(reverse("compliance-report-pdf"))
    header = [
        _cell_text(c) for c in _by_centre(pdf_elements["elements"])._cellvalues[0]
    ]
    assert header[-3:] == BUCKET_LABELS

    word = WordDocument(BytesIO(admin.get(reverse("compliance-report-docx")).content))
    by_centre = next(t for t in word.tables if t.rows[0].cells[1].text == "Nombre")
    assert [c.text for c in by_centre.rows[0].cells][-3:] == BUCKET_LABELS


# -- R4 ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "delta,expected",
    [(0, "0"), (0.0, "0"), (2, "+2"), (-1, "−1"), (1.5, "+1,5"), (-2.5, "−2,5")],
)
def test_the_variation_reads_as_a_person_writes_it(delta, expected):
    assert format_delta(delta) == expected


def test_the_pdf_prints_no_apostrophe_on_the_variation(admin, pdf_elements):
    """`neutralize` protege hojas de cálculo; un PDF no ejecuta fórmulas y el apóstrofo
    salía impreso (`'+0`)."""
    admin.get(reverse("compliance-report-pdf"))

    comparison = _table_headed(pdf_elements["elements"], "KPI")
    variations = [_cell_text(row[2]) for row in comparison._cellvalues[1:]]
    assert variations == ["0"] * len(variations)
    every_cell = [
        _cell_text(c)
        for t in _tables(pdf_elements["elements"])
        for r in t._cellvalues
        for c in r
    ]
    assert not [text for text in every_cell if text.startswith("'")]


def test_a_text_that_looks_like_a_formula_is_plain_in_the_pdf_and_inert_in_the_xlsx(
    admin, pdf_elements, world
):
    world["other"].name = "-menos"
    world["other"].save()

    admin.get(reverse("compliance-report-pdf"))
    names = [
        _cell_text(r[1]) for r in _by_centre(pdf_elements["elements"])._cellvalues[1:]
    ]
    assert "-menos" in names  # tal cual: un PDF no ejecuta nada

    from openpyxl import load_workbook

    sheet = load_workbook(
        BytesIO(admin.get(reverse("compliance-report-xlsx")).content)
    )["Resumen"]
    texts = [
        cell.value
        for row in sheet.iter_rows()
        for cell in row
        if isinstance(cell.value, str)
    ]
    assert "'-menos" in texts  # en la planilla, siempre neutralizado
    assert "-menos" not in texts


# -- la frase y las fechas ---------------------------------------------------


def test_the_summary_sentence_does_not_say_current_twice(world):
    report = build_compliance_report()
    totals = report["totals"]

    with translation.override("es"):
        sentence = _summary_sentence(report)

    assert sentence.startswith(
        f"{totals['valid']} de {totals['total']} documentos están al día ("
    )
    assert "vigentes" not in sentence
    assert "," in sentence.split("(")[1].split("%")[0]  # coma decimal: 66,7 y no 66.7
    with translation.override("en"):
        assert "documents are up to date" in _summary_sentence(report)


def test_the_pdf_dates_are_dd_mm_yyyy(admin, pdf_elements):
    admin.get(reverse("compliance-report-pdf"))

    letterhead = pdf_elements["letterhead"]
    assert letterhead.date_text.endswith(TODAY.strftime("%d-%m-%Y"))
    text = _pdf_text(pdf_elements["response"].content)
    assert TODAY.strftime("%d-%m-%Y") in text
    assert TODAY.isoformat() not in text  # ninguna fecha ISO a la vista


def test_the_csv_keeps_iso_dates(admin):
    body = admin.get(reverse("compliance-report-csv")).content.decode("utf-8-sig")

    assert TODAY.isoformat() in body
