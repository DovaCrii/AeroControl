"""LV-526: la hoja del Manual concuerda en número y no escribe «Pendiente de Pendiente»."""

import re

import pytest

from apps.reporting.builder import build
from apps.reporting.manual_case import CUTOFF, PERIOD, make_manual_case
from apps.reporting.test_lv378_summary_coverage_v2 import _html, _text

pytestmark = pytest.mark.usefixtures("manual_section_on")


def _sheet_text(client, settings, value):
    settings.REPORT_PLAN_ANNEX_FROM = "2026-11"
    make_manual_case(centres=3, aircraft_count=3)
    payload = build(PERIOD, cutoff=CUTOFF)[0]
    manual = payload["manual"]
    nodes = [
        manual["inspections"]["kpis"][key] for key in ("in_force", "lapsed", "fleet")
    ]
    nodes += [
        row[key]
        for row in manual["evaluations"]["by_kind"]
        for key in ("in_force", "lapsed", "failed_only")
    ]
    nodes += [
        manual["maintenance"]["kpis"][key]
        for key in ("completed_in_window", "open_at_cutoff", "due_by_level")
    ]
    nodes += [manual["missions"]["kpis"]["reviewed_within_24h"]]
    for node in nodes:
        node["value"] = value
    for key in ("missions_flown", "missions_without_record"):
        manual["missions"]["kpis"][key]["value"] = value
    return _text(_html(client, payload))


def test_one_is_written_in_singular(db, client, settings):
    text = _sheet_text(client, settings, 1)

    for phrase in (
        "1 vigente ·",
        "1 vencida ·",
        "1 sólo reprobada ·",
        "1 aeronave con algún nivel vencido",
        "1 cerrada ·",
        "1 abierta al corte",
        "1 misión volada sin REG-016",
    ):
        assert phrase in text, phrase
    assert not re.search(r"\b1 (vencidas|sólo reprobadas|misiones voladas)", text)


def test_no_data_does_not_repeat_pending(db, client, settings):
    text = _sheet_text(client, settings, None)

    assert "Misiones voladas sin REG-016:" in text
    assert "Revisados en 24 h:" in text
    assert not re.search(r"(Pendiente|Pending) de (Pendiente|Pending) mis", text)
