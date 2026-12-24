"""LV-591: filtro por veredicto en la lista de logs y desviaciones del mes en el panel."""

# ruff: noqa: F811 - las fixtures se importan de las pruebas de LV-547

from django.urls import reverse

from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.operations.flightlog.totals import flight_log_totals

from .test_lv547_flight_log_totals import (  # noqa: F401 - fixtures compartidas
    CARD,
    VIEW,
    _log,
    _site,
    site,
    today,
)


PLANS = "view_geoplan"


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
    client = login_as(VIEW, PLANS)

    assert _rows(client, compliance="deviation") == ["crit.txt", "warn.txt"]
    assert _rows(client, compliance="ok") == ["fine.txt"]
    assert _rows(client, compliance="unavailable") == ["none.txt"]
    assert len(_rows(client, compliance="bogus")) == 5


def test_the_filter_does_not_show_another_company_and_needs_the_permission(site, today):
    tenant = OperationalTenant.objects.create(name="Ajena", slug="ajena-591")
    foreign = _site("CC990", "RPA-9900", tenant=tenant)
    _log(foreign, today, "foreign", compliance_level="critical")
    _log(site, today, "mine", compliance_level="critical")

    assert _rows(login_as(VIEW, PLANS), compliance="deviation") == ["mine.txt"]
    url = reverse("flight-log-list")
    assert login_as().get(url, {"compliance": "deviation"}).status_code == 403


def test_the_month_counts_deviations_and_logs_without_verdict(site, today):
    _logs(site, today)
    _log(site, today, "crit", compliance_level="critical")  # mismo archivo
    client = login_as(VIEW, PLANS)

    totals = flight_log_totals(client.user, today.replace(day=1), today.replace(day=28))
    assert (totals["deviations"], totals["without_verdict"]) == (2, 2)

    response = client.get(reverse("dashboard"))
    assert 'data-log-deviations="2"' in response.content.decode()
    assert "compliance=deviation" in response.context["log_deviation_url"]


def test_without_plan_permission_the_list_neither_offers_nor_applies_the_filter(
    site, today
):
    _logs(site, today)
    client = login_as(VIEW)

    assert len(_rows(client, compliance="deviation")) == 5
    response = client.get(reverse("flight-log-list"), {"compliance": "critical"})
    content = response.content.decode()
    assert 'id="id-filter-verdict"' not in content
    assert not response.context["is_filtered"]
    assert 'id="id-filter-verdict"' in (
        login_as(VIEW, PLANS).get(reverse("flight-log-list")).content.decode()
    )


def test_without_plan_permission_the_card_has_no_deviation_count(site, today):
    _logs(site, today)

    response = login_as(VIEW).get(reverse("dashboard"))

    content = response.content.decode()
    assert CARD in content
    assert "data-log-deviations" not in content
    assert "compliance=" not in content
    assert "deviations" not in response.context["log_totals"]
    assert response.context["log_deviation_url"] is None


def test_a_null_duration_or_distance_does_not_break_the_panel(site, today):
    _log(site, today, "ok", duration=3600, distance=1000)
    log = _log(site, today, "nulls")
    summary = log.result["summary"]
    summary["duration_s"] = summary["distance_m"] = None
    log.save(update_fields=["result"])
    client = login_as(VIEW)

    totals = flight_log_totals(client.user, today.replace(day=1), today.replace(day=28))

    assert (totals["total"]["flights"], totals["total"]["hours"]) == (2, 1.0)
    assert (totals["total"]["km"], totals["without_duration"]) == (1.0, 1)
    assert client.get(reverse("dashboard")).status_code == 200
