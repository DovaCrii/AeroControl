"""LV-598 · Un solo tema (bloque B3), páginas de error y dos defectos de teléfono y lista vacía.

El propietario decidió que nadie conserva el tema oscuro: se retira el botón, la carga es
siempre clara (aunque el sistema operativo pida oscuro) y la preferencia guardada se borra.
El CSS oscuro se retira después (`LV-600` en las hojas globales, `LV-601` en los módulos).
"""

import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse

from apps.core.testing import login_as

ROOT = Path(settings.BASE_DIR)
THEME_INIT = ROOT / "static" / "js" / "theme-init.js"
APP_JS = ROOT / "static" / "js" / "app.js"
BASE = ROOT / "templates" / "base.html"


def _text(path):
    return path.read_text(encoding="utf-8")


def _code(path):
    """El JavaScript sin sus comentarios `//`."""
    return re.sub(r"(?m)^\s*//.*$", "", _text(path))


def test_the_page_always_loads_light_and_forgets_the_saved_theme():
    code = _code(THEME_INIT)

    assert "prefers-color-scheme" not in code
    assert "h.setAttribute('data-theme', 'light')" in code
    assert "h.setAttribute('data-bs-theme', 'light')" in code
    # Se borra sólo esa clave, y dentro de un `try` (ventana privada).
    assert re.findall(r"localStorage\.removeItem\('([^']+)'\)", code) == ["theme"]
    assert re.search(r"try \{\s*localStorage\.removeItem\('theme'\)", code)


def test_the_other_preferences_stay():
    code = _code(THEME_INIT)

    for key in ("density", "sidebar-width", "sidebar-collapsed"):
        assert f"stored('{key}')" in code


def test_the_app_no_longer_switches_themes():
    code = _code(APP_JS)

    for gone in ("applyTheme", "toggleTheme", "theme-toggle", "aero:themechange"):
        assert gone not in code, gone


def test_the_shell_has_no_button_and_declares_the_petrol_browser_bar():
    html = _text(BASE)

    # El tema lo pone `theme-init.js`: fijarlo además en `<html>` cambiaría la huella
    # de los informes ya emitidos (`apps/reporting/printed_sheets.py`).
    assert "js/theme-init.js" in html.split("</head>")[0]
    assert "theme-toggle" not in html
    assert '<meta name="theme-color" content="#172737">' in html

    manifest = json.loads(_text(ROOT / "static" / "manifest.webmanifest"))
    assert manifest["theme_color"] == "#172737"
    assert manifest["background_color"] == "#e8edf0"


DARK_RULE = re.compile(r'\[data(?:-bs)?-theme="dark"\]|prefers-color-scheme:\s*dark')


SHEETS = sorted((ROOT / "static" / "css").glob("*.css"))


@pytest.mark.parametrize("sheet", SHEETS, ids=lambda p: p.name)
def test_no_sheet_carries_a_dark_theme_rule(sheet):
    """LV-600/LV-601: ninguna hoja espera ya un tema oscuro (los comentarios no cuentan)."""
    assert not DARK_RULE.search(re.sub(r"/\*.*?\*/", "", _text(sheet), flags=re.S))


def test_no_script_watches_for_a_theme_change():
    for script in (ROOT / "static" / "js").rglob("*.js"):
        code = _code(script)
        for gone in (
            "aero:themechange",
            'attributeFilter: ["data-theme"]',
            "dataset.theme",
        ):
            assert gone not in code, (script.name, gone)


def test_no_dead_rules_are_left_for_the_button():
    assert ".theme-toggle" not in _text(ROOT / "static" / "css" / "app.css")


@pytest.mark.parametrize("name", ["403.html", "404.html", "500.html"])
def test_the_error_pages_carry_the_access_look_and_the_brand(name):
    html = render_to_string(name)

    assert "css/login" in html
    assert 'class="login-card' in html
    assert "aerocontrol-line-on-light" in html


@pytest.mark.django_db
@pytest.mark.parametrize(("resolved", "columns"), [("false", 7), ("all", 8)])
def test_the_empty_alert_list_spans_exactly_its_columns(resolved, columns):
    """`colspan="99"` dejaba la columna «Regla» en 3 px (ver `rules/frontend.md`).
    LV-641: «Resolución» sólo existe al ver resueltas, así que se mide lo dibujado."""
    html = (
        login_as("view_alert")
        .get(reverse("alert-list"), {"is_resolved": resolved})
        .content.decode()
    )

    head = html.split("<thead>")[1].split("</thead>")[0]
    [span] = re.findall(r'<td colspan="(\d+)"', html)
    assert int(span) == len(re.findall(r"<th[ >]", head)) == columns


def test_the_date_of_a_scheduled_job_does_not_stack():
    html = _text(ROOT / "templates" / "core" / "administration.html")

    # Fecha y hora no se parten por dentro; entre ambas sí, para que quepa a 390 px.
    for part in ('"d-m-Y"', '"H:i"'):
        assert f'<span class="text-nowrap">{{{{ j.when|date:{part} }}}}</span>' in html
