"""PR3 de la dirección visual técnica (`LV-451`): guardián de las ilustraciones `tk-*`.

Fija lo que no puede degradarse: que cada `tk-*.svg` sea un trazo técnico **heredado** (sin
colores propios dentro del dibujo, sin `var()`, `<style>`, `style=""`, texto ni imágenes
incrustadas), liviano, con `<symbol id="art">` y su `<use href="#art">` para verse suelto, y que
toda plantilla que lo dibuje lo haga con `#art` dentro de un `<svg aria-hidden="true">`.

`test_lv302_illustrations.py` sigue exigiendo `drone-scan.svg`, `permit-clipboard.svg` y
`route-map.svg`: aún hay plantillas con los doodles viejos (login, aeronaves, vuelos) y se
retiran en el PR de limpieza; por eso esa afirmación no cambia en este PR.
"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ILLUSTRATIONS = ROOT / "static" / "img" / "illustrations"
TEMPLATES = ROOT / "templates"

FORBIDDEN = re.compile(
    r"<style|\bstyle\s*=|var\(|<text|<image|<script|<foreignObject|\bon\w+\s*=|https?:",
    re.IGNORECASE,
)
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
TK_REFERENCE = re.compile(r"img/illustrations/(tk-[\w-]+\.svg)")


def _tk_svgs():
    return sorted(ILLUSTRATIONS.glob("tk-*.svg"))


def _without_root_tag(source: str) -> str:
    """El SVG sin su etiqueta raíz: ahí y sólo ahí viven los hex de respaldo."""
    return re.sub(r"<svg\b[^>]*>", "", source, count=1)


def test_the_first_batch_exists():
    names = {p.name for p in _tk_svgs()}
    assert {"tk-operator.svg", "tk-quad-top.svg"} <= names


@pytest.mark.parametrize("path", _tk_svgs(), ids=lambda p: p.name)
class TestEachTechnicalIllustration:
    def test_it_parses_and_has_the_art_symbol_and_its_use(self, path):
        source = path.read_text(encoding="utf-8")
        root = ET.fromstring(source)
        assert root.tag.endswith("svg")
        assert '<symbol id="art"' in source
        assert '<use href="#art"' in source

    def test_it_is_light(self, path):
        assert path.stat().st_size <= 6_000

    def test_it_carries_no_code_text_or_frozen_tone(self, path):
        body = _without_root_tag(path.read_text(encoding="utf-8"))
        assert not FORBIDDEN.search(body), path.name
        # Los hex de la raíz son el respaldo del tema claro; dentro del dibujo, ninguno.
        assert not HEX.search(body), path.name


class TestTheTemplatesDrawMarksSafely:
    """LV-603: las `tk-*` ya no se dibujan; las listas llevan la placa con el glifo de su sección."""

    def test_the_shared_partial_draws_the_plate_and_no_picture(self):
        html = (TEMPLATES / "generic" / "_empty_art.html").read_text(encoding="utf-8")
        assert 'include "generic/_glyph_plate.html"' in html
        assert "<img" not in html and "#art" not in html

    def test_no_template_uses_a_tk_file(self):
        used = [
            t.name
            for t in TEMPLATES.rglob("*.html")
            if TK_REFERENCE.search(t.read_text(encoding="utf-8"))
        ]
        assert used == []

    def test_the_operator_lists_use_the_operator_glyphs(self):
        for name, glyph in (
            ("_operator_rows.html", "icon-operator-list"),
            ("_operatorassignment_rows.html", "icon-operatorassignment-list"),
            ("_qualification_rows.html", "icon-qualification-list"),
        ):
            text = (TEMPLATES / "registry" / name).read_text(encoding="utf-8")
            assert f'glyph="{glyph}"' in text, name

    def test_the_generic_empty_list_uses_a_neutral_glyph(self):
        text = (TEMPLATES / "generic" / "_table_body.html").read_text(encoding="utf-8")
        assert 'glyph="icon-work-tray"' in text
