"""LV-547: la tarjeta del panel «según logs subidos» y su selector. Datos sintéticos."""

from datetime import date, datetime, time, timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Document, DocumentType
from apps.core.models import OperationalTenant
from apps.core.testing import login_as, pin_today_mid_month
from apps.operations.flightlog.totals import flight_log_totals
from apps.operations.models import FlightLogAnalysis
from apps.registry.models import Aircraft, CostCenter

VIEW = "view_flightloganalysis"
CARD = 'id="panel-flight-logs"'


@pytest.fixture
def today(monkeypatch):
    return pin_today_mid_month(monkeypatch)


def _site(code, registration, **extra):
    centre = CostCenter.objects.create(code=code, name=f"Faena {code}", **extra)
    aircraft = Aircraft.objects.create(
        registration=registration,
        type="RPA",
        model="M3",
        manufacturer="DJI",
        cost_center=centre,
        **extra,
    )
    return centre, aircraft


@pytest.fixture
def site(db):
    return _site("CC901", "RPA-9001")


def _log(site, day, sha, duration=1800, distance=2000, status="ok", **extra):
    """Un análisis armado a mano (sin ruta de archivo la señal no lo lee)."""
    centre, aircraft = site
    document = Document.objects.create(
        tenant_id=aircraft.tenant_id,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        doc_type=DocumentType.objects.get(code="flight-log-txt"),
        title=f"{sha}.txt",
        file_path="",
        content_sha256=sha,
    )
    result = {}
    if status == "ok":
        summary = {"started_at_utc": f"{day.isoformat()}T13:00:00Z"}
        if duration is not None:
            summary["duration_s"] = duration
        summary["distance_m"] = distance
        result = {"summary": summary}
    log = FlightLogAnalysis.objects.create(
        document=document,
        cost_center=centre,
        aircraft=aircraft,
        status=status,
        result=result,
        **extra,
    )
    # `auto_now_add` sella la carga con el día real: sin fijarla, un log con error (que se
    # cuenta por su fecha de carga) cae fuera de la ventana del 29 al 31.
    log.created_at = timezone.make_aware(datetime.combine(day, time(12)))
    FlightLogAnalysis.objects.filter(pk=log.pk).update(created_at=log.created_at)
    return log


def _totals(user, today, centre=None):
    return flight_log_totals(
        user, today.replace(day=1), today.replace(day=28), cost_center=centre
    )


@pytest.fixture
def user(db):
    return login_as(VIEW).user


def test_sums_by_aircraft_and_cost_center_with_one_decimal(site, user, today):
    other = _site("CC902", "RPA-9002")
    _log(site, today, "a", duration=1800, distance=2040)
    _log(site, today, "b", duration=3600, distance=1000)
    _log(other, today, "c", duration=900, distance=500)

    totals = _totals(user, today)

    assert totals["total"]["flights"] == 3
    assert totals["total"]["hours"] == 1.8  # 6300 s = 1,75 h
    assert [
        (r["label"], r["flights"], r["hours"], r["km"]) for r in totals["by_aircraft"]
    ] == [
        ("RPA-9001", 2, 1.5, 3.0),
        ("RPA-9002", 1, 0.2, 0.5),
    ]
    assert [(r["label"], r["tone"]) for r in totals["by_cost_center"]] == [
        (site[0].code, site[0].color_tone),
        (other[0].code, other[0].color_tone),
    ]


def test_the_same_file_uploaded_twice_counts_once(site, user, today):
    _log(site, today, "same")
    _log(site, today, "same")
    _log(site, today, "bad", status="error")
    _log(site, today, "bad", status="error")

    totals = _totals(user, today)

    assert totals["total"]["flights"] == 1
    assert totals["errors"] == 1


def test_another_month_archived_and_error_do_not_add(site, user, today):
    _log(site, today, "in")
    _log(site, today.replace(day=1) - timedelta(days=1), "before")
    _log(site, today.replace(day=28) + timedelta(days=5), "after")
    _log(site, today, "gone", is_active=False)
    _log(site, today, "broken", status="error")

    totals = _totals(user, today)

    assert totals["total"]["flights"] == 1
    assert totals["errors"] == 1


def test_missing_duration_is_reported_and_adds_no_hours(site, user, today):
    _log(site, today, "a", duration=3600)
    _log(site, today, "b", duration=None)

    totals = _totals(user, today)

    assert (totals["total"]["flights"], totals["total"]["hours"]) == (2, 1.0)
    assert totals["without_duration"] == 1


def test_without_a_log_date_the_upload_day_decides(site, user, today):
    log = _log(site, today, "undated")
    log.result = {"summary": {"duration_s": 60}}
    log.save(update_fields=["result"])
    uploaded = log.created_at.date()

    assert flight_log_totals(user, uploaded - timedelta(1), uploaded + timedelta(1))[
        "total"
    ]
    assert not flight_log_totals(
        user, uploaded - timedelta(90), uploaded - timedelta(60)
    )["total"]


def test_the_local_day_of_the_log_decides_not_the_utc_one(site, user, today):
    log = _log(site, today, "night")
    log.result = {
        "summary": {
            "started_at": "2026-11-30T23:30:00-03:00",
            "started_at_utc": "2026-12-01T02:30:00+00:00",
            "duration_s": 60,
        }
    }
    log.save(update_fields=["result"])

    november = flight_log_totals(user, date(2026, 11, 1), date(2026, 11, 30))
    december = flight_log_totals(user, date(2026, 12, 1), date(2026, 12, 31))

    assert november["total"]["flights"] == 1
    assert december["total"] is None


def test_without_a_local_time_the_utc_day_decides(site, user, today):
    log = _log(site, today, "utc-only")
    log.result = {
        "summary": {
            "started_at": None,
            "started_at_utc": "2026-12-01T02:30:00+00:00",
            "duration_s": 60,
        }
    }
    log.save(update_fields=["result"])

    december = flight_log_totals(user, date(2026, 12, 1), date(2026, 12, 31))

    assert december["total"]["flights"] == 1


def test_another_company_is_not_counted(site, user, today):
    tenant = OperationalTenant.objects.create(name="Ajena", slug="ajena-547")
    _log(_site("CC990", "RPA-9900", tenant=tenant), today, "foreign")
    _log(site, today, "mine")

    totals = _totals(user, today)

    assert [r["label"] for r in totals["by_aircraft"]] == ["RPA-9001"]


def test_the_selector_is_one_query(site, user, today, django_assert_num_queries):
    _log(site, today, "a")
    _log(_site("CC902", "RPA-9002"), today, "b")

    with django_assert_num_queries(1):
        _totals(user, today)


def test_the_panel_draws_the_card_for_the_chosen_cost_center(site, today):
    other = _site("CC902", "RPA-9002")
    _log(site, today, "a")
    _log(other, today, "b")
    client = login_as(VIEW)

    response = client.get(reverse("dashboard"), {"cost_center": other[0].pk})

    content = response.content.decode()
    assert CARD in content
    assert [r["label"] for r in response.context["log_totals"]["by_aircraft"]] == [
        "RPA-9002"
    ]
    assert response.context["log_month"] == today.replace(day=1)
    assert f"cost_center={other[0].pk}" in response.context["log_url"]


def test_the_card_says_when_there_is_nothing(site, today):
    response = login_as(VIEW).get(reverse("dashboard"))

    content = response.content.decode()
    assert CARD in content
    assert "data-log-table" not in content


def test_without_permission_there_is_no_card(site, today):
    _log(site, today, "a")

    response = login_as().get(reverse("dashboard"))

    assert response.status_code == 200
    assert response.context["log_totals"] is None
    assert CARD not in response.content.decode()
