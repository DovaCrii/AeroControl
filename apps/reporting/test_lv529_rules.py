"""LV-529: las reglas del diseño 5 (recomendaciones, compromisos y cierre del año), con datos
ficticios."""

from datetime import date

import pytest

from apps.compliance.models import NonConformity
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter
from apps.reporting import named_drones, recommendations, v5_case, year_close
from apps.reporting.models import ReportRun

DECEMBER = date(2026, 12, 1)
CUTOFF = date(2026, 12, 31)


# -- Recomendaciones y compromisos ------------------------------------------------------


def _base(**extra):
    centre = {
        "code": "CC-1",
        "name": "Uno",
        "permits_in_force": 0,
        "permits_awaiting": 0,
        "permits_not_started": 0,
    }
    return {"meta": {"period": "2026-12"}, "cost_centres": [centre], **extra}


def _permit(**extra):
    return {
        "folio": "JEJ-T-1",
        "cost_centre": "CC-1",
        "status": "approved",
        "in_force": True,
        "in_operation": True,
        "valid_until": "2027-01-30",
        "days_remaining": 30,
        "renews": None,
        "operators": ["Operador 1"],
        **extra,
    }


def _texts(payload, rule, **kwargs):
    return [
        r["text"]
        for r in recommendations.recommendations(payload, **kwargs)
        if r["rule"] == rule
    ]


def test_r1_asks_to_renew_only_what_has_no_request():
    due = _base(permits=[_permit()])
    renewing = _base(
        permits=[
            _permit(),
            _permit(
                folio="JEJ-T-2", status="requested", in_force=False, renews="JEJ-T-1"
            ),
        ]
    )
    later = _base(permits=[_permit(days_remaining=31)])

    assert _texts(due, "R1") == [
        "Iniciar la renovación de JEJ-T-1 (CC-1), que vence el 30-01-2027: "
        "no hay solicitud que lo renueve."
    ]
    assert not _texts(renewing, "R1")
    assert not _texts(later, "R1")


def test_r2_needs_the_previous_report_and_counts_on():
    now = _base()

    assert not _texts(now, "R2")
    busy = _base()
    busy["cost_centres"][0]["permits_in_force"] = 1
    assert not _texts(now, "R2", previous=busy)  # el anterior sí tenía permiso
    assert _texts(now, "R2", previous=_base()) == [
        "CC-1 sigue sin permiso ni solicitud por segundo informe consecutivo."
    ]
    again = _base(recommendations=[{"rule": "R2", "cost_centre": "CC-1", "streak": 2}])
    assert _texts(now, "R2", previous=again) == [
        "CC-1 sigue sin permiso ni solicitud por 3 informes consecutivos."
    ]


def test_r3_names_the_permit_of_the_only_operator():
    payload = _base(
        permits=[
            _permit(),
            _permit(folio="JEJ-T-2", operators=["Operador 1", "Operador 2"]),
        ],
        concentration={"cost_centres_on_one_person_operating": ["CC-1"]},
    )

    assert _texts(payload, "R3") == [
        "CC-1 depende de un único operador designado en JEJ-T-1."
    ]


def _drone(**extra):
    return {
        "registration": "RPA-1",
        "cost_centre": "CC-1",
        "reasons": [],
        "permit": None,
        **extra,
    }


def test_r4_and_r5_come_from_the_fleet_rows():
    payload = _base(
        fleet_status={
            "rows": [
                _drone(),
                _drone(
                    registration="RPA-2",
                    reasons=[{"code": "insurance_expired", "since": "2026-11-20"}],
                ),
                _drone(registration="RPA-3", reasons=[{"code": "insurance_missing"}]),
            ]
        }
    )

    assert _texts(payload, "R4") == ["Incluir RPA-1 en el próximo permiso de CC-1."]
    assert _texts(payload, "R5") == [
        "Regularizar el seguro JAC de RPA-2 (CC-1): vencido desde el 20-11-2026.",
        "Cargar en AeroControl la fecha del seguro JAC de RPA-3 (CC-1).",
    ]


def test_r6_r7_and_r8():
    payload = _base(
        incident_log={
            "rows": [
                {
                    "detected_on": "2026-12-12",
                    "cost_centre": "CC-1",
                    "deadlines": {"report_24h": {"on_time": False}},
                    "injuries": False,
                    "property_damage": True,
                    "reported_to_dgac_at": None,
                }
            ]
        },
        linked_drones={"CC-1": 1, "CC-9": 2},
    )

    assert _texts(payload, "R6") == [
        "Revisar el incidente del 12-12-2026 (CC-1): informe escrito fuera del plazo "
        "interno y sin registro de reporte a la DGAC."
    ]
    assert _texts(payload, "R7", missing_fields=["kpis.x"]) == [
        "Cargar en AeroControl: 1 indicador sin dato al corte."
    ]
    assert not _texts(payload, "R7")
    assert _texts(payload, "R8") == [
        "CC-9 tiene 2 drones vinculados y no registra operación RPA."
    ]


def test_the_commitments_say_what_persists_and_what_no_longer_shows():
    previous = v5_case.payload()
    current = v5_case.payload()
    gone = next(r for r in current["fleet_status"]["rows"] if r["reasons"])
    gone["reasons"] = []

    rows = recommendations.commitments(current, previous, "2026-11")["rows"]

    states = {r["registration"]: r["state"] for r in rows if r["registration"]}
    assert states[gone["registration"]] != "persiste" or gone["permit"] is None
    assert {r["state"] for r in rows} <= {"persiste", "ya no figura"}
    assert recommendations.commitments(current, None) is None
    assert recommendations.commitments(current, {"meta": {}}) is None


def test_a_commitment_that_disappears_is_reported():
    previous = v5_case.payload()
    current = v5_case.payload()
    current["cost_centres"] = []
    current["fleet_status"]["rows"] = []

    rows = recommendations.commitments(current, previous, "2026-11")["rows"]

    assert rows and {r["state"] for r in rows} == {"ya no figura"}


# -- Cierre del año ---------------------------------------------------------------------


def test_the_days_are_the_union_of_the_intervals():
    start, end = date(2026, 8, 1), date(2026, 12, 31)
    spans = [
        (date(2026, 7, 1), date(2026, 8, 10)),
        (date(2026, 8, 5), date(2026, 8, 20)),
        (date(2026, 9, 1), date(2026, 9, 1)),
    ]

    assert year_close.days_covered(spans, start, end) == 21


def test_only_december_2026_closes_the_year():
    assert year_close.applies(DECEMBER)
    assert not year_close.applies(date(2026, 11, 1))
    assert not year_close.applies(date(2027, 12, 1))


@pytest.mark.django_db
def test_the_series_come_from_the_approved_revisions_and_gaps_are_declared():
    kpis = {"kpis": {"permits_in_force": {"value": 7}}}
    ReportRun.objects.create(
        period=date(2026, 8, 1),
        revision=0,
        generated_by="t",
        status=ReportRun.STATUS_APPROVED,
        payload=kpis,
    )
    ReportRun.objects.create(
        period=date(2026, 9, 1), revision=0, generated_by="t", payload=kpis
    )
    centre = CostCenter.objects.create(code="F1", name="Uno", operates_flights=True)
    FlightPermission.objects.create(
        cost_center=centre,
        purpose="photogrammetry",
        status=FlightPermission.STATUS_APPROVED,
        location="Sector",
        area_type="unpopulated",
        valid_from=date(2026, 12, 2),
        valid_until=date(2027, 1, 31),
    )
    FlightPermission.objects.update(created_at="2026-12-01T12:00:00+00:00")
    NonConformity.objects.create(
        source=NonConformity.SOURCE_INCIDENT,
        detected_on=date(2026, 10, 1),
        description="Ficticio",
    )

    year = year_close.collect_year(DECEMBER, CUTOFF, v5_case.payload(), [centre])

    months = {m["period"]: m for m in year["months"]}
    assert months["2026-08"]["values"]["permits_in_force"] == 7
    assert months["2026-09"]["source"] == "missing"  # un borrador no cuenta
    assert months["2026-09"]["values"] == {}
    assert months["2026-12"]["source"] == "this_report"
    assert year["permit_days"] == [{"code": "F1", "name": "Uno", "days": 30}]
    assert (year["permits_started"], year["renewals_started"]) == (1, 0)
    assert year["incidents"] == 1


# -- Drones por CC y permiso pedido -----------------------------------------------------


def _permit_row(folio, cc, aircraft, **extra):
    return {
        "folio": folio,
        "cost_centre": cc,
        "aircraft": aircraft,
        "in_force": True,
        "status": "approved",
        "valid_until": "2027-01-30",
        **extra,
    }


def test_each_cost_centre_lists_the_drones_each_permit_names():
    payload = {
        "cost_centres": [{"code": "CC-1"}, {"code": "CC-2"}],
        "permits": [
            _permit_row("JEJ-T-1", "CC-1", ["RPA-1"]),
            _permit_row(
                "JEJ-T-2", "CC-1", ["RPA-2"], in_force=False, status="requested"
            ),
            _permit_row("JEJ-T-3", "CC-2", ["RPA-4"]),
        ],
    }
    linked = {"CC-1": ["RPA-1", "RPA-2", "RPA-3", "RPA-4"]}

    sites = named_drones.collect(payload, linked)

    assert sites["CC-1"]["drones"] == ["RPA-1", "RPA-2", "RPA-3", "RPA-4"]
    assert named_drones.lines(sites, "CC-1") == [
        {
            "folio": "JEJ-T-1",
            "state": "in_force",
            "until": "2027-01-30",
            "aircraft": ["RPA-1"],
        },
        {
            "folio": "JEJ-T-2",
            "state": "requested",
            "until": "2027-01-30",
            "aircraft": ["RPA-2"],
        },
        {"state": "elsewhere", "drones": [("RPA-4", ["JEJ-T-3 (CC-2)"])]},
        {"state": "without", "aircraft": ["RPA-3"]},
    ]


def test_a_sigo_request_names_no_drone():
    payload = {"filed_requests": [{"cost_centre": "CC-1", "title": "x"}]}

    sites = named_drones.collect(payload, {"CC-1": ["RPA-1"]})

    assert [line["state"] for line in named_drones.lines(sites, "CC-1")] == [
        "filed",
        "without",
    ]
