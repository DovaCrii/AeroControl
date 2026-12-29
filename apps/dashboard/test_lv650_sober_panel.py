"""`LV-650` («panel sobrio»): cabecera plana y «Requiere atención» en seis columnas fijas.

Python no dibuja: se vigila lo que produce el resultado (marcado y reglas de la hoja del panel).
"""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import login_as
from apps.registry.models import Aircraft

CSS = re.sub(
    r"/\*.*?\*/",
    "",
    (Path(settings.BASE_DIR) / "static" / "css" / "dashboard.css").read_text("utf-8"),
    flags=re.S,
)
WIDE = "@container attention (min-width: 62rem) {"
NARROW = "@container attention (max-width: 51.99rem) {"


def _columns(css):
    return re.findall(r"\.pn-rows \{[^}]*?grid-template-columns: ([^;}]+)", css)


def _block(marker):
    return CSS.split(marker)[1].split("\n}")[0]


@pytest.mark.django_db
def test_the_panel_header_is_flat_without_drawing_or_greeting():
    html = login_as("view_aircraft").get(reverse("dashboard")).content.decode()

    assert "hero-sky" not in html and "hero-greeting" not in html
    head = CSS.split(".pn-head {")[1].split("}")[0]
    assert not re.search(r"background|border|box-shadow", head)


def test_the_attention_grid_has_no_auto_columns():
    """Con `auto`, el ancho de cada columna dependía del texto de turno."""
    base, wide, _narrow = _columns(CSS)

    assert base.strip() == "9rem 6.5rem 8.5rem minmax(0, 1fr) 8.5rem"
    assert wide.strip() == "9rem 6.5rem 8.5rem minmax(0, 1fr) 7.5rem 8.5rem"
    assert wide in _block(WIDE)


def test_the_detail_stays_in_the_name_column():
    name = re.search(r"^\.pn-name \{([^}]*)\}", CSS, re.M).group(1)
    detail = re.search(r"^\.pn-detail \{([^}]*)\}", CSS, re.M).group(1)

    assert "grid-column: 4; grid-row: 1" in name
    assert "grid-column: 4; grid-row: 2" in detail
    assert ".pn-detail" not in _block(WIDE)


@pytest.mark.django_db
def test_the_column_labels_are_only_visual_and_hide_when_stacked():
    Aircraft.objects.create(
        registration="RPA-650",
        type="RPA",
        model="M4E",
        manufacturer="DJI",
        insurance_expiry=timezone.localdate() - timedelta(days=3),
    )

    html = (
        login_as("view_aircraft")
        .get(reverse("dashboard"), HTTP_ACCEPT_LANGUAGE="es")
        .content.decode()
    )

    labels = re.search(r'<div class="pn-cols" aria-hidden="true">(.*?)</div>', html)
    assert re.findall(r">([^<>]+)</span>", labels.group(1)) == [
        "Estado",
        "Centro de costo",
        "Tipo",
        "Asunto",
        "Vencimiento",
        "Acción",
    ]
    assert ".pn-cols { display: none; }" in _block(NARROW)


@pytest.mark.parametrize("state", ["ok", "warn", "crit"])
def test_the_icon_plate_takes_the_worst_state_of_the_bar(state):
    """El orden importa: a igual especificidad gana la última, y rojo manda sobre ámbar y verde."""
    order = re.findall(r":has\(\.kpi-seg--(\w+)[^)]*\) \.kpi-ico", CSS)

    assert order == ["ok", "warn", "crit"]
    assert state in order


@pytest.mark.django_db
def test_below_target_the_plate_is_not_green():
    """Flota 8/9 (89 % con meta 90 %), sin vencidos: la barra sólo tiene tramo «ok» y gris."""
    for number in range(9):
        Aircraft.objects.create(
            registration=f"RPA-66{number}",
            type="RPA",
            model="M4E",
            manufacturer="DJI",
            status="damaged" if number == 0 else "active",
        )

    html = login_as("view_aircraft").get(reverse("dashboard")).content.decode()

    card = html.split("kpi-fleet")[1].split("</a>")[0]
    assert "readiness-pct is-below" in card and "kpi-seg--ok" in card
    assert "kpi-seg--crit" not in card
    amber = re.search(r":has\(([^)]*)\) \.kpi-ico \{[^}]*--sev-warning-bg", CSS)
    assert ".is-below" in amber.group(1)
    # A igual especificidad, ámbar va después del verde y antes del rojo.
    plates = CSS.index
    assert plates("--id-ok-bg") < amber.start() < plates("--sev-critical-bg); color")
