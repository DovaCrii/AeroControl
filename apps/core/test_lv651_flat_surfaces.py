"""LV-651: superficies planas y tipografía."""

import re
from pathlib import Path

from apps.core.test_lv207_one_colour_per_section import contrast

ROOT = Path(__file__).resolve().parents[2]


def _css(name):
    text = (ROOT / "static/css" / name).read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _rules(css, selector):
    """Cuerpos de las reglas cuya lista de selectores incluye exactamente `selector`."""
    return [
        body
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
        if selector in [part.strip() for part in selectors.split(",")]
    ]


def test_neither_the_body_nor_the_aircraft_hero_has_a_gradient():
    identity, app, login = _css("identity.css"), _css("app.css"), _css("login.css")
    bodies = _rules(identity, "body") + _rules(app, "body")
    hero = _rules(identity, ".fleet-hero")

    assert bodies and hero
    assert not [body for body in [*bodies, *hero] if "gradient" in body]
    assert "34px 34px" not in login


def test_the_section_header_is_flat():
    sheet = _css("section-heads.css")

    assert "color-mix(in srgb, var(--id-sec, var(--ac-primary)) 7%" in sheet
    for word in ("gradient", "box-shadow", "animation", "transition", "cubic-bezier"):
        assert word not in sheet


def test_btn_link_is_the_apps_colour_and_reads():
    app = _css("app.css")
    tokens = dict(re.findall(r"(--ac-[\w-]+):\s*(#[0-9a-fA-F]{6});", app))
    rule = _rules(app, ".btn-link")[0]
    for state in ("color", "hover-color"):
        name = re.search(rf"--bs-btn-{state}: var\((--ac-[\w-]+)\)", rule)[1]
        for surface in ("--ac-bg", "--ac-surface"):
            assert contrast(tokens[name], tokens[surface]) >= 4.5, (name, surface)


def test_no_template_loads_the_header_drawing():
    offenders = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "templates").rglob("*.html")
        if "section-heads.js" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []
    assert not (ROOT / "static/js/section-heads.js").exists()
