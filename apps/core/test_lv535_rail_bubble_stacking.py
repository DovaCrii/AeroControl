"""LV-535: la burbuja de la barra en modo icono quedaba detrás del contenido.

`.sidebar` es `position: sticky`, así que crea su propio contexto de apilamiento:
el `z-index` de la burbuja (`.nav-label`) sólo ordena **dentro** de la barra. Con
la barra sin nivel, cualquier elemento posicionado de `main` la tapaba. El nivel
tiene que estar en la barra colapsada: sobre los desplegables del contenido
(1000, Bootstrap) y bajo la barra superior, cuyos menús deben ganarle.
"""

import re
from pathlib import Path

from django.conf import settings

BOOTSTRAP_DROPDOWN = 1000


def _z_index(css, selector):
    """Los `z-index` de las reglas cuyo selector es exactamente `selector`."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = re.findall(rf"(?<=[{{}}])\s*{re.escape(selector)}\s*\{{([^{{}}]*)\}}", css)
    return [int(z) for body in rules for z in re.findall(r"z-index:\s*(\d+)", body)]


def test_the_collapsed_rail_stacks_over_the_content_and_under_the_top_bar():
    css = (Path(settings.BASE_DIR) / "static" / "css" / "app.css").read_text("utf-8")
    [top_bar] = _z_index(css, ".navbar-dark.navy")
    rail = _z_index(css, ".sidebar.is-collapsed")

    assert rail, "la barra colapsada no tiene z-index: la burbuja queda tapada"
    assert BOOTSTRAP_DROPDOWN < rail[0] < top_bar
