"""LV-548: el veredicto de área y altura se guarda con el análisis. Datos sintéticos."""

# ruff: noqa: F811 - las fixtures se importan de las pruebas de LV-427/LV-432
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.core.testing import login_as
from apps.operations.flightlog import service
from apps.operations.models import FlightLogAnalysis

from .test_lv432_permit_area import (  # noqa: F401 - fixtures compartidas
    CHANGE,
    EAST_OUT,
    READ,
    _analysis,
    _line,
    _track,
    centre,
    isolated_storage,
    permit,
    square_permit,
)

pytestmark = pytest.mark.django_db


def _stored(analysis):
    analysis.refresh_from_db()
    return analysis.compliance_level, analysis.compliance_summary


def test_the_verdict_is_stored_when_the_log_is_analysed(square_permit, monkeypatch):
    analysis = _analysis(square_permit, _track(EAST_OUT))
    monkeypatch.setattr(service, "_parse_document", lambda d: _track(EAST_OUT))

    service.analyze_document(analysis.document, analysis)

    level, summary = _stored(analysis)
    assert level == "critical"
    assert summary["area_kind"] == "plan" and summary["outside_s"] > 0
    assert "payload" not in summary and analysis.compliance_checked_at


def test_a_failed_read_leaves_no_verdict(square_permit, monkeypatch):
    analysis = _analysis(square_permit, _track(EAST_OUT), compliance_level="critical")

    def fail(document):
        raise service.FlightLogError(service.FlightLogError.INCOMPLETE)

    monkeypatch.setattr(service, "_parse_document", fail)
    service.analyze_document(analysis.document, analysis)

    assert _stored(analysis) == ("", {})
    assert analysis.compliance_checked_at is None


def test_a_broken_comparison_does_not_break_the_analysis(square_permit, monkeypatch):
    analysis = _analysis(square_permit, _track(EAST_OUT))
    monkeypatch.setattr(service, "_parse_document", lambda d: _track(EAST_OUT))

    def boom(*args, **kwargs):
        raise ValueError("bad geometry")

    monkeypatch.setattr("apps.operations.flightlog.compliance.check_flight", boom)
    service.analyze_document(analysis.document, analysis)

    assert _stored(analysis) == ("", {})
    assert analysis.status == FlightLogAnalysis.STATUS_OK


def test_linking_the_permit_computes_it(square_permit):
    analysis = _analysis(square_permit, _track(EAST_OUT), permission_id=None)
    analysis.permission = None
    analysis.save()
    client = login_as(*READ, CHANGE)

    response = client.post(
        reverse("flight-analysis", args=[analysis.pk]),
        {"permission": str(square_permit.pk)},
    )

    assert response.status_code == 302
    assert _stored(analysis)[0] == "critical"


def test_recheck_fills_old_rows_and_marks_the_ones_without_a_permit(square_permit):
    inside = _analysis(square_permit, _track(_line([50, 70, 90])))
    loose = _analysis(square_permit, _track(EAST_OUT))
    loose.permission = None
    loose.save()
    assert _stored(inside)[0] == ""
    out = StringIO()

    call_command("analyze_flight_logs", "--recheck-compliance", stdout=out)

    assert "Compliance rechecked: 2." in out.getvalue()
    assert _stored(inside)[0] == "ok"
    assert _stored(loose) == ("unavailable", {})


def test_the_database_rejects_an_unknown_level(square_permit):
    analysis = _analysis(square_permit, _track(EAST_OUT))

    with pytest.raises(IntegrityError), transaction.atomic():
        FlightLogAnalysis.objects.filter(pk=analysis.pk).update(compliance_level="red")
