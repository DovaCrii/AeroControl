"""LV-473 (PR4): lo que `hab_sheets` predice para la sección 2 es lo que Edge imprime.

El cuerpo de cada hoja es `overflow: hidden`: una estimación corta recorta una fila contra el
pie sin avisar. Con un navegador sin cabeza (`--print-to-pdf`) y `pypdf` se mide dónde cae lo
último de cada hoja y se exige que quede sobre el pie, con el caso real (12 faenas, 13 drones:
la tabla en una hoja y las acciones con la matriz en la segunda) y el pesado (20 faenas, 47
drones). Es la medición que fija las constantes `V3_HAB_*` de `pagination.py`; si se cambia el
CSS o la plantilla, se vuelve a correr y se ajustan.
"""

import pytest

from apps.reporting import layout3_case
from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _pdf_of
from apps.reporting.test_lv445_manual_pdf import FOOT_LIMIT_PT, _lowest
from apps.reporting.test_lv464_fleet_templates import login, render

pytestmark = pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome para imprimir")


def _bottom(block):
    """Qué texto de un bloque queda más abajo (y si es exacto)."""
    kind = block["kind"]
    if kind == "site":
        named = [d["registration"] for d in block["drones"] if d["registration"]]
        return (named[-1], False) if named else (block["code"], True)
    if kind == "action":
        return (block["owner_role"].split()[-1], False)
    if kind == "matrix":
        return ("Operadores nombrados", False)
    return (block["text"][:20], False)


@pytest.mark.parametrize("variant", ["proto", "heavy"])
def test_the_habilitation_sheets_print_where_the_reparto_says(
    client, db, tmp_path, variant
):
    pytest.importorskip("pypdf")
    from pypdf import PdfReader

    login(client)
    data = (
        layout3_case.prototype_payload()
        if variant == "proto"
        else layout3_case.heavy_payload()
    )
    response = render(client, data)
    sheets = response.context["hab_sheets"]
    total = response.context["total_pages"]
    pdf = PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))

    assert len(pdf.pages) == total
    for sheet in sheets:
        flat = " ".join(pdf.pages[sheet["page"] - 1].extract_text().split())
        assert f"Página {sheet['page']} de {total}" in flat
        assert "Habilitación por Centro de Costo" in flat
        for block in sheet["rows"]:
            needle, exact = _bottom(block)
            y = _lowest(pdf, sheet["page"], needle, exact)
            assert y is not None and y > FOOT_LIMIT_PT, (block["kind"], needle, y)
    if variant == "proto":
        assert [len(s["rows"]) for s in sheets] == [12, 11]
    print(f"\nMEDIDO {variant}: hojas={len(sheets)} páginas={total}")
    for sheet in sheets:
        lowest = min(
            _lowest(pdf, sheet["page"], *_bottom(block)) for block in sheet["rows"]
        )
        print(
            f"  hoja {sheet['page']}: último texto a {round(1123 - lowest / 0.75, 1)} px"
        )


@pytest.mark.parametrize("variant", ["proto", "heavy"])
def test_the_summary_and_the_permit_sheets_stay_above_the_footer(
    client, db, tmp_path, variant
):
    pytest.importorskip("pypdf")
    from pypdf import PdfReader

    login(client)
    data = (
        layout3_case.prototype_payload()
        if variant == "proto"
        else layout3_case.heavy_payload()
    )
    response = render(client, data)
    pdf = PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))

    # LV-474: lo último de la hoja 2 es «Cómo leer este informe» (ya no hay «Dotación»).
    summary = _lowest(pdf, 2, "cuándo renovar")
    assert summary is not None and summary > FOOT_LIMIT_PT
    for sheet in response.context["permit_sheets"]:
        end = _lowest(pdf, sheet["page"], "OBSERVACI")
        assert end is not None and end > FOOT_LIMIT_PT
    print(
        f"\nHOJA 2 {variant}: Dotación a",
        round(1123 - summary / 0.75, 1),
        "px",
    )
