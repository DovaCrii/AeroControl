"""LV-523: el catastro (R1, R4, R6, R7) y la fecha DD-MM-AAAA, con CSV en ISO."""

from datetime import date, timedelta
from io import BytesIO

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.core import pdf as corepdf

from .models import Aircraft, CostCenter, Operator

LONG = "Fabricante de aeronaves no tripuladas con razon social muy larga " * 2


@pytest.fixture
def world(db):
    centre = CostCenter.objects.create(code="CC1", name="Faena")
    for number in range(19):  # no caben en lo que queda de la primera hoja
        Aircraft.objects.create(
            registration=f"RPA-{number:03d}",
            manufacturer=LONG if number == 0 else "DJI",
            model="-1" if number == 1 else "M300",
            serial_number=f"SN{number:012d}",
            cost_center=centre,
            insurance_expiry=date(2027, 1, 5) + timedelta(days=number),
        )
    Operator.objects.create(full_name="-Ana Rivas", cost_center=centre)
    return centre


@pytest.fixture
def client(world):
    User.objects.create_superuser("root", "r@test.com", "password")
    c = Client()
    assert c.login(username="root", password="password")
    return c


@pytest.fixture
def elements(monkeypatch):
    recorded = {}
    real = corepdf.pdf_response

    def pdf_response(els, letterhead, filename, **kwargs):
        recorded["elements"] = list(els)
        recorded["kwargs"] = kwargs
        recorded["response"] = real(els, letterhead, filename, **kwargs)
        return recorded["response"]

    monkeypatch.setattr(corepdf, "pdf_response", pdf_response)
    return recorded


def _pages(content):
    from pypdf import PdfReader

    return [p.extract_text() for p in PdfReader(BytesIO(content)).pages]


def test_the_fleet_sheet_carries_the_table_and_not_two_lines(client, elements):
    """R7: la tabla cabía en una hoja pero no en lo que quedaba de la primera, y se iba
    entera a la segunda."""
    pages = _pages(client.get(reverse("registry-roster-pdf")).content)

    # LV-524: la primera hoja es la de conclusión y acciones; la flota abre la segunda.
    assert "Qué hay que resolver" in pages[0]
    assert "RPA-000" in pages[1] and "RPA-010" in pages[1]


def test_no_table_of_the_roster_leaves_the_landscape_page(client, elements):
    client.get(reverse("registry-roster-pdf"))

    page = elements["kwargs"]["pagesize"]
    usable = corepdf.usable_width(page)
    tables = [e for e in elements["elements"] if hasattr(e, "_cellvalues")]
    assert len(tables) == 5  # cifras, por resolver, por faena, flota y personal
    for table in tables:
        assert table.wrap(usable, 10**6)[0] <= usable + 0.01


def test_the_roster_pdf_has_no_apostrophe_and_dd_mm_yyyy_dates(client, elements):
    text = "\n".join(_pages(client.get(reverse("registry-roster-pdf")).content))

    assert "'-Ana" not in text and "-Ana Rivas" in text
    assert "05-01-2027" in text and "2027-01-05" not in text


def test_the_xlsx_dates_are_real_and_the_texts_stay_inert(client):
    from openpyxl import load_workbook

    sheet = load_workbook(BytesIO(client.get(reverse("registry-roster-xlsx")).content))[
        "Flota"
    ]
    head = next(r for r in sheet.iter_rows() if r[0].value == "Matrícula")
    column = next(c.column for c in head if str(c.value).startswith("Vencimiento"))
    cell = sheet.cell(row=head[0].row + 1, column=column)
    assert cell.number_format == "dd-mm-yyyy" and cell.value.date() == date(2027, 1, 5)
    texts = [
        c.value for row in sheet.iter_rows() for c in row if isinstance(c.value, str)
    ]
    assert "'-1" in texts and "-1" not in texts


def test_the_csv_keeps_iso_dates(client):
    body = client.get(reverse("registry-roster-csv")).content.decode("utf-8-sig")

    assert "2027-01-05" in body and timezone.localdate().isoformat() in body
