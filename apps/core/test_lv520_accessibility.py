"""LV-520: lo que la revisión de accesibilidad encontró y se corrigió (AC-14).

El foco y el contraste se midieron en el navegador (dos temas, 375/820/1024/1440 y zoom 200 %);
acá se fija el marcado y las reglas de las que dependen.
"""

from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation

from apps.core.testing import login_as

STATIC = Path(settings.BASE_DIR) / "static"


def _read(name):
    return (STATIC / name).read_text(encoding="utf-8")


@pytest.mark.django_db
def test_the_selection_checkboxes_get_translated_names():
    client = login_as("view_aircraft")
    with translation.override("es"):
        html = client.get(
            reverse("aircraft-list"), HTTP_ACCEPT_LANGUAGE="es"
        ).content.decode()

    assert 'data-label-select-all="Seleccionar todo"' in html
    assert 'data-label-select-row="Seleccionar fila"' in html
    assert 'setAttribute("aria-label", ((table.dataset.labelSelectRow' in _read(
        "js/worktable.js"
    )


def test_opening_the_drawer_does_not_transition_visibility():
    """Con `visibility` en transición el primer enlace aún está oculto y no recibe el foco."""
    css = _read("css/app.css")

    rule = css.split(".sidebar.is-open { transform", 1)[1].split("}", 1)[0]
    assert "transition-property: transform;" in rule
    assert ".sidebar.is-open * { transition-property: background-color, color; }" in css


def test_the_hidden_card_header_appears_with_keyboard_focus():
    css = _read("css/app.css")

    assert ".table-responsive thead:focus-within {" in css
    assert ".table-responsive thead:focus-within th { display: inline-block; }" in css


def test_done_and_blocked_steps_use_dark_ink_on_screen_only():
    css = _read("css/app.css")

    block = css.split(
        '[data-theme="dark"] .status-step:is(.is-done, .is-blocked) .status-step-badge',
        1,
    )
    assert block[0].rstrip().endswith("@media screen {")
    assert block[1].split("}", 1)[0].strip() == "{ color: var(--ac-bg);"
