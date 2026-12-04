"""LV-471: la tarjeta del incidente (5.3) no afirma plazos que el Manual no fija.

Revisión Opus del informe de noviembre: el Manual Act. 19 (Anexo E §H) sólo pide aviso
inmediato al Jefe de Seguridad de Vuelo y registro en REG-016; 24 h y 5 días son plazos
internos. Sólo cambian rótulos de presentación: el payload congelado es el mismo.
"""

from apps.reporting.fleet_sheet import incident_card
from apps.reporting.test_lv464_fleet_templates import (
    fleet_page,
    html_of,
    payload,
    reader,  # noqa: F401
)


def _labels(card):
    return [label for label, _ in card["rows"]] + [
        name for name, _ in card["deadlines"]
    ]


def _row():
    return payload()["incident_log"]["rows"][0]


def test_the_internal_deadlines_are_labelled_internal():
    labels = _labels(incident_card(_row()))
    assert "Informe escrito (plazo interno 24 h)" in labels
    assert "Análisis (plazo interno 5 días)" in labels


def test_the_notice_says_the_app_has_no_record_instead_of_pending():
    row = _row()
    row["deadlines"]["notice_1h"] = None
    card = incident_card(row)
    label, items = card["deadlines"][0]
    assert label == "Aviso inmediato"
    assert items[0]["text"] == "sin registro en la aplicación"


def test_the_title_row_is_a_description_not_an_investigation():
    labels = _labels(incident_card(_row()))
    assert "Descripción" in labels
    assert "Investigación" not in labels


def test_a_late_report_is_an_internal_warning_not_a_manual_breach(reader):  # noqa: F811
    page = fleet_page(html_of(reader, payload()))
    assert "fuera del plazo interno" in page
    assert "fuera de plazo" not in page.replace("fuera del plazo interno", "")
    assert "Aviso 1 h" not in page
