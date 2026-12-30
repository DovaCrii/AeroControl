"""LV-661: las 24 horas de «Entorno hoy» (un solo eje desde la hora actual) y su selector.

Fechas fijas: cambio de hora de septiembre y de abril, cruce de medianoche y fuera de temporada.
"""

# ruff: noqa: F811  (los fixtures se importan de test_lv358_strip y se usan como argumentos)
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from django.conf import settings as django_settings
from django.template.loader import render_to_string
from django.utils import translation

from apps.core.testing import login_as, pin_now
from apps.environment import day_panel as day_module
from apps.environment.summary import build_summary
from apps.environment.templatetags import gnss_charts
from apps.environment.test_lv358_strip import (  # noqa: F401  (fixtures compartidos)
    EVENTS,
    VIEW,
    calls,
    english,
    forecast,
    no_network,
    on,
    _city,
    _strip,
)
from apps.weather import panel as panel_module

SANTIAGO = ZoneInfo("America/Santiago")


def _summary(now, forecast=None, events=()):
    return build_summary(now, forecast, list(events), "Santiago")


def _day(monkeypatch, now, forecast=None, events=(), weather=None, gnss=True):
    pin_now(monkeypatch, now)
    return day_module.day_panel(
        _summary(now, forecast, events), forecast, weather=weather, gnss=gnss
    )


def _hours(day):
    return [slot["hour"] for slot in day["slots"]]


class TestTheAxis:
    def test_it_starts_at_the_current_hour_and_crosses_midnight(self, monkeypatch):
        day = _day(monkeypatch, datetime(2026, 10, 19, 22, 40, tzinfo=SANTIAGO))
        assert len(day["slots"]) == 24
        assert _hours(day)[:4] == ["22", "23", "00", "01"]
        assert day["ticks"] == ["22", "04", "10", "16"]
        assert day["slots"][0]["when"] == "Now · 22:40"

    def test_september_skips_the_missing_midnight(self, monkeypatch):
        day = _day(monkeypatch, datetime(2026, 9, 5, 22, 15, tzinfo=SANTIAGO))
        assert _hours(day)[:4] == ["22", "23", "01", "02"]

    def test_april_repeats_the_hour_and_each_one_is_its_own_slot(self, monkeypatch):
        day = _day(monkeypatch, datetime(2026, 4, 4, 22, 15, tzinfo=SANTIAGO))
        assert _hours(day)[:4] == ["22", "23", "23", "00"]

    def test_the_window_runs_from_now_across_midnight(self, monkeypatch):
        day = _day(monkeypatch, datetime(2026, 10, 19, 22, 40, tzinfo=SANTIAGO))
        # 21:00 a 03:00: desde las 22:00 quedan cinco horas, y vuelve a abrirse a las 21:00 de mañana.
        assert day["window"][0] == (0.0, pytest.approx(5 / 24, abs=0.002))
        assert day["window"][1][0] == pytest.approx(23 / 24, abs=0.002)
        assert day["window_label"] == "21:00–03:00"
        assert "Scintillation window" in day["slots"][0]["notes"]
        assert "Scintillation window" not in day["slots"][6]["notes"]

    def test_out_of_season_nothing_is_invented(self, monkeypatch):
        day = _day(monkeypatch, datetime(2026, 6, 15, 22, 0, tzinfo=SANTIAGO))
        assert day["window"] == [] and day["window_label"] == ""
        assert all(s["temp"] is None and s["wind"] is None for s in day["slots"])
        assert day["night"] == [] and day["alerts"] == []
        assert "No typical window" in gnss_charts.render_lane(day, "sky", "w")


class TestTheForecast:
    def test_the_hours_carry_the_forecast_and_now_carries_the_card(self, forecast, on):
        current = panel_module.current_conditions(forecast)
        day = day_module.day_panel(
            _summary(datetime(2026, 10, 19, 21, 30, tzinfo=SANTIAGO), forecast),
            forecast,
            weather=current,
        )
        rows = {r["time"]: r for r in forecast["hourly"]}
        first = day["slots"][0]
        assert (first["temp"], first["wind"], first["gust"]) == (14, 11, 22)
        later = day["slots"][3]
        assert later["temp"] == round(rows["2026-10-20T00:00"]["temperature_2m"])
        assert day["temp_high"] == max(s["temp"] for s in day["slots"])
        assert day["gust_high"] == max(s["gust"] for s in day["slots"])

    def test_without_gusts_none_are_drawn(self, forecast, on):
        for row in forecast["hourly"]:
            row["wind_gusts_10m"] = None
        forecast["current"]["wind_gusts_10m"] = None
        day = day_module.day_panel(
            _summary(datetime(2026, 10, 19, 21, 30, tzinfo=SANTIAGO), forecast),
            forecast,
            weather=panel_module.current_conditions(forecast),
        )
        assert day["gust_high"] is None
        assert "ev-gust" not in gnss_charts.render_lane(day, "wind", "w")

    def test_alerts_cover_their_last_hour_and_the_night_runs_to_sunrise(
        self, forecast, on
    ):
        now = datetime(2026, 10, 19, 21, 30, tzinfo=SANTIAGO)
        event = {
            "type": "gusts",
            "level": "strong",
            "start": "2026-10-20T06:00",
            "end": "2026-10-20T08:00",
        }
        day = day_module.day_panel(
            _summary(now, forecast, [event]),
            forecast,
            weather=panel_module.current_conditions(forecast),
        )
        # 06:00 a 08:00 inclusive son tres horas, desde el tramo 9 (21:00 + 9).
        assert day["alerts"][0]["span"] == (9 / 24, 12 / 24)
        assert [i for i, s in enumerate(day["slots"]) if "Gusts" in s["notes"]] == [
            9,
            10,
            11,
        ]
        # Noche: hasta las 06:40 de mañana (9 h 40 desde las 21:00).
        assert day["night"][0] == (0.0, pytest.approx((9 + 40 / 60) / 24))


@pytest.mark.django_db
class TestThePanelBlock:
    def test_one_panel_with_its_slider_table_and_lanes(self, on):
        client = login_as(VIEW)
        _city(client)
        html = _strip(client)
        assert re.search(r'<input type="range"[^>]*max="23"[^>]*hidden>', html)
        assert html.count("data-env-row") == 24
        for kind in ("temp", "wind", "sky"):
            assert f"ev-svg--{kind}" in html, kind
        assert html.count("data-env-cursor") == html.count('class="ev-svg ')
        assert 'hx-trigger="env-refresh"' in html and "every " not in html
        assert "env-badge" not in html and "wx-ico" not in html
        # El centelleo se dice una sola vez, junto a su carril.
        assert html.count("env-cell--gnss") == 1
        assert html.index('class="env-day"') < html.index("env-cell--gnss")
        assert html.index("env-cell--gnss") < html.index('class="ev-axis"')

    def test_each_named_zone_is_one_line_and_keeps_its_data(self):
        pair = {
            "name": "Zona larga de prueba",
            "code": "SC-D1",
            "kind_label": "Danger zone",
            "distance_km": 5.6,
            "permit_site": "CC-1",
            "permit_number": "77",
        }
        fact = {"state": "ok", "sites": 1, "count": 1, "more": 0, "pairs": [pair]}
        airspace = {"line": {"level": "info", "text": "x"}, "fact": fact, "url": "/"}
        html = render_to_string("environment/_strip.html", {"airspace": airspace})
        assert 'title="Danger zone · Zona larga de prueba"' in html
        assert "5.6 km · CC-1</span>" in html and "Permit 77" in html
        css = (
            Path(django_settings.BASE_DIR) / "static" / "css" / "dashboard.css"
        ).read_text("utf-8")
        assert "flex-wrap: nowrap" in css.split(".pn-env .env-air-pairs li {")[1][:80]

    def test_it_never_uses_an_inline_style(self, on):
        client = login_as(VIEW)
        _city(client)
        assert "style=" not in _strip(client)

    def test_the_spanish_block_is_translated(self, on):
        client = login_as(VIEW)
        _city(client)
        with translation.override("es"):
            html = client.get("/environment/strip/").content.decode()
        for text in ("Hora por hora", "Ahora · 21:30", "Temperatura", "Hora mostrada"):
            assert text in html, text

    def test_the_script_is_loaded_with_defer_and_guards_its_handlers(self, on):
        html = login_as(VIEW).get("/").content.decode()
        assert re.search(r"<script defer[^>]*js/environment-day\.js", html)
        js = (
            Path(django_settings.BASE_DIR) / "static" / "js" / "environment-day.js"
        ).read_text("utf-8")
        assert "setInterval" not in js and "30 * 60 * 1000" in js
        # Cada manejador va envuelto: un fallo del selector no rompe el panel.
        assert len(re.findall(r'addEventListener\("[\w:]+", guard\(', js)) == 4
        assert js.count("addEventListener(") == 4
        assert "style" not in js
