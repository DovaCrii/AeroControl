"""LV-464: lo que `fleet_sheets` predice para la sección 6 es lo que Edge imprime.

El cuerpo de cada hoja es `overflow: hidden`: una estimación corta recorta un bloque
contra el pie sin avisar. Con un navegador sin cabeza (`--print-to-pdf`) y `pypdf` se mide
dónde cae lo último de cada bloque y se exige que quede sobre el pie. Es la medición que
fija `V2_FLEET_*` y `V2_GROUNDED_*` en `pagination.py`; si se cambia el CSS o la
plantilla de la hoja, se vuelve a correr y se ajustan las constantes. Lo mismo para la
hoja 2: lo último de «Dotación al corte» tiene que quedar sobre el pie.
"""

import pytest

from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _pdf_of
from apps.reporting.test_lv445_manual_pdf import FOOT_LIMIT_PT, _lowest
from apps.reporting.test_lv464_fleet_templates import (
    heavy_payload,
    payload,
    reader,  # noqa: F401  (fixture)
    render,
)

pytestmark = pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome para imprimir")

#: Qué texto de cada tipo de bloque queda más abajo.
BOTTOM = {
    "cc": lambda b: (b["code"] or "Sin faena asignada", True),
    "grounded": lambda b: (b["registration"], True),
    "incident": lambda b: ("DGAC:", False),
    "late": lambda b: ("cargado el", False),
    "none_grounded": lambda b: ("Todos los drones de la flota", False),
    "none_incident": lambda b: ("Sin incidentes en el período.", False),
}


@pytest.mark.parametrize("variant", ["base", "heavy"])
def test_the_fleet_sheets_print_where_the_reparto_says(reader, tmp_path, variant):  # noqa: F811
    pytest.importorskip("pypdf")
    from pypdf import PdfReader

    data = payload() if variant == "base" else heavy_payload()
    response = render(reader, data)
    sheets = response.context["fleet_sheets"]
    total = response.context["total_pages"]
    pdf = PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))

    assert len(pdf.pages) == total
    for sheet in sheets:
        flat = " ".join(pdf.pages[sheet["page"] - 1].extract_text().split())
        assert f"Página {sheet['page']} de {total}" in flat
        assert "Flota al corte e incidentes" in flat
        for block in sheet["rows"]:
            needle, exact = BOTTOM[block["kind"]](block)
            y = _lowest(pdf, sheet["page"], needle, exact)
            assert y is not None and y > FOOT_LIMIT_PT, (block["kind"], needle, y)
    print(f"\nMEDIDO {variant}: hojas={len(sheets)} páginas={total}")
    for sheet in sheets:
        lowest = min(
            _lowest(
                pdf, sheet["page"], BOTTOM[b["kind"]](b)[0], BOTTOM[b["kind"]](b)[1]
            )
            for b in sheet["rows"]
        )
        print(
            f"  hoja {sheet['page']}: último texto a {round(1123 - lowest / 0.75, 1)} px"
        )


def test_the_summary_staff_rows_stay_above_the_footer(reader, tmp_path):  # noqa: F811
    pytest.importorskip("pypdf")
    from pypdf import PdfReader

    response = render(reader, payload())
    pdf = PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))

    for needle in ("Incidentes del período", "Drones operativos al corte"):
        y = _lowest(pdf, 2, needle)
        assert y is not None and y > FOOT_LIMIT_PT, (needle, y)
    print(
        "\nHOJA 2: Incidentes del período a",
        round(1123 - _lowest(pdf, 2, "Incidentes del período") / 0.75, 1),
        "px",
    )
