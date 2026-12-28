"""`LV-511`: capas del tema oscuro y los dos cambios del claro (`docs/rediseno/sistema-visual.md` Â§3).

Cada capa oscura es un paso mÃ¡s clara que la anterior y se reconoce por tono **y** por lÃ­nea. Esta
prueba vigila los valores y los contrastes de esa tabla, y que todos los `--sev-*` sigan leyÃ©ndose
sobre las capas nuevas. El ratio se calcula con la fÃ³rmula de WCAG 2.1 (no se lee de un navegador).
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

CSS = Path(settings.BASE_DIR) / "static" / "css"
SEVERITIES = ("critical", "warning", "caution", "advisory", "nominal")


def _tokens(sheet, selector_start):
    text = re.sub(
        r"/\*.*?\*/", "", (CSS / sheet).read_text(encoding="utf-8"), flags=re.S
    )
    start = text.index(selector_start)
    body = text[text.index("{", start) + 1 : text.index("\n}", start)]
    return dict(re.findall(r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", body))


@pytest.fixture(scope="module")
def dark():
    tokens = _tokens("app.css", '[data-theme="dark"], [data-bs-theme="dark"] {')
    tokens.update(_tokens("identity.css", '[data-theme="dark"] {\n  --id-lift-2'))
    return tokens


@pytest.fixture(scope="module")
def light():
    tokens = {}
    text = (CSS / "app.css").read_text(encoding="utf-8")
    start = text.index("--ac-bg: #e8edf0")
    tokens.update(
        dict(
            re.findall(
                r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})", text[start - 200 : start + 4500]
            )
        )
    )
    return tokens


def _lum(value):
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(value[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    high, low = sorted((_lum(a), _lum(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_dark_layers_have_the_designed_values(dark):
    assert {
        k: dark[k]
        for k in (
            "--ac-bg",
            "--ac-surface",
            "--ac-surface-raised",
            "--ac-border",
            "--ac-control-border",
            "--ac-text-secondary",
        )
    } == {
        "--ac-bg": "#0a0f17",
        "--ac-surface": "#172231",
        "--ac-surface-raised": "#223147",
        "--ac-border": "#3b4d68",
        "--ac-control-border": "#7389ab",
        "--ac-text-secondary": "#b9c5d6",
    }


def test_each_dark_layer_is_distinguishable_from_the_one_below(dark):
    assert ratio(dark["--ac-surface"], dark["--ac-bg"]) >= 1.19
    assert ratio(dark["--ac-surface-raised"], dark["--ac-surface"]) >= 1.21
    # La lÃ­nea divisoria es decorativa: se ve, pero no se le exige 3:1.
    assert ratio(dark["--ac-border"], dark["--ac-surface"]) >= 1.8


def test_the_control_border_is_a_ui_boundary_in_both_themes(dark, light):
    assert ratio(dark["--ac-control-border"], dark["--ac-surface-raised"]) >= 3.6
    assert ratio(light["--ac-control-border"], light["--ac-surface"]) >= 3
    assert ratio(dark["--id-edge"], dark["--ac-surface"]) >= 3


def test_the_light_theme_changes_only_background_and_line(light):
    # LV-594 «Pizarra & Niebla»: fondo y línea nuevos (docs/rediseno/DESIGN.md).
    assert light["--ac-bg"] == "#e8edf0"
    assert light["--ac-border"] == "#c1ccd3"


@pytest.mark.parametrize("layer", ["--ac-bg", "--ac-surface", "--ac-surface-raised"])
def test_text_tokens_clear_aa_on_every_layer(dark, light, layer):
    for theme in (dark, light):
        for fg in (
            "--ac-text",
            "--ac-text-secondary",
            "--ac-text-muted",
            "--ac-primary",
        ):
            assert ratio(theme[fg], theme[layer]) >= 4.5, (fg, layer)


def _severity(theme_index, severity, part):
    """Cada `--sev-*` se declara dos veces en `app.css`: primero el claro y después el oscuro."""
    text = (CSS / "app.css").read_text(encoding="utf-8")
    # Sólo los temas de pantalla: el bloque de papel (LV-523) no es un tercer tema.
    text = text.split("LV-523 (R5): papel claro")[0]
    found = re.findall(rf"--sev-{severity}-{part}:\s*(#[0-9a-fA-F]{{6}})", text)
    assert len(found) == 2, (severity, part)
    return found[theme_index]


@pytest.mark.parametrize("severity", SEVERITIES)
def test_every_severity_reads_on_its_chip_and_on_every_layer(dark, light, severity):
    for index, theme in enumerate((light, dark)):
        text = _severity(index, severity, "text")
        assert ratio(text, _severity(index, severity, "bg")) >= 4.5
        for layer in ("--ac-bg", "--ac-surface", "--ac-surface-raised"):
            assert ratio(text, theme[layer]) >= 4.5, (severity, layer)
