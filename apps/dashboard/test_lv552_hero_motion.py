"""LV-552: cabecera del panel con cuadricóptero, anillos de waypoint y línea de telemetría.

Se vigila lo que el pedido fija: cuántos elementos tiene el dibujo, que toda animación nueva viva
dentro de `prefers-reduced-motion: no-preference`, cuelgue de la entrada (`hero-sky--enter`) y sea
finita, y que el estado sin movimiento sea el final de la animación.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = (ROOT / "templates/dashboard/index.html").read_text(encoding="utf-8")
CSS = re.sub(
    r"/\*.*?\*/",
    "",
    (ROOT / "static/css/dashboard.css").read_text(encoding="utf-8"),
    flags=re.S,
)
MARKER = "@media (prefers-reduced-motion: no-preference) {"
STOPS = [("278", "111"), ("489", "70"), ("667", "43")]


def _svg():
    return re.search(r'<svg class="hero-sky.*?</svg>', TEMPLATE, re.S).group(0)


def _split_motion():
    """(dentro del bloque de movimiento, todo lo demás)."""
    start = CSS.index(MARKER)
    depth = 0
    for index in range(start + len(MARKER) - 1, len(CSS)):
        depth += {"{": 1, "}": -1}.get(CSS[index], 0)
        if depth == 0:
            return CSS[start : index + 1], CSS[:start] + CSS[index + 1 :]
    raise AssertionError("bloque sin cerrar")


def test_three_rings_on_the_route_stops_and_one_quadcopter():
    svg = _svg()
    rings = re.findall(r'<circle class="hero-wp" cx="(\d+)" cy="(\d+)" r="9"/>', svg)
    assert rings == STOPS
    assert svg.count('class="hero-drone"') == 1
    drone = re.search(r'<g class="hero-drone".*?</g>', svg, re.S).group(0)
    assert sorted(re.findall(r'cx="(-?5)" cy="(-?5)" r="2\.2"', drone)) == sorted(
        [("-5", "-5"), ("5", "-5"), ("-5", "5"), ("5", "5")]
    )
    assert drone.count("<path") == 1 and "<text" not in svg


def test_every_new_animation_is_optional_entry_only_and_finite():
    motion, rest = _split_motion()
    assert "animation" not in rest and "@keyframes" not in rest
    assert "infinite" not in CSS
    rules = [line for line in motion.splitlines() if "animation" in line]
    assert len(rules) == 7
    for line in rules:
        assert ".hero-sky--enter" in line, line


def test_the_drone_flies_the_route_and_rests_on_the_target():
    motion, rest = _split_motion()
    steps = re.findall(
        r"(\d+)% \{ transform: translate\(([\d.]+)px, ([\d.]+)px", motion
    )
    assert [int(step[0]) for step in steps] == list(range(0, 101, 5))
    assert (float(steps[0][1]), float(steps[0][2])) == (82, 116)
    assert (float(steps[-1][1]), float(steps[-1][2])) == (667, 43)
    assert "transform: translate(667px, 43px)" in rest
    assert "pn-fly 1400ms" in motion
    assert re.findall(r"animation-delay: (\d+)ms", motion) == ["550", "870", "1400"]


def test_title_rule_and_telemetry_line():
    rule = re.search(r"\.pn-head \.pn-title h1 \{([^}]*)\}", CSS).group(1)
    assert "var(--ac-primary)" in rule and "2.25rem 2px" in rule
    assert "font-size" not in rule
    assert re.search(r"\.page-description \{[^}]*tabular-nums", CSS)


def test_the_drone_is_drawn_large_enough_to_read():
    assert ".pn-head .hero-drone > * { transform: scale(2.9); }" in CSS


def test_each_ring_lights_when_the_drone_gets_there():
    """El cuadro más cercano a cada anillo, pasado a milisegundos, coincide con su retardo."""
    motion, _ = _split_motion()
    steps = [
        (int(pct) * 14, float(x), float(y))
        for pct, x, y in re.findall(
            r"(\d+)% \{ transform: translate\(([\d.]+)px, ([\d.]+)px", motion
        )
    ]
    delays = [int(ms) for ms in re.findall(r"animation-delay: (\d+)ms", motion)]
    for (cx, cy), delay in zip(STOPS, delays):
        nearest = min(
            steps, key=lambda s: (s[1] - int(cx)) ** 2 + (s[2] - int(cy)) ** 2
        )
        assert abs(nearest[0] - delay) <= 40, (cx, nearest[0], delay)


def _luminance(rgb):
    lin = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        for c in (v / 255 for v in rgb)
    ]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast(a, b):
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


def _tokens(selector):
    block = re.search(re.escape(selector) + r" \{\s*(--pn-sky-[^}]*)\}", CSS).group(1)
    return {
        name: tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))
        for name, value in re.findall(r"--pn-sky-(\w+): #(\w{6})", block)
    }


@pytest.mark.parametrize("selector", [".pn-head", '[data-theme="dark"] .pn-head'])
def test_header_text_reads_on_both_ends_of_the_surface_and_over_a_contour(selector):
    tokens = _tokens(selector)
    opacity = float(
        re.search(r"\.hero-contours \{[^}]*opacity: ([\d.]+)", CSS).group(1)
    )
    for end in (tokens["from"], tokens["to"]):
        line = tuple(
            round(c * opacity + base * (1 - opacity))
            for c, base in zip(tokens["line"], end)
        )
        for text in (tokens["ink"], tokens["muted"]):
            assert _contrast(text, end) >= 4.5
            assert _contrast(text, line) >= 4.5, _contrast(text, line)
        # El trazo y el cuadricóptero son gráficos: 3:1 contra la superficie.
        assert _contrast(tokens["track"], end) >= 3
        assert _contrast(tokens["drone"], end) >= 3


def test_the_surface_is_screen_only_and_the_drawing_stays_off_the_text():
    screen = CSS[CSS.index("@media screen {") :]
    assert (
        "--pn-sky-from" in screen
        and "--pn-sky-from" not in CSS[: CSS.index("@media screen {")]
    )
    assert "left: 18.5rem; right: auto; width: calc(100% - 45.5rem)" in CSS
    # Borde y relleno se compensan con margen negativo: el título no se corre.
    assert "margin: -13px -13px -3px;" in CSS and "padding: 12px !important;" in CSS


def test_the_trail_only_exists_while_flying():
    motion, rest = _split_motion()
    assert re.search(r"\.hero-trail \{[^}]*opacity: 0;", rest)
    assert re.search(r"100% \{ stroke-dashoffset: [-\d.]+; opacity: 0; \}", motion)
    assert 'class="hero-trail" pathLength="1"' in _svg()
