"""`LV-500`: tamaño mínimo de letra en pantalla (0,75 rem = 12 px).

Sólo mira `app.css` e `identity.css`, fuera de `@media print` (el papel se mide en `pt`/`px`
propios). Los `em`/`%` son relativos al padre y no se evalúan aquí; `font-size: 0` es la técnica
de ocultar el texto del menú plegado y no es letra chica.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

CSS = Path(settings.BASE_DIR) / "static" / "css"
SHEETS = ("app.css", "identity.css")

MIN_REM = 0.75
MIN_PX = 12

# Declaraciones `font-size` / `font` con un número tecleado (no `var()`), contando impresión.
# Es un techo, no una meta: si baja, bájelo en el mismo commit.
LITERAL_FONT_SIZE_CEILING = 110

_DECLARATION = re.compile(
    r"(?<![-\w])(font-size|font|--(?:id-)?fs-[a-z0-9]+)\s*:\s*([^;{}]+)"
)
_SIZE = re.compile(r"(?<![\w.-])(\d*\.?\d+)(rem|px|em|pt|%)")


def _css(name):
    text = (CSS / name).read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def _without_print(css):
    """Quita los bloques `@media print { ... }` contando llaves."""
    while match := re.search(r"@media[^{]*\bprint\b[^{]*\{", css):
        depth, end = 1, match.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        css = css[: match.start()] + css[end:]
    return css


def _too_small(css):
    found = []
    for name, value in _DECLARATION.findall(css):
        for number, unit in _SIZE.findall(value):
            limit = {"rem": MIN_REM, "px": MIN_PX}.get(unit)
            if limit and 0 < float(number) < limit:
                found.append(f"{name}: {value.strip()}")
    return found


@pytest.mark.parametrize("sheet", SHEETS)
def test_no_screen_text_below_the_minimum(sheet):
    assert _too_small(_without_print(_css(sheet))) == []


def test_the_minimum_is_a_token():
    assert "--id-fs-xs: 0.75rem;" in _css("identity.css")


def test_the_literal_font_sizes_do_not_grow():
    literals = [
        value
        for sheet in SHEETS
        for name, value in _DECLARATION.findall(_css(sheet))
        if not name.startswith("--") and _SIZE.search(value)
    ]
    assert len(literals) <= LITERAL_FONT_SIZE_CEILING, len(literals)


def test_table_figures_are_tabular():
    assert re.search(
        r"\.table td,\s*\.table th\s*\{[^}]*font-variant-numeric:\s*tabular-nums",
        _css("app.css"),
    )
