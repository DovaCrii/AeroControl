"""LV-526: cifras y rótulos del reporte de vuelo."""

import re
from pathlib import Path

from django.utils import translation

from apps.operations.flightlog.charts import line_chart
from apps.operations.flightlog.report import _kpis, _readings
from apps.operations.flightlog.types import FlightSummary, FlightTrack, TrackPoint

from .test_lv427_flight_log_analysis import (  # noqa: F401 - fixtures compartidas
    centre,
    isolated_storage,
    permit,
)
from .test_lv429_dji_adapter import fake  # noqa: F401 - fixtures compartidas
from .test_lv430_flight_report import analysis, page  # noqa: F401

CSS = Path(__file__).resolve().parents[2] / "static" / "css" / "flight-report.css"


def _ticks(series):
    svg = line_chart(series, "y", "x")
    return re.findall(r'text-anchor="end">([^<]+)</text>', svg)[:3]


def test_a_narrow_range_does_not_repeat_axis_labels():
    with translation.override("es"):
        assert _ticks([(0, 5.0), (10, 6.0)]) == ["5,0", "5,5", "6,0"]
        assert _ticks([(0, 0.0), (10, 100.0)]) == ["0", "50", "100"]


def test_figures_use_the_spanish_decimal_mark_and_no_comma_thousands():
    track = FlightTrack(
        summary=FlightSummary(distance_m=1234.4, max_height_m=101),
        points=[TrackPoint(t=0.0, lat=1.0, lon=2.0, speed_ms=12.25)],
    )
    with translation.override("es"):
        assert _kpis(track)[1]["value"] == "1234"
        assert "12,2" in _readings(track)["speed"]
        assert "." not in _readings(track)["speed"].split("(")[0]


def test_one_aircraft_is_labelled_in_singular(page):  # noqa: F811
    assert "<strong>Aeronave:</strong>" in page


def test_the_operation_facts_are_a_grid():
    css = CSS.read_text(encoding="utf-8")
    assert re.search(r"\.fr-page \.fr-facts \{ display: grid;", css)
