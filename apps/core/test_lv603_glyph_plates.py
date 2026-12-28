"""`LV-603`: una sola marca para fichas, estados vacíos y portada.

El propietario: las ilustraciones (estación total sobre un cuadro crema) no calzaban con los iconos de
línea ni con el estilo de la aplicación. Queda la placa del sistema con un glifo del sprite.
"""

import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from apps.core.testing import login_as
from apps.registry.models import CostCenter, Operator

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
SPRITE = (ROOT / "static" / "img" / "icons.svg").read_text(encoding="utf-8")
CSS = ROOT / "static" / "css"


def _templates():
    return [(t.name, t.read_text(encoding="utf-8")) for t in TEMPLATES.rglob("*.html")]


def test_every_glyph_named_by_a_template_is_in_the_sprite():
    """Un símbolo mal escrito deja una placa vacía sin error."""
    glyphs = {
        g
        for _, text in _templates()
        for g in re.findall(r'(?:head_)?glyph="([\w-]+)"', text)
    }
    assert len(glyphs) >= 15
    assert {g for g in glyphs if f'id="{g}"' not in SPRITE} == set()


def test_no_screen_loads_an_illustration_or_the_cream_tile():
    for name, text in _templates():
        assert "img/illustrations/" not in text, name
        assert "illus-tile" not in text, name
    for sheet in CSS.glob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", sheet.read_text(encoding="utf-8"), flags=re.S)
        assert ".illus-" not in css, sheet.name


def test_the_plate_has_one_size_and_radius_and_no_sheet_changes_them():
    rules = []
    for sheet in CSS.glob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", sheet.read_text(encoding="utf-8"), flags=re.S)
        rules += [
            body
            for selector, body in re.findall(
                r"([^{}]*\.glyph-plate)\s*\{([^}]*)\}", css
            )
            if re.search(r"(?<![-\w])(width|height|border-radius)\s*:", body)
            # La única excepción: en el marco de la ficha de aeronave crece con él.
            and selector.strip() != ".fleet-hero-frame .glyph-plate"
        ]
    assert len(rules) == 1, rules
    for value in ("width: 3.5rem", "height: 3.5rem", "border-radius: var(--id-r-card)"):
        assert value in rules[0]


def test_the_plate_is_decorative_and_draws_the_glyph():
    html = render_to_string("generic/_glyph_plate.html", {"glyph": "icon-battery-list"})
    assert 'class="glyph-plate" aria-hidden="true"' in html
    assert "#icon-battery-list" in html


@pytest.mark.django_db
def test_cost_center_and_operator_records_carry_the_plate_of_their_section():
    centre = CostCenter.objects.create(code="CC1", name="Uno")
    operator = Operator.objects.create(full_name="Operador Ficticio")
    for url, permission, glyph in (
        (
            reverse("costcenter-detail", args=[centre.pk]),
            "view_costcenter",
            "icon-costcenter-list",
        ),
        (
            reverse("operator-detail", args=[operator.pk]),
            "view_operator",
            "icon-operator-list",
        ),
    ):
        html = login_as(permission).get(url).content.decode()
        head = html.split('class="entity-head"')[1].split('class="entity-actions"')[0]
        assert "glyph-plate" in head and f"#{glyph}" in head
        assert "<img" not in head


def test_the_plate_grows_with_the_aircraft_frame():
    """En el marco grande de la ficha, la placa de 56 px se veía perdida (propietario, 2026-12-28)."""
    css = (ROOT / "static" / "css" / "identity.css").read_text(encoding="utf-8")

    assert (
        ".fleet-hero-frame .glyph-plate { width: auto; height: 68%; aspect-ratio: 1; }"
        in css
    )
    assert ".fleet-hero-frame .glyph-plate .nav-icon { width: 52%; height: 52%;" in css
