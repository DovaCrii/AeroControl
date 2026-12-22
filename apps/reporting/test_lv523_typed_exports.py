"""LV-523 (R6, R8): el XLSX con tipos reales y el Word con membrete.

- **R6** los números y las fechas se escriben como tales (con formato y a la derecha); los
  **textos** se siguen neutralizando siempre, también los que parecen número (`-1`, `+56...`).
- **R8** el Word lleva logo, título, fecha de corte y «Página X de Y» (campos de Word).
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO

from docx import Document
from openpyxl import load_workbook

from apps.core.exports import display_value
from apps.reporting.export import Table, to_docx, to_xlsx


def _sheet(table, **kwargs):
    return load_workbook(BytesIO(to_xlsx([table], **kwargs))).active


def _table(rows, footer=None):
    return Table(
        headers=("Texto", "Entero", "Decimal", "Fecha"),
        rows=rows,
        sheet="Datos",
        footer=footer,
    )


def test_numbers_and_dates_are_real_types_with_a_format():
    sheet = _sheet(_table([("a", 18, 77.8, date(2026, 12, 22))]))

    assert sheet["B2"].value == 18 and sheet["B2"].data_type == "n"
    assert sheet["C2"].value == 77.8 and sheet["C2"].number_format == "0.0#"
    assert isinstance(sheet["D2"].value, datetime)
    assert sheet["D2"].number_format == "dd-mm-yyyy"
    assert sheet["B2"].number_format == "0"


def test_decimal_and_aware_datetimes_are_typed_too():
    sheet = _sheet(
        _table(
            [("a", 1, Decimal("2.5"), datetime(2026, 12, 22, 3, tzinfo=timezone.utc))]
        )
    )

    assert sheet["C2"].value == 2.5
    assert sheet["D2"].number_format == "dd-mm-yyyy"


def test_numbers_and_dates_are_right_aligned_with_their_header():
    sheet = _sheet(_table([("a", 1, 1.5, date(2026, 1, 2)), ("b", 2, 2.5, "—")]))

    for coordinate in ("B1", "C1", "D1", "B2", "C2", "D2", "D3"):
        assert sheet[coordinate].alignment.horizontal == "right", coordinate
    assert sheet["A1"].alignment.horizontal != "right"


def test_text_that_looks_like_a_number_or_a_formula_stays_neutralised_text():
    """La protección depende del tipo que entrega el informe, no de cómo se ve el valor."""
    values = ["-1", "+56912345678", "=1+1", "@cuenta", "-menos"]
    sheet = _sheet(_table([(v, v, v, v) for v in values]))

    for row in range(2, 2 + len(values)):
        for column in "ABCD":
            cell = sheet[f"{column}{row}"]
            assert cell.data_type == "s", cell.coordinate
            assert cell.value == "'" + values[row - 2]


def test_a_real_negative_number_is_a_number():
    sheet = _sheet(_table([("a", -1, -2.5, date(2026, 1, 1))]))

    assert sheet["B2"].value == -1 and sheet["B2"].data_type == "n"


def test_the_footer_numbers_are_typed_and_bold():
    sheet = _sheet(_table([("a", 1, 1.5, None)], footer=("TOTAL", 5, 2.5, "")))

    assert sheet["B3"].value == 5 and sheet["B3"].font.bold
    assert sheet["C3"].number_format == "0.0#"


def test_the_width_of_a_date_column_is_the_width_of_a_date():
    sheet = _sheet(_table([("a", 1, 1.5, date(2026, 1, 1))]))

    assert (
        sheet.column_dimensions["D"].width == 12
    )  # 10 caracteres + 2, no «2026-01-01 00:00:00»


def test_display_value_reads_like_chile_writes():
    assert display_value(date(2026, 12, 2)) == "02-12-2026"
    assert display_value(77.8) == "77,8"
    assert display_value(None) == ""
    assert display_value(18) == "18"
    assert display_value("-1") == "-1"  # sin apóstrofo: no es una celda de planilla


def _word(**kwargs):
    table = Table(headers=("A", "B"), rows=(("x", 1.5), ("y", date(2026, 1, 2))))
    return Document(BytesIO(to_docx("Titulo", [("table", table)], **kwargs)))


def test_the_word_has_a_letterhead_with_logo_reference_and_cut_off():
    document = _word(as_of=date(2026, 10, 26), reference="Ref. CUM-20261026")

    section = document.sections[0]
    assert len(section.header._element.xpath(".//pic:pic")) == 1
    header = "\n".join(p.text for p in section.header.paragraphs)
    assert "Ref. CUM-20261026" in header and "26-10-2026" in header
    assert document.paragraphs[0].text == "Titulo"


def test_the_word_numbers_its_pages_with_word_fields():
    footer = _word().sections[0].footer._element

    assert [f.text.strip() for f in footer.xpath(".//w:instrText")] == [
        "PAGE",
        "NUMPAGES",
    ]
    assert "Página" in "".join(p.text for p in _word().sections[0].footer.paragraphs)


def test_the_word_cells_use_chilean_dates_and_decimals():
    rows = [[c.text for c in row.cells] for row in _word().tables[0].rows]

    assert rows[1] == ["x", "1,5"] and rows[2] == ["y", "02-01-2026"]
