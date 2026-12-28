"""`LV-642`: los filtros de las asignaciones no recortan la opción elegida."""

import re
from pathlib import Path

from django.conf import settings


def test_the_cost_centre_filter_has_room_for_its_longest_default():
    """A partes iguales medía 191 px a 1440 y cortaba «Todos los centros de costo».
    El ancho se midió en el navegador; acá se vigila que la regla siga."""
    css = (Path(settings.BASE_DIR) / "static" / "css" / "assignments.css").read_text(
        "utf-8"
    )

    centre = re.search(r":has\(#id-filter-center\) \{([^}]*)\}", css)
    assert centre and "min-width: 15.5rem" in centre.group(1)
    assert ".id-filterbar > .id-filter { flex: 1 1 0" not in css
