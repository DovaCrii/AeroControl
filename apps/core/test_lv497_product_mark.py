"""`LV-497` / `LV-681`: la marca de producto, hoy «Frecuencia de torre»
(antes «Cordillera» y «Ala VTOL en zona de control»).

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
MASKABLE = BASE / "static" / "img" / "aerocontrol-maskable.svg"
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
        assert background.get("fill") == "#0F2740"
        assert float(background.get("width")) == width
        assert float(background.get("height")) == height

    def test_it_is_light_and_carries_no_code_or_external_links(self, path):
        data = path.read_bytes()
        assert len(data) <= 10_000
        assert not FORBIDDEN.search(data.decode("utf-8"))
        assert not re.search(r"<script|href=[\"']http", data.decode("utf-8"))


def test_readme_copy_matches_the_served_mark():
    assert README_MARK.read_text(encoding="utf-8") == MARK.read_text(encoding="utf-8")


def test_the_maskable_icon_bleeds_and_keeps_the_drawing_in_the_safe_circle():
    """El sistema recorta el ícono `maskable`: el fondo llega a los bordes y el
    dibujo cabe en el círculo central del 80 %."""
    root = ElementTree.fromstring(MASKABLE.read_bytes())
    background = root.find(f"{SVG}rect")
    assert (background.get("width"), background.get("height")) == ("48", "48")
    assert background.get("rx") is None
    group = root.find(f"{SVG}g")
    move, scale = re.fullmatch(
        r"translate\(([\d.]+) [\d.]+\) scale\(([\d.]+)\)", group.get("transform")
    ).groups()
    mark = ElementTree.fromstring(MARK.read_bytes())
    skip = {f"{SVG}title", f"{SVG}rect"}
    drawn = [(child.tag, child.attrib) for child in mark if child.tag not in skip]
    assert drawn
    assert [(child.tag, child.attrib) for child in group] == drawn
    # Puntos extremos: las puntas de las ondas exteriores y la base de la torre.
    for x, y in (
        (10.7, 2.75),
        (37.3, 2.75),
        (8.5, 23),
        (39.5, 23),
        (16.5, 45),
        (31.5, 45),
    ):
        dx, dy = (float(move) + float(scale) * v - 24 for v in (x, y))
        assert (dx * dx + dy * dy) ** 0.5 <= 0.4 * 48, (x, y)


def test_the_manifest_uses_the_maskable_file_for_its_maskable_icon():
    icons = json.loads(MANIFEST.read_text(encoding="utf-8"))["icons"]
    by_purpose = {icon["purpose"]: icon["src"] for icon in icons}
    assert by_purpose["any"] == "/static/img/aerocontrol-mark.svg"
    assert by_purpose["maskable"] == "/static/img/aerocontrol-maskable.svg"


def test_manifest_icons_point_to_existing_files():
    icons = json.loads(MANIFEST.read_text(encoding="utf-8"))["icons"]
    assert icons
    for icon in icons:
        assert icon["src"].startswith(settings.STATIC_URL)
        relative = icon["src"].removeprefix(settings.STATIC_URL)
        assert (BASE / "static" / relative).is_file(), icon["src"]
