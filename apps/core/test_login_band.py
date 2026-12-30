"""`LV-679`: acceso y bloqueo en cuatro zonas (banda, entorno, formulario y pie)."""

import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse

ROOT = Path(__file__).resolve().parents[2]
CSS = re.sub(
    r"/\*.*?\*/",
    "",
    (ROOT / "static" / "css" / "login.css").read_text(encoding="utf-8"),
    flags=re.S,
)
TEMPLATES = ROOT / "templates" / "registration"
LOCKOUT = (TEMPLATES / "lockout.html").read_text(encoding="utf-8")
LOGIN = (TEMPLATES / "login.html").read_text(encoding="utf-8")


def _declared(selector, prop):
    """El valor de `prop` en la regla cuyo selector termina en `selector`."""
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        if selectors.strip().endswith(selector):
            found = re.search(
                rf"(?<![-\w]){prop}:\s*(#[0-9a-fA-F]{{6}}|var\([^)]+\))", body
            )
            if found:
                value = found.group(1)
                if value.startswith("var("):
                    name = value[4:-1]
                    value = re.search(rf"{name}:\s*(#[0-9a-fA-F]{{6}})", CSS).group(1)
                return value
    raise AssertionError((selector, prop))


def _ratio(first, second):
    def luminance(colour):
        values = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [
            v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in values
        ]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("word", ["gradient", "animation"])
def test_the_access_sheet_has_no_effects(word):
    assert word not in CSS


@pytest.mark.parametrize(
    "selector",
    [":is(.login-title, .login-name)", ".login-band .login-subtitle", ".login-heading"],
)
def test_the_band_text_reads_on_the_band(selector):
    band = _declared(".login-band", "background-color")
    assert _ratio(_declared(selector, "color"), band) >= 4.5


def test_the_test_environment_strip_reads():
    strip = _declared(".login-where--test", "background")
    assert _ratio(_declared(".login-where-warn", "color"), strip) >= 4.5


@pytest.mark.django_db
@pytest.mark.parametrize("debug", [True, False])
def test_the_strip_marks_test_only_in_debug_and_always_names_the_host(debug):
    request = RequestFactory().get(reverse("login"))
    html = render_to_string(
        "registration/login.html", {"debug": debug, "request": request}
    )
    assert ("login-where--test" in html) is debug
    assert "<code>testserver</code>" in html


def test_the_lockout_screen_has_the_access_fonts_and_a_visible_title():
    """`identity.css` oculta `.login-title` desde 992 px: el bloqueo no tiene panel
    de foto que lo sustituya."""
    assert "css/identity.css" in LOCKOUT
    assert re.search(r'<h1 class="login-heading">', LOCKOUT)
    assert not re.search(r"<h1[^>]*login-title", LOCKOUT)


def test_the_caps_warning_does_not_move_the_reveal_button():
    """El botón se posiciona contra `.login-field`: el aviso queda fuera de ella."""
    field = LOGIN.split('<div class="login-field">', 1)[1].split("</div>", 1)[0]
    assert "login-reveal" in field
    assert "login-caps" not in field
    assert 'id="login-caps"' in LOGIN
