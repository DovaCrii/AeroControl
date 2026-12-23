"""El color de los iconos del menú.

`LV-207` daba un color a cada sección. `LV-516` lo reemplaza por un solo color de
acento (`docs/rediseno/sistema-visual.md` §3): la sección la dicen el título del
grupo y la línea de orientación. Queda la regla de que el contraste se **calcula**
(WCAG 1.4.11, 3:1 para un icono), no se lee de un navegador.
"""

import re
from pathlib import Path

import pytest

CSS = Path("static/css/app.css").read_text(encoding="utf-8")
# Superficie de la barra en cada tema.
SURFACES = {"light": "#ffffff", "dark": "#172231"}


def _luminance(colour):
    def channel(value):
        v = value / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(colour[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one, other):
    """Ratio WCAG entre dos hex; lo usan también otras pruebas."""
    high, low = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_every_menu_icon_takes_the_one_accent():
    assert ".sidebar .nav-group-icon { color: var(--ac-primary); }" in CSS
    assert not re.findall(r"\.nav-[a-z]+ \.nav-icon \{ color:", CSS)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_accent_clears_three_to_one_on_the_bar(theme):
    # El claro se declara en `:root` y el oscuro en el bloque que sigue; el
    # tercero (papel) no cuenta acá.
    light, dark = re.findall(r"--ac-primary:\s*(#[0-9a-fA-F]{6});", CSS)[:2]
    accent = {"light": light, "dark": dark}[theme]

    assert contrast(accent, SURFACES[theme]) >= 3
