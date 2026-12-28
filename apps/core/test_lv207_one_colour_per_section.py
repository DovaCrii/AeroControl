"""Los colores del menú lateral.

`LV-207` daba un color a cada sección y `LV-516` lo redujo a un solo acento.
`LV-533` (pedido aprobado por el usuario) revierte en parte lo segundo: cada grupo
es un bloque y el color de sección vuelve **sólo** en el filo izquierdo del bloque
y en el icono del título. Las filas siguen con el acento único, y el color no
puede confundirse con la escala de severidad (`--sev-*`). El contraste se
**calcula** (WCAG 1.4.11, 3:1), no se lee de un navegador.
"""

import colorsys
import re
from pathlib import Path

import pytest

CSS = Path("static/css/app.css").read_text(encoding="utf-8")
IDENTITY = Path("static/css/identity.css").read_text(encoding="utf-8")
SHELL = Path("static/css/shell.css").read_text(encoding="utf-8")

SECTIONS = ("flight", "compliance", "fleet", "sites", "reports")
DARK = '[data-theme="dark"] '
# Fondo del bloque en cada tema. `LV-594`: en claro el menú es pizarra (`--ac-shell-raised`).
BLOCK_SURFACES = {"light": "#22384b", "dark": "#223147"}
# Borde neutro de los grupos sin sección: `--ac-shell-edge` en claro, `--ac-control-border` en oscuro.
NEUTRAL = {"light": "#7d93a8", "dark": "#7389ab"}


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


def _hue(colour):
    r, g, b = (int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)[0] * 360


def _tokens(theme):
    """`--id-sec-*` de `identity.css`; el oscuro pisa al claro (`LV-536`)."""
    blocks = [r":root"] + ([r'\[data-theme="dark"\]'] if theme == "dark" else [])
    tokens = {}
    for selector in blocks:
        for body in re.findall(rf"(?m)^{selector} \{{([^}}]*)\}}", IDENTITY):
            tokens.update(re.findall(r"(--id-sec-[a-z]+): (#[0-9a-f]{6});", body))
    return tokens


def _workspace_colours():
    """Los mismos colores en el área de trabajo clara (cabeceras y filetes)."""
    tokens = _tokens("light")
    return {name: tokens[f"--id-sec-{name}"] for name in SECTIONS}


def _section_colours(theme):
    used = re.findall(
        r"(?m)^\.nav-group\.nav-([a-z]+) \{ --nav-section: var\((--id-sec-[a-z]+)\); \}",
        IDENTITY,
    )
    assert all(token == f"--id-sec-{name}" for name, token in used), used
    tokens = _tokens(theme)
    if (
        theme == "light"
    ):  # LV-594: en claro el menú es pizarra y `shell.css` los reasigna
        tokens.update(re.findall(r"(--id-sec-[a-z]+): (#[0-9a-f]{6});", SHELL))
    return {name: tokens[token] for name, token in used}


def _rule(css, selector):
    match = re.search(rf"(?m)^\s*{re.escape(selector)} \{{([^}}]*)\}}", css)
    assert match, selector
    return match.group(1)


def test_every_group_is_a_block_with_its_own_surface_and_line():
    block = _rule(IDENTITY, ".sidebar .nav-group")

    assert "margin-top: 6px" in block and "padding: 4px" in block
    assert "border: 1px solid var(--ac-border)" in block
    assert "background: var(--ac-bg)" in block
    assert "var(--ac-surface-raised)" in _rule(IDENTITY, DARK + ".sidebar .nav-group")


def test_the_section_colour_is_only_on_the_edge_and_the_title_icon():
    block = _rule(IDENTITY, ".sidebar .nav-group")
    assert (
        "border-left: 3px solid var(--nav-section, var(--ac-control-border))" in block
    )
    assert "border-radius: 0 10px 10px 0" in block
    icon = _rule(IDENTITY, ".sidebar .nav-group > .nav-group-icon")
    assert "color: var(--nav-section)" in icon
    css = re.sub(r"/\*.*?\*/", "", CSS + IDENTITY, flags=re.S)
    assert css.count("var(--nav-section") == 2


def test_section_colours_are_figures_on_the_light_work_area():
    """Sobre `--ac-bg` son figura (3:1), no texto."""
    for name, colour in _workspace_colours().items():
        assert contrast(colour, "#e8edf0") >= 3, name


def test_the_rows_keep_the_one_accent():
    assert ".sidebar .nav-icon { color: var(--ac-primary); }" in CSS
    assert not re.findall(r"\.nav-[a-z]+ \.nav-icon \{ color:", CSS + IDENTITY)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_each_section_has_its_own_colour_and_the_others_none(theme):
    colours = _section_colours(theme)

    assert tuple(sorted(colours)) == tuple(sorted(SECTIONS))
    assert len(set(colours.values())) == len(SECTIONS)
    assert theme == "light" or set(colours.values()).isdisjoint(
        _workspace_colours().values()
    )


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_edge_and_icon_clear_three_to_one_on_the_block(theme):
    surface = BLOCK_SURFACES[theme]
    colours = {**_section_colours(theme), "neutral": NEUTRAL[theme]}

    assert len(colours) == len(SECTIONS) + 1
    for name, colour in colours.items():
        ratio = contrast(colour, surface)
        assert ratio >= 3, f"{theme} {name}: {colour} da {ratio:.2f}"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_accent_clears_three_to_one_on_the_block(theme):
    dark = re.findall(r"--ac-primary:\s*(#[0-9a-fA-F]{6});", CSS)[1]
    # LV-594: en claro el acento del menú es el ámbar del shell, no la acción.
    light = re.search(r"--ac-shell-accent: (#[0-9a-f]{6});", SHELL).group(1)
    accent = {"light": light, "dark": dark}[theme]

    assert contrast(accent, BLOCK_SURFACES[theme]) >= 3


def test_no_section_colour_passes_for_a_severity():
    """Rojo y ámbar de alarma son de la escala `--sev-*`: ninguna sección se les parece.

    `LV-594`: el aviso informativo (`advisory`) pasó a azul `#245c94` por decisión del
    propietario y queda a pocos grados de la sección «vuelo». Ya no se le exige distancia de
    tono; sigue prohibido repetir su valor. La sección es filo o icono; el aviso, texto o pastilla.
    """
    severity = re.findall(
        r"--sev-(?:critical|warning|caution)-text: (#[0-9a-f]{6});", CSS
    )
    assert severity
    every_sev = re.findall(r"--sev-[a-z]+-[a-z]+: (#[0-9a-f]{6});", CSS)
    palettes = (
        _section_colours("light"),
        _section_colours("dark"),
        _workspace_colours(),
    )
    for colours in palettes:
        for name, colour in colours.items():
            assert colour not in every_sev, name
            for other in severity:
                distance = abs(_hue(colour) - _hue(other))
                assert min(distance, 360 - distance) >= 20, f"{name} ~ {other}"


def test_long_labels_wrap_and_only_the_rail_bubble_keeps_one_line():
    assert "nowrap" not in _rule(IDENTITY, ".sidebar a")
    links = re.findall(r"(?m)^\.sidebar a \{([^}]*)\}", CSS)
    assert links and not any("nowrap" in body for body in links)
    assert not any("overflow: hidden" in body for body in links)
    assert "white-space: nowrap" in _rule(IDENTITY, ".sidebar.is-collapsed .nav-label")


def test_the_group_title_is_not_in_capitals():
    title = _rule(IDENTITY, ".sidebar .sidebar-label")

    assert "color: var(--ac-text)" in title and "font-weight: 600" in title
    assert "font-size: var(--id-fs-sm)" in title
    assert not re.search(r"\.sidebar-label[^{}]*\{[^}]*uppercase", CSS + IDENTITY)


def test_the_rail_drops_the_external_arrow_and_neutral_titles_have_no_indent():
    assert ".sidebar.is-collapsed .nav-go { display: none; }" in IDENTITY
    assert ".sidebar .nav-group-icon + .nav-group-toggle {" in IDENTITY
