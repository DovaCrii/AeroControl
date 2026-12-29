"""LV-312 / LV-507: cabecera del panel y chips con acción.

LV-650 retiró el dibujo, el degradado y el saludo (cabecera plana; `test_lv650_sober_panel.py`). Quedan:

1. **«Nada permanente»**: ni la cabecera ni el panel tienen animación infinita.
2. **La descripción de la cabecera usa el color de texto principal.**
3. **Cada chip de atención dice qué hacer**: una línea de acción con flecha, además del
   enlace y de las clases `sev-*` que ya tenía.
"""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.dashboard.test_lv310_panel_attention import _aircraft, _record
from apps.registry.models import CostCenter

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = (ROOT / "templates/dashboard/index.html").read_text(encoding="utf-8")
IDENTITY = (ROOT / "static/css/identity.css").read_text(encoding="utf-8")


APP_CSS = (ROOT / "static/css/app.css").read_text(encoding="utf-8")


def _rule(selector):
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", IDENTITY)
    assert match, selector
    return match.group(1)


class TestNothingMovesForever:
    def test_the_header_and_panel_have_no_infinite_animation(self):
        for selector in (".page-header", ".summary-card", ".attention", ".status-step"):
            for line in IDENTITY.splitlines():
                if selector in line and "animation" in line:
                    assert "infinite" not in line, line
        assert "ac-dash" not in IDENTITY and "ac-pulse" not in IDENTITY

    def test_the_old_looping_route_is_gone(self):
        assert "hero-route" not in TEMPLATE and "hero-route" not in IDENTITY


def test_the_header_text_uses_the_measured_token():
    assert "var(--ac-text)" in _rule(".page-header--hero .page-description")


# Cálculo de contraste que comparten otras pruebas (LV-333, LV-347, LV-350, LV-356).
def _luminance(hex_color):
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _mix(a, b, share):
    """`color-mix(in srgb, a share%, b)`, como lo calcula el navegador."""
    return tuple(
        round(int(a[i : i + 2], 16) * share + int(b[i : i + 2], 16) * (1 - share))
        for i in (1, 3, 5)
    )


def _lum_rgb(rgb):
    return _luminance("#%02x%02x%02x" % rgb)


def _contrast(l1, l2):
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _tokens(theme):
    """Los `--ac-*`, tal como los declara `app.css` (la primera declaración; el papel va al final)."""
    assert theme == "light"
    return {
        name: re.search(rf"--ac-{name}:\s*(#[0-9a-fA-F]{{6}})", APP_CSS).group(1)
        for name in ("surface", "text", "text-secondary", "primary")
    }


@pytest.mark.django_db
class TestChipsSayWhatToDo:
    def _page(self, admin_client):
        centre = CostCenter.objects.create(
            code="CC-1", name="Faena", operates_flights=True
        )
        aircraft = _aircraft(cost_center=centre)
        _record(aircraft, scheduled=timezone.localdate() - timedelta(days=3))
        return admin_client.get(reverse("dashboard"))

    def test_every_chip_has_an_action_with_an_arrow_and_keeps_its_link(
        self, admin_client
    ):
        response = self._page(admin_client)
        html = response.content.decode()
        # LV-522: los chips son filas `pn-row` de «Requiere atención»; mismo contrato (acción con
        # flecha, enlace y estado con clase `sev-`).
        chips = re.findall(r'<a class="pn-row"[^>]*>.*?</a>', html, re.S)
        assert chips, "el panel no dibujó filas"
        for chip in chips:
            assert re.search(
                r'class="pn-go">[^<]+<span aria-hidden="true">→</span>', chip
            )
            assert 'href="' in chip and "sev-" in chip

    def test_every_key_has_a_translated_action(self):
        # LV-522: las acciones salen de la vista (`_ATTENTION_ACTIONS`); los vencidos son filas propias
        # con la acción «Revisar». Cada clave que `attention` puede emitir tiene la suya, traducida.
        from apps.dashboard.views import _ATTENTION_ACTIONS

        for key in (
            "sites_without_permit",
            "maintenance_to_define",
            "awaiting_sigo",
            "monthly_close",
        ):
            assert _ATTENTION_ACTIONS[key]()
        assert len({action() for action in _ATTENTION_ACTIONS.values()}) == len(
            _ATTENTION_ACTIONS
        )
