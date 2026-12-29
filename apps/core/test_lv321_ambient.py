"""LV-321: dibujos y movimiento ambiental (OLA F, PR 1); la cabecera del panel cambió en LV-507.

Garantías: la cabecera del panel no lleva movimiento continuo (LV-650 le quitó el dibujo); nada parpadea (`steps(` en bucle); y el script que pausa el movimiento
ambiental no hace llamadas de red. LV-502: la portada ya no lleva dibujo animado (ahora es una foto).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DASHBOARD = (ROOT / "templates/dashboard/index.html").read_text(encoding="utf-8")
LOGIN = (ROOT / "templates/registration/login.html").read_text(encoding="utf-8")
BASE = (ROOT / "templates/base.html").read_text(encoding="utf-8")
CSS = (ROOT / "static/css/identity.css").read_text(encoding="utf-8")
SCRIPT = (ROOT / "static/js/ambient-motion.js").read_text(encoding="utf-8")
AIRCRAFT = sorted((ROOT / "static/img/aircraft").glob("*.svg"))


def _motion_block():
    marker = "@media (prefers-reduced-motion: no-preference) {"
    start = CSS.index(marker)
    depth = 0
    for index in range(start + len(marker) - 1, len(CSS)):
        depth += {"{": 1, "}": -1}.get(CSS[index], 0)
        if depth == 0:
            return CSS[start:index]
    raise AssertionError("bloque sin cerrar")


class TestAmbientMotion:
    def test_neither_the_cover_nor_the_panel_loop(self):
        """LV-502: un dibujo animado encima de la foto competiría con su dron."""
        assert "showcase-route" not in LOGIN
        assert "data-ambient" not in LOGIN and "data-ambient" not in DASHBOARD
        assert "ambient-motion.js" not in LOGIN
        assert re.search(r"ambient-motion\.js[^>]*\bdefer\b", BASE)

    def test_infinite_lives_only_under_data_ambient_and_can_be_paused(self):
        for line in CSS.splitlines():
            if "infinite" in line and "animation" in line:
                assert "[data-ambient]" in line, line
        assert re.search(
            r"\[data-ambient\]\.is-paused \*\s*\{\s*animation-play-state:\s*paused", CSS
        )

    def test_nothing_blinks(self):
        """Ni `steps(` en la hoja de estilos ni en los dibujos por serie: el LED parpadeante se fue."""
        assert "steps(" not in CSS
        for path in AIRCRAFT:
            text = path.read_text(encoding="utf-8")
            assert "steps(" not in text and "blink" not in text, path.name

    def test_continuous_cycles_are_slow(self):
        for line in _motion_block().splitlines():
            if "[data-ambient]" in line and "infinite" in line:
                seconds = float(re.search(r"\s([\d.]+)s\s", line).group(1))
                assert seconds >= 6, line

    def test_the_f2_anchor_sits_inside_the_motion_block(self):
        assert _motion_block().count("/* F2: entradas */") == 1
        assert CSS.count("/* F2: entradas */") == 1


class TestTheScript:
    def test_it_watches_visibility_and_motion_preference(self):
        for needle in (
            "IntersectionObserver",
            "visibilitychange",
            "prefers-reduced-motion: reduce",
            "is-paused",
        ):
            assert needle in SCRIPT

    def test_it_rescans_content_swapped_in_by_htmx(self):
        """LV-348: lo que llega por htmx (tiempo, panel del asistente) también se pausa."""
        for needle in (
            'addEventListener("htmx:afterSwap"',
            'addEventListener("htmx:load"',
        ):
            assert needle in SCRIPT
        assert "nodes.has(n)" in SCRIPT  # no observa dos veces el mismo nodo

    def test_it_makes_no_network_calls(self):
        assert not re.search(
            r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource|import\(|https?:",
            SCRIPT,
        )
