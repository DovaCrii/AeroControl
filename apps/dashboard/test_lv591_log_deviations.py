"""LV-591: filtro por veredicto en la lista de logs y desviaciones del mes en el panel."""

# ruff: noqa: F811 - las fixtures se importan de las pruebas de LV-547

from django.urls import reverse

from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.operations.flightlog.totals import flight_log_totals

from .test_lv547_flight_log_totals import (  # noqa: F401 - fixtures compartidas
    VIEW,
    _log,
    _site,
    site,
    today,
)


def _rows(client, **params):
    response = client.get(reverse("flight-log-list"), params)
    assert response.status_code == 200
    return sorted(a.document.title for a in response.context["objects"])


def _logs(site, today):
    for name, level in (
        ("crit", "critical"),
        ("warn", "warning"),
        ("fine", "ok"),
        ("none", "unavailable"),
        ("old", ""),
    ):
        _log(site, today, name, compliance_level=level)


def test_the_list_filters_by_verdict(site, today):
    _logs(site, today)
    client = login_as(VIEW)

    assert _rows(client, compliance="deviation") == ["crit.txt", "warn.txt"]
    assert _rows(client, compliance="ok") == ["fine.txt"]
    assert _rows(client, compliance="unavailable") == ["none.txt"]
    assert len(_rows(client, compliance="bogus")) == 5


def test_the_filter_does_not_show_another_company_and_needs_the_permission(site, today):
    tenant = OperationalTenant.objects.create(name="Ajena", slug="ajena-591")
    foreign = _site("CC990", "RPA-9900", tenant=tenant)
    _log(foreign, today, "foreign", compliance_level="critical")
    _log(site, today, "mine", compliance_level="critical")

    assert _rows(login_as(VIEW), compliance="deviation") == ["mine.txt"]
    url = reverse("flight-log-list")
    assert login_as().get(url, {"compliance": "deviation"}).status_code == 403


def test_the_month_counts_deviations_and_logs_without_verdict(site, today):
    _logs(site, today)
    _log(site, today, "crit", compliance_level="critical")  # mismo archivo
    client = login_as(VIEW)

    totals = flight_log_totals(client.user, today.replace(day=1), today.replace(day=28))
    assert (totals["deviations"], totals["without_verdict"]) == (2, 2)

    response = client.get(reverse("dashboard"))
    assert 'data-log-deviations="2"' in response.content.decode()
    assert "compliance=deviation" in response.context["log_deviation_url"]
