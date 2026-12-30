"""`LV-671`: curvas de nivel en el fondo, sólo en pantallas anchas.

La línea se aleja siempre del color del texto (más clara que el fondo de trabajo, más oscura que la
barra y el menú), así que el contraste del texto no puede bajar.
"""

import re
from pathlib import Path
from xml.etree import ElementTree

import pytest

ROOT = Path(__file__).resolve().parents[2]
CSS_DIR = ROOT / "static" / "css"
SHEET = CSS_DIR / "surface.css"
IMAGES = ROOT / "static" / "img" / "surface"
SVG = "{http://www.w3.org/2000/svg}"


def _rules():
    return re.sub(r"/\*.*?\*/", "", SHEET.read_text(encoding="utf-8"), flags=re.S)


def _luminance(colour):
    values = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _token(sheet, name):
    text = (CSS_DIR / sheet).read_text(encoding="utf-8")
    return re.search(rf"--{name}:\s*(#[0-9a-fA-F]{{6}});", text).group(1)


def _lines(name):
    root = ElementTree.fromstring((IMAGES / name).read_bytes())
    return root.find(f"{SVG}g")


def test_the_line_moves_away_from_the_text_colour():
    light = _lines("contour-light.svg").get("stroke")
    dark = _lines("contour-dark.svg").get("stroke")
    assert _luminance(light) > _luminance(_token("app.css", "ac-bg"))
    assert _luminance(dark) < _luminance(_token("shell.css", "ac-shell-bg"))


def test_both_themes_draw_the_same_curves():
    light = _lines("contour-light.svg")
    dark = _lines("contour-dark.svg")
    assert [p.get("d") for p in light] == [p.get("d") for p in dark]


def test_the_sheet_is_screen_only_and_loads_after_tables():
    base = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    link = '{% static \'css/surface.css\' %}" media="screen"'
    assert base.index("css/tables.css") < base.index(link)


def test_it_only_paints_wide_screens_and_yields_to_contrast_preferences():
    rules = _rules()
    assert "@media (min-width: 769px) and (forced-colors: none)" in rules
    off = re.search(r"@media \(prefers-contrast: more\) \{(.*?)\}\s*\}", rules, re.S)
    assert off and "background-image: none" in off.group(1)
    for target in ("#main-content", ".navbar.navy", ".sidebar"):
        assert target in off.group(1)


@pytest.mark.parametrize("word", ["gradient", "box-shadow", "animation"])
def test_it_adds_no_effects(word):
    assert word not in _rules()


def test_it_stays_under_four_kilobytes():
    files = [SHEET, IMAGES / "contour-light.svg", IMAGES / "contour-dark.svg"]
    assert sum(len(f.read_bytes().replace(b"\r\n", b"\n")) for f in files) < 4096
