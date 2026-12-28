"""`LV-511`: las capas del área de trabajo y las del shell (`docs/rediseno/DESIGN.md`).

`LV-600`: el tema oscuro se retiró. Las comprobaciones de capas oscuras pasan al shell, que es la
única superficie oscura que queda; las del área de trabajo se conservan. El ratio se calcula con la
fórmula de WCAG 2.1 (no se lee de un navegador).
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

CSS = Path(settings.BASE_DIR) / "static" / "css"
SEVERITIES = ("critical", "warning", "caution", "advisory", "nominal")
LAYERS = ("--ac-bg", "--ac-surface", "--ac-surface-raised")


def _screen(sheet):
    """La hoja sin comentarios ni el bloque de papel (LV-523), que no es pantalla."""
    text = (
        (CSS / sheet).read_text(encoding="utf-8").split("LV-523 (R5): papel claro")[0]
    )
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def _declared(sheet):
    found = {}
    for name, value in re.findall(
        r"(--[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", _screen(sheet)
    ):
        found.setdefault(name, value)
    return found


@pytest.fixture(scope="module")
def light():
    return {**_declared("identity.css"), **_declared("app.css")}


@pytest.fixture(scope="module")
def shell():
    return _declared("shell.css")


def _lum(value):
    def channel(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(value[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    high, low = sorted((_lum(a), _lum(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_the_shell_layers_have_the_designed_values(shell):
    assert {
        k: shell[k]
        for k in (
            "--ac-shell-bg",
            "--ac-shell-raised",
            "--ac-shell-selected",
            "--ac-shell-edge",
            "--ac-shell-muted",
        )
    } == {
        "--ac-shell-bg": "#172737",
        "--ac-shell-raised": "#22384b",
        "--ac-shell-selected": "#2b4658",
        "--ac-shell-edge": "#7d93a8",
        "--ac-shell-muted": "#b4c3cf",
    }


def test_each_shell_layer_is_distinguishable_from_the_one_below(shell):
    # DESIGN.md: 1,22:1 entre bloque y selección; la fila actual suma marca y negrita.
    assert ratio(shell["--ac-shell-raised"], shell["--ac-shell-bg"]) >= 1.2
    assert ratio(shell["--ac-shell-selected"], shell["--ac-shell-raised"]) >= 1.2


def test_the_control_border_is_a_ui_boundary(shell, light):
    assert ratio(shell["--ac-shell-edge"], shell["--ac-shell-raised"]) >= 3
    assert ratio(light["--ac-control-border"], light["--ac-surface"]) >= 3


def test_the_light_theme_changes_only_background_and_line(light):
    # LV-594 «Pizarra & Niebla»: fondo y línea nuevos (docs/rediseno/DESIGN.md).
    assert light["--ac-bg"] == "#e8edf0"
    assert light["--ac-border"] == "#c1ccd3"


@pytest.mark.parametrize("layer", LAYERS)
def test_text_tokens_clear_aa_on_every_layer(light, layer):
    for fg in ("--ac-text", "--ac-text-secondary", "--ac-text-muted", "--ac-primary"):
        assert ratio(light[fg], light[layer]) >= 4.5, (fg, layer)


@pytest.mark.parametrize(
    "layer", ["--ac-shell-bg", "--ac-shell-raised", "--ac-shell-selected"]
)
def test_shell_text_clears_aa_on_every_shell_layer(shell, layer):
    for fg in ("--ac-shell-text", "--ac-shell-muted"):
        assert ratio(shell[fg], shell[layer]) >= 4.5, (fg, layer)


@pytest.mark.parametrize("severity", SEVERITIES)
def test_every_severity_reads_on_its_chip_and_on_every_layer(light, severity):
    text = light[f"--sev-{severity}-text"]
    assert ratio(text, light[f"--sev-{severity}-bg"]) >= 4.5
    for layer in LAYERS:
        assert ratio(text, light[layer]) >= 4.5, (severity, layer)
