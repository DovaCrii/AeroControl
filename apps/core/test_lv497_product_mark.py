"""`LV-497`: la marca de producto «Cordillera».

La marca se reemplaza en el sitio (misma ruta), así que las plantillas, el
manifest y las instantáneas de informes la toman sin cambiar. Lo que se vigila
es lo que esa decisión presupone del archivo.
"""

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from django.conf import settings

from apps.operations.test_lv430_flight_report import FORBIDDEN

BASE = Path(settings.BASE_DIR)
MARK = BASE / "static" / "img" / "aerocontrol-mark.svg"
# La copia que usa README.md.
README_MARK = BASE / "assets" / "aerocontrol-mark.svg"
MANIFEST = BASE / "static" / "manifest.webmanifest"
SVG = "{http://www.w3.org/2000/svg}"


@pytest.mark.parametrize("path", (MARK, README_MARK), ids=("static", "assets"))
class TestProductMark:
    def test_it_is_titled_with_the_product_name(self, path):
        root = ElementTree.fromstring(path.read_bytes())
        assert [t.text for t in root.iter(f"{SVG}title")] == ["AeroControl"]

    def test_its_view_box_is_square(self, path):
        root = ElementTree.fromstring(path.read_bytes())
        _, _, width, height = (float(v) for v in root.get("viewBox").split())
        assert width == height

    def test_it_carries_its_own_background(self, path):
        """Va sobre la barra azul y sobre tarjetas claras: no puede depender
        del color de lo que tenga detrás."""
        root = ElementTree.fromstring(path.read_bytes())
        _, _, width, height = (float(v) for v in root.get("viewBox").split())
        background = root.find(f"{SVG}rect")
        assert background is not None
        assert background.get("fill") == "#061326"
        assert float(background.get("width")) == width
        assert float(background.get("height")) == height

    def test_it_is_light_and_carries_no_code_or_external_links(self, path):
        data = path.read_bytes()
        assert len(data) <= 10_000
        assert not FORBIDDEN.search(data.decode("utf-8"))
        assert not re.search(r"<script|href=[\"']http", data.decode("utf-8"))


def test_readme_copy_matches_the_served_mark():
    assert README_MARK.read_text(encoding="utf-8") == MARK.read_text(encoding="utf-8")


def test_manifest_icons_point_to_existing_files():
    icons = json.loads(MANIFEST.read_text(encoding="utf-8"))["icons"]
    assert icons
    for icon in icons:
        assert icon["src"].startswith(settings.STATIC_URL)
        relative = icon["src"].removeprefix(settings.STATIC_URL)
        assert (BASE / "static" / relative).is_file(), icon["src"]
