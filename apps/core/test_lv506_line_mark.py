"""LV-506: en pantalla la marca va como trazo, sin el recuadro; el ícono de pestaña lo conserva.

El trazo es el mismo de `aerocontrol-mark.svg`, en tres colores para fondo oscuro y tres para claro
(`LV-670`). El acceso y el bloqueo usan el emblema completo, `aerocontrol-emblem-on-*.svg`. En el acceso hay una sola marca de producto a la vista a cualquier ancho.
"""

import re
from pathlib import Path

import pytest
from django.urls import reverse

ROOT = Path(__file__).resolve().parents[2]
IMG = ROOT / "static" / "img"
TEMPLATES = ROOT / "templates"
CSS = (ROOT / "static" / "css" / "imagery.css").read_text(encoding="utf-8")
LIGHT, AMBER, MIST = "#F0F5F8", "#FFB938", "#8FA9C2"
SLATE, PETROL, GREY = "#172737", "#00708A", "#6B7A88"
BOX = '<rect width="48" height="48" rx="10" fill="#0F2740"/>'


def _svg(name):
    return (IMG / name).read_text(encoding="utf-8")


def _luminance(colour):
    values = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _on_light(svg):
    for dark, light in ((LIGHT, SLATE), (AMBER, PETROL), (MIST, GREY)):
        svg = svg.replace(dark, light)
    return svg


def _colours(name):
    return set(re.findall(r"#[0-9a-fA-F]{6}", _svg(name)))


def test_the_line_is_the_same_drawing_without_the_box():
    mark = _svg("aerocontrol-mark.svg")
    assert BOX in mark
    assert _svg("aerocontrol-line-on-dark.svg") == mark.replace(BOX, "")
    assert _svg("aerocontrol-line-on-light.svg") == _on_light(mark.replace(BOX, ""))


def test_the_full_emblem_is_the_same_drawing_on_both_backgrounds():
    emblem = _svg("aerocontrol-emblem-on-dark.svg")
    assert 'viewBox="0 0 96 96"' in emblem
    assert "<rect" not in emblem
    assert _svg("aerocontrol-emblem-on-light.svg") == _on_light(emblem)


@pytest.mark.parametrize("family", ["line", "emblem"])
def test_every_colour_drawn_is_one_whose_contrast_is_checked(family):
    assert _colours(f"aerocontrol-{family}-on-dark.svg") == {LIGHT, AMBER, MIST}
    assert _colours(f"aerocontrol-{family}-on-light.svg") == {SLATE, PETROL, GREY}


@pytest.mark.parametrize(
    ("stroke", "background"),
    [
        *[
            (colour, background)
            for colour in (LIGHT, AMBER, MIST)
            for background in (
                "#0F2740",  # barra superior y recuadro (--ac-shell-bg)
                "#484e5a",  # panel de la foto, peor caso bajo el velo
                "#161f2d",  # tarjeta, tema oscuro
            )
        ],
        (SLATE, "#ffffff"),  # tarjeta, tema claro
        (PETROL, "#ffffff"),
        (GREY, "#ffffff"),
    ],
)
def test_the_line_reads_on_every_background(stroke, background):
    high, low = sorted((_luminance(stroke), _luminance(background)), reverse=True)
    assert (high + 0.05) / (low + 0.05) >= 3


def test_screens_use_the_line_and_the_tab_icon_keeps_the_box():
    for name in ("registration/login.html", "registration/lockout.html"):
        html = (TEMPLATES / name).read_text(encoding="utf-8")
        assert re.search(r'rel="icon"[^>]*img/aerocontrol-mark\.svg', html), name
        assert not re.search(r"<img[^>]*img/aerocontrol-mark\.svg", html), name
        assert re.search(r"<img[^>]*img/aerocontrol-emblem-on-", html), name
        assert not re.search(r"<img[^>]*img/aerocontrol-line-on-", html), name


def test_the_top_bar_shows_the_line_on_screen_without_touching_its_html():
    """`base.html` conserva el `src`: los informes emitidos se congelan con ese HTML."""
    css = (ROOT / "static" / "css" / "identity.css").read_text(encoding="utf-8")
    rule = re.search(r"@media screen \{\s*\.navbar-brand \.brand-mark \{([^}]*)\}", css)
    assert rule
    assert "object-position: -999px 0" in rule.group(1)
    assert "aerocontrol-line-on-dark.svg" in rule.group(1)


@pytest.mark.django_db
def test_wide_screens_show_the_product_mark_only_on_the_photo(client):
    html = client.get(reverse("login")).content.decode()
    assert html.index("login-showcase") < html.index('class="login-logo"')
    rule = ".login-showcase ~ .login-main .login-logo { display: none; }"
    assert re.search(r"@media \(min-width: 992px\) \{\s*" + re.escape(rule), CSS)
    assert CSS.count(".login-logo") == 1  # bajo 992 px la tarjeta la conserva


def test_the_emblem_is_large_enough_to_show_its_detail():
    """A 60-64 px el anillo, las hélices y las marcas del emblema no se distinguían."""
    login = (TEMPLATES / "registration" / "login.html").read_text(encoding="utf-8")
    assert re.search(r'emblem-on-dark\.svg[^>]*width="120" height="120"', login)
    sheet = (ROOT / "static" / "css" / "login.css").read_text(encoding="utf-8")
    rule = re.search(r"\.login-logo img\.brand-logo \{([^}]*)\}", sheet)
    assert rule
    assert "width: clamp(6rem, 26vw, 7.5rem)" in rule.group(1)
    assert "height: auto" in rule.group(1)
