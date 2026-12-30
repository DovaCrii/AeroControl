"""`LV-659`: contraste de barras, pestañas y marcas, y textos del panel que no se contradicen."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone, translation

from apps.compliance.forms import DocumentForm
from apps.core.testing import login_as, pin_today_mid_month
from apps.dashboard.views import (
    _ATTENTION_ACTIONS,
    BAR_GAP,
    build_attention_rows,
    panel_readiness,
    screen_title,
)
from apps.environment.summary import _airspace_line
from apps.registry.models import Aircraft


def _css(name):
    path = Path(settings.BASE_DIR) / "static" / "css" / name
    return re.sub(r"/\*.*?\*/", "", path.read_text("utf-8"), flags=re.S)


def _rule(selector):
    return re.search(
        rf"^{re.escape(selector)} \{{([^}}]*)\}}", _css("dashboard.css"), re.M
    )[1]


def _ratio_on_white(hex_color):
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)


def test_the_no_data_segment_is_not_faded():
    rule = _rule(".kpi-seg--none")

    assert "opacity" not in rule
    assert "fill: var(--ac-control-border)" in rule


def test_the_amber_segment_uses_a_lighter_amber_that_still_reads():
    assert "var(--label-warn-fill" in _rule(".kpi-seg--warn")
    value = re.search(r"--label-warn-fill: (#[0-9a-f]{6});", _css("labels.css"))[1]

    assert _ratio_on_white(value) >= 3


def test_neighbour_segments_are_at_least_two_pixels_apart_on_a_phone():
    # La barra más angosta (dos columnas a 390 px) mide unos 150 px y 100 unidades.
    assert BAR_GAP * 150 / 100 >= 2


@pytest.mark.parametrize(
    ("selector", "token"),
    [
        (".pn-tab", "--ac-control-border"),
        (".pn-mark--warning", "--sev-warning-text"),
    ],
)
def test_control_borders_are_visible(selector, token):
    rule = _rule(selector)

    assert re.search(rf"border(-color)?: [^;]*var\({token}\)", rule)


@pytest.mark.django_db
def test_the_target_sits_under_the_bar_so_the_bars_stay_aligned():
    # Junto a la cifra saltaba de línea a 390 px y bajaba sólo la barra de flota.
    _aircraft(1)

    html = login_as("view_aircraft").get(reverse("dashboard")).content.decode()

    fleet = html.split("kpi-fleet")[1].split("</a>")[0]
    assert "kpi-goal" in fleet.split('<small class="kpi-note">')[1]


def test_the_row_action_never_wraps():
    assert "white-space: nowrap" in _rule(".pn-go")


@pytest.mark.django_db
def test_the_chip_names_the_band_and_not_the_days_left(monkeypatch):
    today = pin_today_mid_month(monkeypatch)
    item = {
        "kind": "Document",
        "label": "Carta · 2026-01-31",
        "date": today + timedelta(days=12),
        "bucket": "due_15",
        "url": "/x/",
        "tone": "",
    }

    with translation.override("es"):
        row = build_attention_rows([], [item], today)[0]
        status, action = str(row["status"]), str(row["action"])

    assert status == "Hasta 15 días"
    assert action == "Revisar"
    assert row["title"] == "Carta · 31-01-2026"
    assert item["label"] == "Carta · 2026-01-31"


def test_only_a_whole_date_segment_is_rewritten():
    assert screen_title("A · B · 2026-01-31 · plano") == "A · B · 31-01-2026 · plano"
    assert screen_title("Acta 2026-01-31") == "Acta 2026-01-31"
    assert screen_title("A · 2026-01-31-v2") == "A · 2026-01-31-v2"


def test_the_actions_are_one_short_word_or_two():
    with translation.override("es"):
        labels = {key: str(action()) for key, action in _ATTENTION_ACTIONS.items()}

    assert labels == {
        "sites_without_permit": "Revisar",
        "maintenance_to_define": "Planificar",
        "awaiting_sigo": "Seguir",
        "monthly_close": "Cerrar",
    }


def test_new_document_titles_carry_the_date_as_day_month_year():
    title = DocumentForm._autogenerate_title(
        "FICT-001", None, timezone.datetime(2026, 1, 31).date()
    )

    assert title == "FICT-001 · 31-01-2026"


def _aircraft(number, **kwargs):
    kwargs.setdefault("status", "active")
    return Aircraft.objects.create(
        registration=f"FICT-{number:03}",
        type="RPA",
        model="M",
        manufacturer="Marca",
        **kwargs,
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("grounded", "expected"), [(1, "no operativa"), (2, "no operativas")]
)
def test_the_fleet_shortfall_agrees_in_number(grounded, expected):
    for number in range(grounded):
        _aircraft(number, status="damaged")

    with translation.override("es"):
        rows = panel_readiness(timezone.localdate())["readiness"]
        label = str(rows[0]["shortfall_label"])

    assert label == expected


@pytest.mark.django_db
def test_what_does_not_fit_is_counted_out_of_the_total_and_links_to_the_tray():
    for number in range(14):
        _aircraft(number, insurance_expiry=timezone.localdate() - timedelta(days=20))

    html = (
        login_as("view_aircraft", "view_alert")
        .get(reverse("dashboard"), HTTP_ACCEPT_LANGUAGE="es")
        .content.decode()
    )

    more = re.search(r'<p class="pn-more">(.*?)</p>', html, re.S)[1]
    assert "Se muestran 10 de 14" in more
    assert f'href="{reverse("alert-list")}"' in more


@pytest.mark.parametrize("problem", ["stale", "check_failed"])
def test_an_old_airspace_photo_is_named_as_such(problem):
    fact = {
        "state": "ok",
        "stale": False,
        "check_failed": False,
        "fetched_at": timezone.now(),
        "checked_at": timezone.now(),
        "km": 10,
        "count": 0,
        "sites": 1,
        problem: True,
    }

    with translation.override("es"):
        line = _airspace_line(fact)

    assert line.level == "attention"
    assert line.level_label == "Foto desactualizada"
