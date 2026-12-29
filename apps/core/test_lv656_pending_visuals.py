"""LV-656: alineación del panel y del calendario, y el texto de SIGO en una línea."""

import re
from pathlib import Path

from django.template.loader import get_template

ROOT = Path(__file__).resolve().parents[2]


def _read(relative):
    return (ROOT / relative).read_text("utf-8")


def test_the_insurance_cell_gives_the_filing_text_room():
    sheet = _read("static/css/work-table.css")
    rule = "#table-wrapper .wt-aircraft td.wt-c-validity { padding-inline: 4px; }"

    assert rule in sheet.split("@media screen and (min-width: 1366px) {")[-1]


def test_permit_status_and_next_expiry_are_centred_in_header_and_cell():
    source = get_template("dashboard/_compliance_permits.html").template.source

    for column in ("status", "days"):
        assert re.search(rf'"{column}" "" "cell-center" %}}', source)
    for cell in ("id-cx-statecell", "id-cx-expiry"):
        assert f'class="{cell} cell-center"' in source


def test_the_review_history_and_the_day_number_are_centred_on_screen_only():
    history = _read("static/css/compliance.css")
    calendar = _read("static/css/calendar.css")

    assert ".id-cx-hist thead th:last-child, .id-cx-hist tbody td" in history
    assert ".id-cx-hist .id-cx-levels { justify-content: center; }" in history
    assert (
        "@media screen { .fc .fc-daygrid-day-top { justify-content: center; } }"
        in calendar
    )
