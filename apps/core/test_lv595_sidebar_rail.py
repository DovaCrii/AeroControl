"""LV-595 · Barra lateral: defectos encontrados auditándola en el navegador.

Cinco: la barra guardada en modo icono se dibujaba abierta y saltaba al cargar; el botón de
colapsar no decía su estado; la entrada de la página actual quedaba fuera de la vista en las
secciones del final; el contador de alertas tapaba la campana en modo icono, y la barra superior
se partía en dos filas en 768-769 px. El repo no ejecuta JavaScript en las pruebas, así que se
vigila el código que arregla cada uno; el comportamiento se comprobó en el navegador.
"""

import re
from pathlib import Path

from django.conf import settings

STATIC = Path(settings.BASE_DIR) / "static"


def _read(name):
    return (STATIC / name).read_text("utf-8")


def _function(js, name):
    """El cuerpo de `function name(...)`, hasta su llave de cierre al mismo nivel."""
    match = re.search(rf"\n  function {name}\([^)]*\) \{{(.*?)\n  \}}", js, re.S)
    assert match, f"no existe la función {name}"
    return match.group(1)


def test_the_saved_rail_and_width_are_applied_before_the_first_paint():
    head = _read("js/theme-init.js")

    assert "stored('sidebar-collapsed')" in head
    assert "stored('sidebar-width')" in head
    assert "--ac-sidebar-width-user" in head
    assert "MutationObserver" in head and "is-collapsed" in head

    base = (Path(settings.BASE_DIR) / "templates" / "base.html").read_text("utf-8")
    assert base.index("js/theme-init.js") < base.index("</head>")


def test_the_collapse_button_announces_whether_the_bar_is_expanded():
    js = _read("js/app.js")

    assert "'aria-expanded'" in _function(js, "syncToolbarLabel")
    assert "syncToolbarLabel()" in _function(js, "setSidebarCollapsed")
    assert "syncToolbarLabel()" in _function(js, "setSidebar")


def test_the_current_entry_is_brought_into_view():
    js = _read("js/app.js")
    reveal = _function(js, "revealActive")

    assert ".sidebar-scroll" in reveal and "scrollTop" in reveal
    # Nada de `scrollIntoView`: movería también la página.
    assert "scrollIntoView" not in reveal
    assert "revealActive()" in _function(js, "setSidebarCollapsed")
    assert "window.addEventListener('load', revealActive)" in js


def test_the_rail_count_sits_under_the_bell_and_not_on_top_of_it():
    css = re.sub(r"/\*.*?\*/", "", _read("css/app.css"), flags=re.S)
    [badge] = re.findall(r"\.sidebar\.is-collapsed \.nav-item \.badge \{([^}]*)\}", css)
    [item] = re.findall(r"\.sidebar\.is-collapsed \.nav-item \{([^}]*)\}", css)

    assert "absolute" not in badge and "margin-right: auto" in badge
    assert "flex-direction: column" in item


def test_the_search_box_shrinks_instead_of_wrapping_the_top_bar():
    css = re.sub(r"/\*.*?\*/", "", _read("css/app.css"), flags=re.S)
    [rule] = re.findall(r"\.navbar \.global-search \{([^}]*)\}", css)
    basis = float(re.search(r"flex:\s*\d+ \d+ ([\d.]+)rem", rule).group(1))

    # La marca, la cuenta y este mínimo tienen que caber en 768 px.
    assert basis <= 12
    assert "max-width: 22rem" in rule
