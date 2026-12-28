"""LV-381 F0: la barra lateral queda fija y el modo icono muestra todos los destinos.

Cuatro defectos medidos en el navegador sobre `origin/main 21ba8fc`:

- V1: `.sidebar` era `sticky` pero el `d-flex` del padre la estiraba hasta el alto
  de la pagina (8641 px), asi que el `sticky` no tenia recorrido y el menu se iba
  con el scroll. La barra superior tampoco era fija.
- V2: en modo icono faltaban 17 de 24 destinos: la regla de LV-170 que muestra los
  grupos plegados perdia contra `[hidden] { display: none !important }` de
  Bootstrap (el mismo choque de LV-209). El test de LV-170 solo comprobaba que el
  *texto* de la regla existiera, que es como paso inadvertido.
- V3: sin desplazamiento propio, Administracion caia bajo el borde en 1366x768.
- V4: `.sidebar-label:first-of-type` calzaba con cada titulo de grupo y borraba la
  linea que separa los grupos.

V2 se resuelve desde `LV-599` de otra forma: el rail ya no lista las filas; el botón
de cada sección abre su menú flotante (ver `test_lv599_rail_flyout.py`).
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

ROOT = Path(settings.BASE_DIR)
APP_CSS = (ROOT / "static" / "css" / "app.css").read_text(encoding="utf-8")
SIDEBAR = (ROOT / "templates" / "core" / "_sidebar.html").read_text(encoding="utf-8")
_COMMENT = re.compile(r"\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}", re.DOTALL)
MARKUP = _COMMENT.sub("", SIDEBAR)


def _rule_body(css: str, selector: str) -> str:
    """Cuerpo de la primera regla cuyo selector es exactamente `selector`."""
    pattern = re.compile(
        r"(?:^|[};])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", re.M
    )
    match = pattern.search(css)
    assert match, f"no hay una regla con el selector {selector!r}"
    return match.group(1)


def test_the_sidebar_has_room_to_stick_and_scrolls_on_its_own():
    """V1/V3: sin `align-self` y alto propio el `sticky` no hace nada."""
    body = _rule_body(APP_CSS, ".sidebar")

    assert "position: sticky" in body
    assert "align-self: flex-start" in body
    assert re.search(r"top:\s*var\(--ac-sidebar-top,\s*61px\)", body)
    assert re.search(r"height:\s*calc\(100dvh\s*-\s*var\(--ac-sidebar-top", body)
    assert "min-height: calc(100vh - 58px)" not in APP_CSS


def test_only_the_group_zone_scrolls():
    body = _rule_body(APP_CSS, ".sidebar-scroll")

    assert "overflow-y: auto" in body
    assert "min-height: 0" in body


def test_help_and_administration_close_the_scroll_zone():
    """`LV-516` (D8): sin pie fijo que corte la última entrada; va al final del scroll."""
    scroll_open = MARKUP.index('<div class="sidebar-scroll">')
    admin = MARKUP.index('<div class="nav-group nav-admin-zone">')
    between = MARKUP[scroll_open:admin]

    assert between.count("<div") > between.count("</div>")
    # Y el tirador del ancho, fuera: dentro se iria con el contenido.
    assert MARKUP.index('class="sidebar-resizer"') > MARKUP.index("</nav>")


def test_the_top_bar_is_fixed_too():
    # Hay dos reglas con este selector (la segunda es la que manda): se leen todas.
    bodies = re.findall(
        r"(?:^|[};])\s*\.navbar-dark\.navy\s*\{([^}]*)\}", APP_CSS, re.M
    )
    body = "\n".join(bodies)

    assert "position: sticky" in body
    assert "top: var(--ac-banner-h, 0px)" in body


def test_the_rail_leaves_the_rows_to_the_flyout():
    """`LV-599` cambia el mecanismo de V2, no su propósito (todo destino alcanzable).

    Antes la barra listaba todas las filas y había que ganarle a
    `[hidden]{display:none!important}` de Bootstrap. Ahora las filas se ocultan y el botón
    de cada sección abre un panel: `app.js` quita `hidden` al abrirlo, así que no hay
    cascada que forzar y el único `!important` de la barra desaparece.
    """
    assert "display: flex !important" not in APP_CSS
    panel = _rule_body(
        APP_CSS, ".sidebar.is-collapsed .nav-group.is-flyout > .nav-group-items"
    )
    assert "display: flex" in panel and "position: fixed" in panel


@pytest.mark.parametrize("name", ["costcenter-list", "operator-list", "battery-list"])
def test_every_group_keeps_its_rows_in_the_rail(name):
    """Las filas de cada grupo se dibujan dentro de un `.nav-group-items` del menú
    real, que en modo icono es el panel flotante del grupo (`LV-599`). La prueba de
    arriba mira la regla; ésta mira el HTML."""
    from django.urls import reverse

    from apps.core.testing import full_sidebar_html

    html = full_sidebar_html()
    blocks = re.findall(
        r'<div class="nav-group-items" id="nav-group-[\w-]+">(.*?)\n      </div>',
        html,
        re.S,
    )
    href = f'href="{reverse(name)}"'

    assert blocks, "el menu ya no dibuja .nav-group-items"
    assert any(href in block for block in blocks), f"{name} no esta en ningun grupo"


def test_the_bulk_bar_sticks_below_the_fixed_top_bar():
    """El revisor: con `top: 0` la barra de seleccion quedaba detras de la superior."""
    body = _rule_body(APP_CSS, ".bulk-bar")

    assert re.search(r"top:\s*var\(--ac-sidebar-top,\s*61px\)", body)
    assert not re.search(r"top:\s*0\s*;", body)


def test_the_row_menu_never_paints_over_the_top_bar():
    css = (ROOT / "static" / "css" / "identity.css").read_text(encoding="utf-8")
    z = int(
        re.search(r"z-index:\s*(\d+)", _rule_body(css, ".id-rowmenu-list")).group(1)
    )
    navbar = int(
        re.search(
            r"z-index:\s*(\d+)",
            "\n".join(
                re.findall(
                    r"(?:^|[};])\s*\.navbar-dark\.navy\s*\{([^}]*)\}", APP_CSS, re.M
                )
            ),
        ).group(1)
    )

    assert 3 < z < navbar


def test_anchors_and_focus_clear_the_fixed_top_bar():
    """WCAG 2.4.11: sin `scroll-padding-top` la barra fija tapa el foco."""
    rules = re.findall(r"(?:^|[};])\s*html\s*\{([^}]*)\}", APP_CSS, re.M)

    assert any(
        re.search(r"scroll-padding-top:\s*calc\(var\(--ac-sidebar-top,\s*61px\)", r)
        for r in rules
    )


def test_group_titles_keep_their_separator_line():
    """V4: el selector `:first-of-type` ya no puede calzar con cada titulo."""
    assert not re.search(r"\.sidebar-label:first-of-type\s*\{", APP_CSS)
    assert ".nav-shortcuts-label,\n.nav-admin-label { border-top: 0" in APP_CSS


def test_the_rail_separates_groups_with_a_line_since_it_hides_the_titles():
    # F2: todos los grupos llevan la linea (el primero separa del bloque de arriba).
    assert re.search(r"\.sidebar\.is-collapsed \.nav-group \{[^}]*border-top", APP_CSS)
