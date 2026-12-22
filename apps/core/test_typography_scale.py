"""`LV-500`: tamaño mínimo de letra en pantalla (0,75 rem = 12 px).

`LV-510`: sin versalitas (`font-variant-caps`) ni mayúsculas forzadas en tablas y estados, glifos de
orden de 12 px o más, y la fuente de pantalla (IBM Plex Sans) servida desde este servidor. Los
`font-size` no ven una versalita: dibuja el texto a ~9 px con 12 px declarados.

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


# ── LV-510 ─────────────────────────────────────────────────────────────────────────────────────

# Selectores de tablas y estados: ahí la mayúscula forzada y la versalita dibujan el texto chico.
_TABLE_OR_STATE = re.compile(
    r"\bth\b|thead|chip|badge|priority|status|\.wx-lvl|cushion|data-label|table-group",
    re.IGNORECASE,
)


def _screen_sheets():
    return sorted(
        p.name for p in CSS.glob("*.css") if not p.name.startswith("report-a4")
    )


def _rules(css):
    return re.findall(r"([^{}]+)\{([^{}]*)\}", css)


@pytest.mark.parametrize("sheet", _screen_sheets())
def test_no_small_caps_on_screen(sheet):
    assert "font-variant-caps" not in _without_print(_css(sheet)).replace(
        "font-variant-caps: normal", ""
    )


@pytest.mark.parametrize("sheet", _screen_sheets())
def test_no_forced_uppercase_in_tables_and_states(sheet):
    found = [
        " ".join(selector.split())
        for selector, body in _rules(_without_print(_css(sheet)))
        if re.search(r"text-transform:\s*uppercase", body)
        and _TABLE_OR_STATE.search(selector)
    ]
    assert found == []


def test_the_sort_glyph_is_not_drawn_below_the_minimum():
    mark = re.search(
        r"(?m)^\.worktable-sort-mark\s*\{([^}]*)\}", _css("app.css")
    ).group(1)
    size = re.search(r"font-size:\s*([^;}]+)", mark).group(1).strip()
    assert size in {"var(--id-fs-xs)", "0.75rem", "0.8125rem"}, size


def test_the_screen_font_is_served_locally_and_swaps():
    css = _css("identity.css")
    faces = re.findall(r"@font-face\s*\{([^}]*IBM Plex Sans[^}]*)\}", css)
    assert len(faces) == 3
    for face in faces:
        assert "font-display: swap" in face
        assert "http" not in face
        url = re.search(r'url\("([^"]+)"\)', face).group(1)
        assert (CSS / url).resolve().is_file()
    assert {int(w) for f in faces for w in re.findall(r"font-weight:\s*(\d+)", f)} == {
        400,
        500,
        600,
    }
    assert re.search(
        r'--id-sans:\s*"IBM Plex Sans",\s*system-ui,\s*"Segoe UI",\s*sans-serif', css
    )
    assert (CSS.parent / "fonts" / "IBMPlexSans-LICENSE.txt").is_file()


def test_the_body_and_the_codes_use_the_screen_font():
    assert re.search(r"body\s*\{[^}]*font-family:\s*var\(--id-sans", _css("app.css"))
    assert re.search(r"--id-mono:\s*var\(--id-sans", _css("tech.css"))
