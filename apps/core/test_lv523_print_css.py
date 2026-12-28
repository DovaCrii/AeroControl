"""LV-523 (R5): el papel es claro y las tablas son tablas, sea cual sea el tema o el ancho.

No hay navegador en la suite: se comprueba sobre el CSS lo que se midió con Edge (CDP
`Page.printToPDF`, tema oscuro): (1) la hoja A4 mide menos de 768 px y `UX-10` apilaba cada fila
como tarjeta, y (2) el tema oscuro seguía vivo en todo lo que lee un token.
"""

import re
from pathlib import Path

CSS = Path(__file__).resolve().parents[2] / "static" / "css"
APP = (CSS / "app.css").read_text(encoding="utf-8")
IDENTITY = (CSS / "identity.css").read_text(encoding="utf-8")


def _block(text, opener):
    """El cuerpo (con llaves balanceadas) del primer bloque que empieza en `opener`."""
    start = text.index(opener) + len(opener)
    depth, i = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[start : i - 1]


def _print_block(text):
    # El bloque de impresión de UX-06 (app.css) o el de la hoja de informes (identity.css).
    marker = "UX-06" if text is APP else "LV-319: la hoja impresa"
    return _block(text[text.index(marker) :], "@media print {")


def test_a_printed_table_is_not_stacked_as_cards():
    """Cada regla de apilado de `UX-10` se deshace en papel."""
    mobile = APP[APP.index("UX-10 · La fila se apila") :]
    mobile = _block(mobile, "@media (max-width: 767.98px) {")
    assert "display: block" in mobile  # la regla existe en pantalla angosta
    paper = _print_block(APP)
    for selector in (
        ".table-responsive table { display: table; }",
        ".table-responsive tr { display: table-row; }",
        ".table-responsive tbody { display: table-row-group; }",
        ".table-responsive tbody td[data-label]::before { content: none; }",
    ):
        assert selector in paper, selector
    assert "display: table-header-group" in paper and "display: table-cell" in paper


def test_paper_cells_wrap_and_use_a_paper_size_font():
    paper = _print_block(APP)

    assert "white-space: normal !important" in paper
    assert re.search(r"\.table td \{ font-size: 8\.5pt; \}", paper)


def _declared_tokens(block):
    return set(re.findall(r"(--(?:ac|sev|id)-[a-z0-9-]+)\s*:", block))


def test_the_paper_keeps_white_surfaces_and_dark_ink():
    """LV-600: antes exigía reasignar en papel cada token que redefinía el tema oscuro. Sin él, el
    bloque sigue haciendo falta porque la pantalla pinta capas grises: el papel las vuelve blancas
    y conserva tinta, severidades y colores de sección legibles."""
    block = _block(APP[APP.index("LV-523 (R5): papel claro") :], "html body {")
    paper = dict(re.findall(r"(--[a-z0-9-]+):\s*(#[0-9a-f]{6});", block))

    for surface in ("--ac-bg", "--ac-surface", "--ac-surface-raised"):
        assert paper[surface] == "#ffffff", surface
    for token in ("--ac-text", "--ac-text-secondary", "--sev-critical-text"):
        assert token in paper, token
    assert "--id-tile" in _declared_tokens(
        _block(IDENTITY[IDENTITY.index("LV-523 (R5): papel claro") :], "html body {")
    )
    assert "html body {" in IDENTITY
