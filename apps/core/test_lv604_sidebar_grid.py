"""`LV-604`: la barra lateral sobre una sola rejilla (`static/css/sidebar-grid.css`).

El propietario: «administrar bien los bordes de la barra lateral para que quede bien y bien
distribuida». Las medidas en el navegador (todas las filas de 12 a 268 px, texto a 53 px) no se pueden
afirmar desde Python; aquí se vigila lo que las produce.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SHEET = ROOT / "static" / "css" / "sidebar-grid.css"
CSS = re.sub(r"/\*.*?\*/", "", SHEET.read_text(encoding="utf-8"), flags=re.S)


def _body(selector):
    """Cuerpo de la regla cuya lista de selectores es exactamente `selector`."""
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        if " ".join(selectors.split()) == selector:
            return body
    raise AssertionError(selector)


def test_the_grid_is_screen_only_and_loads_after_the_shell_colours():
    base = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    link = '{% static \'css/sidebar-grid.css\' %}" media="screen"'

    assert base.index("css/shell.css") < base.index(link)


def test_both_side_margins_match_once_the_right_border_is_counted():
    body = _body("html:root .sidebar")

    assert "padding: 12px 11px 12px 12px !important" in body
    assert "border-right: 1px solid var(--ac-shell-border)" in body
    assert "box-shadow: none" in body


def test_every_row_has_the_same_height_and_the_same_text_column():
    rows = _body("html:root .sidebar a.nav-item, html:root .sidebar .nav-group-toggle")
    item = _body("html:root .sidebar a.nav-item")
    toggle = _body("html:root .sidebar .nav-group-toggle")
    root = _body("html:root .sidebar")

    assert "min-height: var(--nav-row)" in rows
    # Columna de texto = columna de icono + icono de 18 px + separación de 10 px.
    assert "--nav-icon-x: 13px" in root and "--nav-text-x: 41px" in root
    assert "gap: 10px" in item and "var(--nav-icon-x)" in item
    assert "var(--nav-text-x)" in toggle


def test_the_section_edge_has_no_box_around_it():
    assert "border: 0" in _body("html:root .sidebar .nav-group")
    edge = _body("html:root .sidebar .nav-group::after")
    assert "inset: 0 auto 0 0" in edge and "width: 3px" in edge


def test_help_and_administration_sit_at_the_foot_and_show_their_icon():
    assert "margin-top: auto" in _body("html:root .sidebar .nav-admin-zone")
    icon = _body(
        "html:root .sidebar .nav-group > .nav-group-icon, "
        "html:root .sidebar .nav-group > .nav-rail-icon"
    )
    assert "display: block" in icon and "left: var(--nav-icon-x)" in icon


def test_the_focus_outline_is_drawn_inside_the_row():
    body = _body(
        "html:root .sidebar a:focus-visible, "
        "html:root .sidebar .nav-group-toggle:focus-visible"
    )
    assert "outline-offset: -2px" in body


def test_the_column_reaches_the_end_of_the_page():
    """El `aside` mide una ventana; el fondo lo pinta además su contenedor, de alto completo."""
    assert "var(--ac-shell-bg)" in _body("body > .d-flex")
    assert "--nav-column: 72px" in _body("body > .d-flex:has(> .sidebar.is-collapsed)")
