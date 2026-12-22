"""LV-505: las ilustraciones son dibujos técnicos de línea, no «doodles» de caricatura.

Las `tk-*` tienen su propio guardián (`test_tk_illustrations.py`); aquí van las demás, que
se cargan con `<img>` sobre la lámina clara `.illus-tile` y por eso llevan sus colores.
"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ILLUSTRATIONS = ROOT / "static" / "img" / "illustrations"

# Pizarra de línea, turquesa de la app y tres rellenos planos. Nada más.
PALETTE = {"#33465f", "#087f78", "#e3eaf2", "#cfe9e5", "#ffffff"}
SQUARE_400 = {"data", "drone-scan", "maintenance", "survey"}
FORBIDDEN = re.compile(
    r"<style|\bstyle\s*=|<text|<image|<animate|Gradient|<filter|url\(", re.IGNORECASE
)


def _drawings():
    return sorted(
        p for p in ILLUSTRATIONS.glob("*.svg") if not p.name.startswith("tk-")
    )


def test_the_sixteen_drawings_are_there():
    assert len(_drawings()) == 16


@pytest.mark.parametrize("path", _drawings(), ids=lambda p: p.name)
class TestEachDrawing:
    def test_it_is_a_light_titled_svg_with_its_own_view_box(self, path):
        root = ET.fromstring(path.read_text(encoding="utf-8"))
        side = 400 if path.stem in SQUARE_400 else 300
        expected = (
            "0 0 1200 600" if path.stem == "hero-planning" else f"0 0 {side} {side}"
        )
        assert root.get("viewBox") == expected
        assert root.get("role") == "img"
        assert root.get("aria-labelledby") == "t"
        assert root.find("{http://www.w3.org/2000/svg}title").text
        ceiling = 25_000 if path.stem == "hero-planning" else 15_000
        assert path.stat().st_size < ceiling

    def test_it_is_flat_line_art_in_the_app_palette(self, path):
        source = path.read_text(encoding="utf-8")
        assert not FORBIDDEN.search(source), path.name
        assert set(re.findall(r"#[0-9a-fA-F]{6}\b", source)) <= PALETTE, path.name
