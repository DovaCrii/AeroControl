"""`LV-643`: color de la barra. El propietario: «los colores de la barra y lo desplegado se ve
apagado».

Los colores se leen del CSS y el contraste se calcula (WCAG 2.1); la franja del grupo abierto es
un `color-mix(in srgb, …)`, que aquí se resuelve con la misma proporción que declara la hoja.
"""

import re
from pathlib import Path

import pytest

from apps.core.test_lv207_one_colour_per_section import contrast

CSS_DIR = Path(__file__).resolve().parents[2] / "static" / "css"
SECTIONS = ("flight", "compliance", "documents", "fleet", "sites", "reports")
OPEN = 'html:root .sidebar:not(.is-collapsed) .nav-group-toggle[aria-expanded="true"]'
STRIP = (
    "html:root .sidebar:not(.is-collapsed) .nav-group.has-current > "
    '.nav-group-toggle[aria-expanded="true"]'
)


def _css(name):
    text = (CSS_DIR / name).read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _token(name):
    return re.search(rf"{name}: (#[0-9a-f]{{6}});", _css("shell.css")).group(1)


def _mix(colour, base, share):
    pairs = [(int(colour[i : i + 2], 16), int(base[i : i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a * share + b * (1 - share)):02x}" for a, b in pairs)


def _body(selector):
    body = re.search(
        rf"(?m)^\s*{re.escape(selector)} \{{([^}}]*)\}}", _css("sidebar-grid.css")
    )
    assert body, selector
    return body


def _share():
    body = _body(STRIP)
    mix = re.search(
        r"color-mix\(in srgb, var\(--nav-section, var\(--ac-control-border\)\) (\d+)%, "
        r"var\(--ac-shell-raised\)\)",
        body.group(1),
    )
    assert mix, body.group(1)
    return int(mix.group(1)) / 100


@pytest.mark.parametrize("section", (*SECTIONS, "neutral"))
def test_each_accent_reaches_three_to_one_on_its_own_strip(section):
    accent = _token(
        "--ac-shell-edge" if section == "neutral" else f"--id-sec-{section}"
    )
    strip = _mix(accent, _token("--ac-shell-raised"), _share())

    assert contrast(accent, strip) >= 3, (accent, strip)
    # El título va en el texto del shell, encima de la franja.
    assert contrast(_token("--ac-shell-text"), strip) >= 4.5, strip


@pytest.mark.parametrize("section", SECTIONS)
def test_another_open_group_gets_a_neutral_strip(section):
    """Un solo grupo con color de fondo a la vez: el de la página actual."""
    body = _body(OPEN).group(1)

    assert "--nav-section" not in body
    assert "var(--ac-shell-selected) 60%, var(--ac-shell-raised)" in body
    strip = _mix(_token("--ac-shell-selected"), _token("--ac-shell-raised"), 0.6)
    assert contrast(_token(f"--id-sec-{section}"), strip) >= 3, strip
    assert contrast(_token("--ac-shell-text"), strip) >= 4.5, strip


def test_only_the_current_group_has_a_coloured_edge():
    assert "background: transparent;" in _body(
        "html:root .sidebar .nav-group::after"
    ).group(1)
    current = _body("html:root .sidebar .nav-group.has-current::after").group(1)
    assert "var(--nav-section, var(--ac-control-border))" in current


def test_the_row_icons_have_no_relief():
    body = _body("html:root .sidebar a.nav-item .nav-icon").group(1)

    for declaration in (
        "border-color: transparent",
        "background: none",
        "box-shadow: none",
    ):
        assert declaration in body


def test_the_current_row_stands_out_from_the_block():
    assert contrast(_token("--ac-shell-selected"), _token("--ac-shell-raised")) >= 1.4


def test_the_help_group_is_not_dimmed():
    assert not re.search(r"\.nav-admin-zone[^{}]*\{[^}]*opacity", _css("identity.css"))


def test_the_navigation_label_is_not_spaced_capitals():
    title = re.search(r"\.sidebar-toolbar-title \{([^}]*)\}", _css("app.css")).group(1)

    assert "font-size: var(--id-fs-xs)" in title and "font-weight: 600" in title
    assert "uppercase" not in title and "letter-spacing" not in title


def test_the_rail_still_hides_the_labels_after_the_row_font_size():
    """La letra de 14 px de las filas empata por encima de `font-size: 0` del modo icono."""
    css = " ".join(_css("sidebar-grid.css").split())

    assert (
        "html:root .sidebar.is-collapsed a.nav-item, "
        "html:root .sidebar.is-collapsed .nav-group-toggle { font-size: 0; }"
    ) in css
