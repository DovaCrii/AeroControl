"""LV-599 · Barra colapsada: un icono por sección que abre su menú flotante.

Pedido del propietario: en modo icono la barra ya no dibuja todas las entradas. El botón de
grupo (que ya existía, con `aria-expanded` y `aria-controls`) queda visible como icono y abre
su panel. Sustituye el mecanismo de `LV-170`/`LV-381` F0, no su propósito: ningún destino queda
inalcanzable en modo icono. El comportamiento (teclado, foco, recortes) se comprueba en el
navegador; aquí queda el contrato que se puede leer en los archivos.
"""

import re
from pathlib import Path

from django.conf import settings

ROOT = Path(settings.BASE_DIR)
APP_CSS = (ROOT / "static/css/app.css").read_text(encoding="utf-8")
APP_JS = (ROOT / "static/js/app.js").read_text(encoding="utf-8")


def _body(selector):
    found = re.search(
        r"(?:^|[{};/])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", APP_CSS, re.M
    )
    assert found, f"no hay una regla con el selector {selector!r}"
    return found[1]


def test_the_rail_does_not_list_every_row():
    assert "display: flex !important" not in APP_CSS
    assert "display: none" in _body(".sidebar.is-collapsed .nav-group-items")


def test_each_section_keeps_its_button_in_the_rail():
    assert ".sidebar.is-collapsed .sidebar-label:not(.nav-group-toggle)" in APP_CSS
    assert "font-size: 0" in _body(".sidebar.is-collapsed .nav-group-toggle")


def test_the_flyout_is_not_clipped_by_the_scrolling_zone():
    body = _body(".sidebar.is-collapsed .nav-group.is-flyout > .nav-group-items")

    assert "position: fixed" in body
    assert "display: flex" in body
    assert "overflow-y: auto" in body


def test_the_flyout_shows_the_name_of_each_entry():
    body = _body(".sidebar.is-collapsed .nav-group-items a.nav-item .nav-label")

    for part in ("position: static", "opacity: 1", "visibility: visible"):
        assert part in body


def test_the_section_of_the_current_page_is_marked():
    assert "has-current" in APP_JS
    assert "box-shadow" in _body(
        ".sidebar.is-collapsed .nav-group.has-current > .nav-group-toggle"
    )


def test_the_flyout_works_with_the_keyboard():
    for key in ("Escape", "ArrowDown", "ArrowUp", "ArrowRight", "ArrowLeft"):
        assert f"'{key}'" in APP_JS, key
    assert "is-flyout" in APP_JS and "focusout" in APP_JS


def test_official_links_has_its_own_group_icon():
    sprite = (ROOT / "static/img/icons.svg").read_text(encoding="utf-8")
    found = re.search(
        r'<symbol id="icon-group-official-links" viewBox="0 0 24 24">(.*?)</symbol>',
        sprite,
    )

    assert found, "falta el símbolo del grupo «Enlaces oficiales»"
    assert 'class="ac-icon-detail"' in found[1]  # dos tonos, como los demás
    assert "key !== 'official-links'" in APP_JS


def test_the_top_entries_stay_put_while_the_section_icons_scroll():
    body = _body(".sidebar.is-collapsed .nav-top")

    for part in ("position: sticky", "top: 0", "background:"):
        assert part in body
    # Ni el foco ni la entrada actual quedan debajo del bloque fijo.
    assert "scroll-padding-top" in _body(".sidebar.is-collapsed .sidebar-scroll")
    reveal = APP_JS.split("function revealActive", 1)[1].split("function ", 1)[0]
    assert "'sticky'" in reveal
