"""LV-467: la sección 5 del informe (Manual, Act. 19) queda fuera mientras
`REPORT_MANUAL_SECTION_ENABLED` esté apagado, y se enciende sin tocar código.

Lo que se mide: apagada no hay llave `manual`, ni hoja, ni pendientes de esa sección;
la hoja de flota e incidentes se numera 5 (sin hueco 4 → 6) y la portada declara que la
sección está en preparación; encendida todo es como antes (la flota es la sección 6);
y un informe congelado se dibuja como se emitió con cualquiera de los dos valores.
"""

import json

import pytest
from django.test import override_settings

from apps.reporting.builder import (
    FACTORY_COVER,
    MANUAL_SECTION_PENDING,
    build,
    find_missing,
)
from apps.reporting.checks import manual_warnings
from apps.reporting.manual import collect_manual, manual_section_enabled
from apps.reporting.manual_case import CUTOFF, PERIOD, make_manual_case
from apps.reporting.models import ReportTemplate
from apps.reporting.test_lv378_summary_coverage_v2 import _html, _text
from apps.reporting.test_lv464_fleet_templates import payload as fleet_payload

SNAPSHOTS = "apps/reporting/snapshots/"
SECTION = "Cumplimiento del Manual de Operaciones"
PENDING_LINE = (
    "Sección «Cumplimiento del Manual (Act. 19)» en preparación: se incorpora al "
    "informe cuando se carguen los registros del Manual (REG-016 R2, LVE-002 R1, "
    "REG-018/019/020)."
)


def _frozen_manual_payload():
    with open(SNAPSHOTS + "payload_2026_11_manual.json", encoding="utf-8") as handle:
        return json.load(handle)


def _fleet_with_manual():
    data = fleet_payload()
    data["manual"] = _frozen_manual_payload()["manual"]
    return data


def test_the_default_is_off():
    assert manual_section_enabled() is False


class TestOff:
    @pytest.fixture(autouse=True)
    def _off(self, settings):
        settings.REPORT_MANUAL_SECTION_ENABLED = False

    def test_collect_manual_is_none_and_the_payload_has_no_key(self, db):
        make_manual_case()

        assert collect_manual(PERIOD, CUTOFF, [], False) is None
        payload, _missing = build(PERIOD, cutoff=CUTOFF)
        assert "manual" not in payload

    def test_the_html_has_no_section_five_and_the_cover_says_why(self, db, client):
        make_manual_case()
        payload, _missing = build(PERIOD, cutoff=CUTOFF)

        html = _html(client, payload)

        assert SECTION not in html
        assert "Marco regulatorio" not in html
        assert PENDING_LINE in _text(html)
        assert payload["meta"]["manual_section_pending"] == MANUAL_SECTION_PENDING
        assert "cumplimiento del Manual" not in payload["meta"]["scope"]

    def test_its_indicators_are_not_missing_fields_nor_warned(self, db):
        make_manual_case()
        payload, missing = build(PERIOD, cutoff=CUTOFF)

        assert not [path for path in missing if "manual" in str(path)]
        assert find_missing(payload) == missing
        assert manual_warnings(payload) == []

    def test_the_fleet_sheet_is_section_five(self, db, client):
        data = fleet_payload()

        text = _text(_html(client, data))

        assert "Flota al corte e incidentes" in text
        assert "5.1 Drones por Centro de Costo" in text
        assert "Detalle en la sección 5." in text
        assert "6.1 Drones" not in text

    def test_a_frozen_report_with_manual_is_drawn_as_issued(self, db, client):
        html = _html(client, _fleet_with_manual())
        text = _text(html)

        assert SECTION in html
        assert "6.1 Drones por Centro de Costo" in text
        assert "Detalle en la sección 6." in text
        assert PENDING_LINE not in text

    def test_a_frozen_report_without_the_flag_has_no_declaration(self, db, client):
        # Lo congelado antes (sin `manual` ni la llave nueva) no lleva la línea.
        assert PENDING_LINE not in _text(_html(client, fleet_payload()))


class TestCoverScope:
    """LV-544: el alcance de la portada con la sección 5 apagada."""

    @pytest.fixture(autouse=True)
    def _off(self, settings):
        settings.REPORT_MANUAL_SECTION_ENABLED = False

    def _scope(self, stored):
        ReportTemplate.objects.update_or_create(
            pk=ReportTemplate.current().pk, defaults={"scope": stored}
        )
        return build(PERIOD, cutoff=CUTOFF)[0]["meta"]["scope"]

    @pytest.mark.parametrize(
        "stored",
        [
            FACTORY_COVER["scope"],
            "Vigencia de permisos de vuelo ante la DGAC",  # sembrado por 0005
        ],
    )
    def test_a_factory_scope_is_shortened(self, db, stored):
        assert self._scope(stored) == "Vigencia de permisos de vuelo"

    def test_a_hand_edited_scope_is_respected(self, db):
        edited = "Vigencia de permisos de vuelo ante la DGAC y seguros"

        assert self._scope(edited) == edited


class TestOn:
    @pytest.fixture(autouse=True)
    def _on(self, settings):
        settings.REPORT_MANUAL_SECTION_ENABLED = True

    def test_the_section_is_built_and_drawn_from_the_cutoff(self, db, client):
        make_manual_case()
        payload, _missing = build(PERIOD, cutoff=CUTOFF)

        html = _html(client, payload)

        assert "manual" in payload
        assert "manual_section_pending" not in payload["meta"]
        assert SECTION in html
        assert PENDING_LINE not in _text(html)

    def test_a_cutoff_before_the_act_has_no_section_even_when_on(self, db):
        from datetime import date

        payload, _missing = build(date(2026, 10, 1), cutoff=date(2026, 10, 31))

        assert "manual" not in payload

    def test_the_fleet_sheet_is_section_six(self, db, client):
        text = _text(_html(client, _fleet_with_manual()))

        assert "6.1 Drones por Centro de Costo" in text
        assert "Detalle en la sección 6." in text

    def test_the_value_is_read_on_every_call(self, db):
        make_manual_case()
        with override_settings(REPORT_MANUAL_SECTION_ENABLED=False):
            assert "manual" not in build(PERIOD, cutoff=CUTOFF)[0]
        assert "manual" in build(PERIOD, cutoff=CUTOFF)[0]
