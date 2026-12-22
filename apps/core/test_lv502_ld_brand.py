"""LV-502: la firma de Levantamiento Digital en la portada.

Los SVG de `static/img/brand-ld/` son copias de la identidad v2 sin el rectángulo de fondo: no pueden
traer recursos externos ni marcas de fabricante, y la portada los usa uno por tema.
"""

import re
from pathlib import Path

import pytest
from django.urls import reverse

ROOT = Path(__file__).resolve().parents[2]
BRAND_LD = ROOT / "static" / "img" / "brand-ld"
NAMES = ("LD_movil_claro.svg", "LD_movil_oscuro.svg")
EXTERNAL = re.compile(
    r"<(script|image|foreignObject|use)\b|\bon\w+\s*=|href\s*=|@import|@font-face|"
    r"url\(\s*(?![\"']?#)|data:",
    re.IGNORECASE,
)
MAKERS = re.compile(
    r"\b(dji|matrice|mavic|autel|leica|trimble|emlid|faro)\b", re.IGNORECASE
)


def test_the_folder_holds_only_the_two_signatures():
    assert sorted(p.name for p in BRAND_LD.iterdir()) == sorted(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_no_external_resources_or_maker_marks(name):
    svg = (BRAND_LD / name).read_text(encoding="utf-8")
    assert not EXTERNAL.search(svg)
    assert re.findall(r"https?://[^\"' )<]+", svg) == ["http://www.w3.org/2000/svg"]
    assert not MAKERS.search(svg)
    assert '<rect width="100%" height="100%"' not in svg  # sin fondo propio


@pytest.mark.django_db
def test_the_login_uses_both(client):
    html = client.get(reverse("login")).content.decode()
    for name in NAMES:
        assert f"img/brand-ld/{name.removesuffix('.svg')}" in html
