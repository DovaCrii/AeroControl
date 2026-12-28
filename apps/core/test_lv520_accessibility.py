"""LV-520: lo que la revisión de accesibilidad encontró y se corrigió (AC-14).

El foco y el contraste se midieron en el navegador (dos temas, 375/820/1024/1440 y zoom 200 %);
acá se fija el marcado y las reglas de las que dependen.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation

from apps.core.testing import login_as
from apps.core.test_lv207_one_colour_per_section import contrast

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


def test_done_and_blocked_steps_keep_white_ink_on_a_dark_enough_fill():
    # LV-600: la tinta oscura era sólo del tema oscuro. En claro, el blanco sobre los rellenos
    # de «hecho» y «bloqueado» (acción y peligro) tiene que leerse.
    css = _read("css/app.css")

    for token in ("ac-primary", "ac-danger"):
        fill = re.search(rf"--{token}: (#[0-9a-f]{{6}});", css).group(1)
        assert contrast("#ffffff", fill) >= 4.5, token
