"""LV-552: cabecera del panel con cuadricóptero, anillos de waypoint y línea de telemetría.

Se vigila lo que el pedido fija: cuántos elementos tiene el dibujo, que toda animación nueva viva
dentro de `prefers-reduced-motion: no-preference`, cuelgue de la entrada (`hero-sky--enter`) y sea
finita, y que el estado sin movimiento sea el final de la animación.
"""

import re
from pathlib import Path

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
    assert len(rules) == 6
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
    assert re.findall(r"animation-delay: (\d+)ms", motion) == ["300", "550", "800"]


def test_title_rule_and_telemetry_line():
    rule = re.search(r"\.pn-head \.pn-title h1 \{([^}]*)\}", CSS).group(1)
    assert "var(--ac-primary)" in rule and "2.25rem 2px" in rule
    assert "font-size" not in rule
    assert re.search(r"\.page-description \{[^}]*tabular-nums", CSS)
