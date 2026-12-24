"""`LV-527`: «Requiere atención» alineado y con mensajes que dicen lo que pasa."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import translation

from apps.core.testing import login_as, pin_today_mid_month
from apps.dashboard.views import build_attention_rows
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter


def _expiry(today, days, label="Carta Permiso PV-1", subject="PV-1"):
    date = today + timedelta(days=days)
    return {
        "kind": "Document",
        "label": label,
        "subject": subject,
        "date": date,
        "bucket": "overdue" if days < 0 else "due_7",
        "url": "/x/",
        "tone": "",
    }


@pytest.mark.django_db
def test_what_expires_today_says_today_and_not_within_seven_days(monkeypatch):
    today = pin_today_mid_month(monkeypatch)

    with translation.override("es"):
        rows = build_attention_rows([], [_expiry(today, 0), _expiry(today, 3)], today)
        statuses = [str(row["status"]) for row in rows]

    assert statuses == ["Vence hoy", "Vence en 7 días"]


@pytest.mark.django_db
def test_the_detail_is_dropped_when_the_name_already_says_it(monkeypatch):
    today = pin_today_mid_month(monkeypatch)

    rows = build_attention_rows(
        [],
        [_expiry(today, 3), _expiry(today, 4, label="Carta", subject="PV-2")],
        today,
    )

    assert [row["where"] for row in rows] == ["", "PV-2"]


@pytest.mark.django_db
def test_sites_without_a_permit_have_their_own_tab_and_name_the_sites():
    for code in ("CC900", "CC901"):
        CostCenter.objects.create(code=code, name=code, operates_flights=True)

    response = login_as("view_aircraft", "view_flightpermission").get(
        reverse("dashboard"), HTTP_ACCEPT_LANGUAGE="es"
    )

    row = next(
        r
        for r in response.context["attention_rows"]
        if r["key"] == "sites_without_permit"
    )
    assert (row["group"], row["rank"]) == ("no_permit", 1)
    assert row["where"] == "CC900, CC901"
    tabs = {key: str(label) for key, label, _n in response.context["attention_tabs"]}
    assert "no_permit" in tabs
    assert "overdue" not in tabs


@pytest.mark.django_db
def test_the_permits_card_says_what_is_outside_the_total(monkeypatch):
    today = pin_today_mid_month(monkeypatch)
    centre = CostCenter.objects.create(code="CC900", name="Uno", operates_flights=True)
    FlightPermission.objects.create(
        cost_center=centre,
        status=FlightPermission.STATUS_EXPIRED,
        valid_from=today - timedelta(days=30),
        valid_until=today - timedelta(days=2),
        purpose="x",
    )
    Aircraft.objects.create(
        registration="RPA-1", type="RPA", model="M", manufacturer="D"
    )

    response = login_as("view_aircraft", "view_flightpermission").get(
        reverse("dashboard"), HTTP_ACCEPT_LANGUAGE="es"
    )

    html = response.content.decode()
    card = html.split("kpi-permits")[1].split("</a>")[0]
    assert "1 venció este mes (fuera del total)" in card
    assert "1 vencido" not in card


def test_the_rows_share_one_set_of_columns_and_the_card_is_the_container():
    css = (Path(settings.BASE_DIR) / "static" / "css" / "dashboard.css").read_text(
        "utf-8"
    )
    row = re.search(r"^\.pn-row \{([^}]+)\}", css, re.M).group(1)

    assert "grid-template-columns: subgrid" in row
    assert "container: attention / inline-size" in css
    assert "@container attention (min-width: 62rem)" in css


@pytest.mark.django_db
def test_the_start_card_script_is_loaded_once():
    response = login_as("view_aircraft").get(reverse("dashboard"))

    assert response.content.decode().count("js/start-card") == 1
