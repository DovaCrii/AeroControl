"""LV-529: el diseño 5 del informe mensual, regla por regla, con datos ficticios (`v5_case`).

El snapshot se regenera a propósito:
    $env:UPDATE_SNAPSHOTS = "1"; uv run pytest apps/reporting/test_lv529_layout5.py
"""

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from django.urls import reverse

from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter
from apps.reporting import invariants, v5, v5_case
from apps.reporting.builder import LAYOUT, build
from apps.reporting.fleet_sheet import habilitation_rows
from apps.reporting.models import ReportRun
from apps.reporting.printed_sheets import fingerprint
from apps.reporting.test_lv378_summary_coverage_v2 import _edge
from apps.reporting.test_lv464_fleet_templates import login
from apps.reporting.test_lv475_legibility import small_text
from apps.reporting.test_monthly_query_budget import _centres
from apps.reporting.views import MonthlyReportView

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = Path(__file__).resolve().parent / "snapshots"
JSON = SNAPSHOTS / "payload_2026_12_v5.json"
DECEMBER = date(2026, 12, 1)
CUTOFF = date(2026, 12, 31)
#: Medido: el `build()` de agosto son 37 consultas; diciembre suma las 3 del cierre del año.
DECEMBER_BUILD_CEILING = 40

#: Los diseños 1 a 4 no cambian ni un byte (huellas tomadas de `main` 3971debd). Las
#: instantáneas anteriores las vigila además `test_lv473_layout3_views.FROZEN`. El HTML del
#: diseño 3 lleva también el menú y la pantalla: de él se compara lo impreso (LV-516).
FROZEN = {
    "apps/reporting/snapshots/payload_2026_11_layout3.json": "26e5b9d885687af6",
    "static/css/report-a4-v2.css": "cb0feaa68d508764",
    "static/css/report-a4-v3.css": "60d97aa4400dfb97",
    "static/css/report-a4-v4.css": "0b16f60a86d8f66c",
    "static/css/report-a4.css": "56710d2800f2cf78",
    "templates/reporting/_conclusion.html": "721936a8d012ff36",
    "templates/reporting/_foot.html": "c3722dd81713f0d4",
    "templates/reporting/_head.html": "2e08346f74932772",
    "templates/reporting/_leaf.html": "61144c78fffcb559",
    "templates/reporting/_page1_cover.html": "2ae2d80c6698547c",
    "templates/reporting/_page2_summary.html": "5f5b4bc2d9a19b97",
    "templates/reporting/_page3_permits.html": "390f3c487d89b998",
    "templates/reporting/_page4_coverage.html": "235a8a81b5a3ea33",
    "templates/reporting/_page5_plan.html": "6ad6bae040f526a3",
    "templates/reporting/_page6_roster.html": "55afba03e375e5ba",
    "templates/reporting/_pending.html": "f303752a11410ea0",
    "templates/reporting/_plan_block.html": "239c594bcd8ce194",
    "templates/reporting/_print_foot.html": "5ed4acf375485dd6",
    "templates/reporting/_print_head.html": "c9b1db718bb1089e",
    "templates/reporting/_to_resolve.html": "b0e88315124df5f1",
    "templates/reporting/_written.html": "4b704145c45a39e9",
    "templates/reporting/v2/_fleet_item.html": "cf0dfe7682ae3483",
    "templates/reporting/v2/_page2_summary.html": "2a17b1986881fd05",
    "templates/reporting/v2/_page3_permits.html": "682e3f5f2ce125a1",
    "templates/reporting/v2/_page4_coverage.html": "21be2ff58c336863",
    "templates/reporting/v2/_page6_roster.html": "0ac7ef4060b4db7c",
    "templates/reporting/v2/_page7_manual.html": "3ffb48384e06ad76",
    "templates/reporting/v2/_page8_fleet.html": "05f514b0b7bca0f4",
    "templates/reporting/v3/_foot.html": "47a02f6304ed467f",
    "templates/reporting/v3/_page1_cover.html": "9d051a9658b04ddd",
    "templates/reporting/v3/_page2_summary.html": "c9f1f2a20db21fd2",
    "templates/reporting/v3/_page3_habilitation.html": "7bd097e750a11f3d",
    "templates/reporting/v3/_page4_permits.html": "9ccecd30bfb95993",
    "templates/reporting/v3/_page5_manual.html": "383dbfdcc1e51a17",
    "templates/reporting/v3/_page8_incidents.html": "ea910529797ecfa9",
    "templates/reporting/v3/_page_plan_annex.html": "beb500fe124f09af",
    "templates/reporting/v3/_page_roster.html": "5c060fcb972f911f",
    "templates/reporting/v4/_document.html": "63af2a61c6c4b525",
}


#: LV-528: el panel «Estado del informe», sólo de pantalla; no dibuja ningún diseño.
SCREEN_ONLY = {
    "templates/reporting/_report_checks.html",
    "templates/reporting/_report_state.html",
}


def _digest(name):
    data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()[:16]


@pytest.mark.parametrize("name", sorted(FROZEN))
def test_the_earlier_layouts_do_not_change_a_byte(name):
    assert _digest(name) == FROZEN[name], name


def test_the_layout_three_snapshot_prints_the_same():
    html = (SNAPSHOTS / "monthly_2026_11_layout3.html").read_text("utf-8")

    assert fingerprint(html) == (8, "13f6afe1bc0616ad")


def test_every_earlier_template_and_stylesheet_is_fingerprinted():
    on_disk = {
        p.relative_to(ROOT).as_posix()
        for pattern in (
            "templates/reporting/_*.html",
            "templates/reporting/v[234]/*.html",
            "static/css/report-a4.css",
            "static/css/report-a4-v[234].css",
        )
        for p in ROOT.glob(pattern)
    }

    missing = on_disk - set(FROZEN) - SCREEN_ONLY
    assert not missing, sorted(missing)


def test_new_reports_are_emitted_with_layout_five():
    assert LAYOUT == 5


# -- Construcción e invariantes ---------------------------------------------------------


@pytest.mark.django_db
def test_build_freezes_the_new_keys_and_december_has_a_query_ceiling(
    django_assert_max_num_queries,
):
    _centres(0, 3)
    build(DECEMBER)

    with django_assert_max_num_queries(DECEMBER_BUILD_CEILING):
        payload, _missing = build(DECEMBER)

    assert payload["meta"]["layout"] == 5
    assert "recommendations" in payload
    assert "commitments" in payload
    assert payload["year_close"]["from"] == "2026-08-01"
    assert "year_close" not in build(date(2026, 11, 1))[0]


@pytest.mark.parametrize("heavy", [False, True])
def test_both_tables_of_section_two_count_the_same_drones(heavy):
    data = v5_case.payload(heavy=heavy)
    sites = data["site_drones"]

    for row in habilitation_rows(data):
        listed = [d["registration"] for d in row["drones"] if d["registration"]]
        assert sorted(listed) == sites[row["code"]]["drones"], row["code"]
        assert data["linked_drones"].get(row["code"], 0) == row["drones_total"]
    # El estado de la flota y los permisos listados dicen lo mismo de cada dron.
    states = {"in_force": ("in_force",), "pending": ("requested", "upcoming")}
    for drone in data["fleet_status"]["rows"]:
        entries = sites[drone["cost_centre"]]["permits"]
        for permit, listed_as in states.items():
            named = any(
                drone["registration"] in e["aircraft"]
                for e in entries
                if e["state"] in listed_as
            )
            if drone["permit"] == permit:
                assert named, (drone["registration"], permit)


def test_the_invariant_flags_an_operating_site_whose_two_counts_differ():
    data = v5_case.payload()
    data["linked_drones"]["CC-T2"] += 1
    data["site_drones"]["CC-T2"]["drones"].append("RPA-T91")

    assert [code for code, _data in invariants.violations(data)] == ["I16"]


def test_the_invariants_compare_linked_drones_and_the_year_column():
    data = v5_case.payload()
    assert invariants.violations(data) == []

    data["linked_drones"]["CC-T5"] = 0
    data["year_close"]["months"][-1]["values"]["permits_in_force"] += 1

    codes = {code for code, _data in invariants.violations(data)}
    assert codes == {"I16", "I17", "I18"}
    assert len(invariants.check(data)) == 3


def test_the_invariants_compare_the_listed_drones_with_their_permit():
    data = v5_case.payload()
    entry = next(
        e
        for site in data["site_drones"].values()
        for e in site["permits"]
        if e["folio"]
    )
    entry["aircraft"] = [*entry["aircraft"], "RPA-AJENO"]
    data["site_drones"]["CC-T90"]["drones"].pop()

    assert {code for code, _data in invariants.violations(data)} == {"I18", "I19"}


@pytest.mark.django_db
def test_build_freezes_the_drones_each_permit_names():
    centre = CostCenter.objects.create(code="F1", name="Uno", operates_flights=True)
    named, loose = (
        Aircraft.objects.create(
            registration=registration,
            type="drone",
            model="M",
            manufacturer="X",
            cost_center=centre,
        )
        for registration in ("RPA-901", "RPA-902")
    )
    permit = FlightPermission.objects.create(
        cost_center=centre,
        purpose="photogrammetry",
        status=FlightPermission.STATUS_APPROVED,
        location="Sector",
        area_type="unpopulated",
        valid_from=date(2026, 12, 1),
        valid_until=date(2027, 1, 31),
    )
    permit.aircraft_fleet.add(named)
    for model in (FlightPermission, Aircraft):
        model.objects.update(created_at="2026-11-01T12:00:00+00:00")

    payload, _missing = build(DECEMBER)

    site = payload["site_drones"]["F1"]
    assert site["drones"] == [named.registration, loose.registration]
    assert [e["aircraft"] for e in site["permits"]] == [[named.registration]]
    assert payload["linked_drones"] == {"F1": 2}


@pytest.mark.django_db
def test_the_document_says_which_drone_has_no_requested_permit(client):
    login(client)
    html = _render(client, v5_case.payload()).content.decode()

    for text in ("Drones por CC y permiso pedido", "Drones vinculados: 2"):
        assert text in html, text
    assert "✕ Sin permiso solicitado" in html
    assert "● Vigente" in html and "○ En trámite" in html


# -- La hoja de estado, G2, G3 ----------------------------------------------------------


def test_the_states_add_up_to_every_cost_centre():
    data = v5_case.payload()
    summary = v5.summary(data)

    assert sum(s["count"] for s in summary["states"]) == len(data["cost_centres"])
    assert summary["verdict"] == (
        "Operación parcial: 6 de 12 Centros de Costo pueden volar al 31-12-2026."
    )
    assert summary["title"] == "Estado al cierre de diciembre"
    assert len(summary["actions"]) == 5
    assert len(summary["recommendations"]) == 5


def test_the_linked_drones_split_without_losing_any():
    data = v5_case.payload()

    for row in v5.link_rows(data):
        assert row["can"] + row["unnamed"] + row["down"] + row["rest"] == row["linked"]
    assert v5.outside_links(data) == [("CC-T90", 2)]


def test_findings_that_do_not_fit_go_to_the_annex():
    findings = [
        {"severity": "critical", "title": f"Hallazgo {n}", "text": "texto " * 40}
        for n in range(8)
    ]
    data = v5_case.payload()
    shown = v5.summary(data, findings)
    context = MonthlyReportView._sheets(data, findings=findings)
    annexed = [
        block["title"]
        for sheet in context["how_sheets"]
        for block in sheet["rows"]
        if block["kind"] == "finding"
    ]

    assert shown["findings"]["more"] == len(annexed) > 0
    assert sorted(annexed + [f["title"] for f in shown["findings"]["items"]]) == [
        f["title"] for f in findings
    ]


# -- El documento -----------------------------------------------------------------------


def _render(client, data, **extra):
    ReportRun.objects.create(
        period=DECEMBER, revision=0, generated_by="t", payload=data, **extra
    )
    response = client.get(reverse("monthly-report"), {"period": "2026-12"})
    assert response.status_code == 200
    return response


@pytest.mark.django_db
def test_the_document_numbers_its_sheets_and_keeps_every_block(client):
    login(client)
    data = v5_case.payload()
    response = _render(client, data)
    html = response.content.decode()
    total = response.context["total_pages"]

    assert html.count('<div class="rpt-page') == total
    for number in range(1, total + 1):
        assert f"Página {number} de {total}" in html
    for heading in (
        "Estado al cierre de diciembre",
        "Drones vinculados",
        "Compromisos del informe de noviembre",
        "Cierre del año 2026",
        "Cómo leer este informe",
        "En curso: ver sección 5",
        "Elaborado por Levantamiento Digital",
    ):
        assert heading in html, heading
    assert "rpt5-gantt" in html
    assert "rpt3-strip" not in html and "rpt2-strip" not in html
    assert "jej-arte.png" not in html
    assert "report-a4-v5.css" in html
    assert html.count("no evalúan causas") >= 1


@pytest.mark.django_db
def test_the_year_section_is_only_in_december(client):
    login(client)
    data = v5_case.payload()
    del data["year_close"]

    html = _render(client, data).content.decode()

    assert "Cierre del año" not in html
    assert "ver sección 5" not in html


@pytest.mark.django_db
@pytest.mark.parametrize("closes_the_year", [True, False])
def test_a_past_month_of_the_plan_is_not_called_fulfilled(client, closes_the_year):
    """LV-662: que el mes de una fase haya pasado no prueba que la fase se cumpliera."""
    login(client)
    data = v5_case.payload()
    assert [p["state"] for p in data["plan"]["phases"]] == ["done"] * 3 + ["current"]
    if not closes_the_year:
        del data["year_close"]

    html = _render(client, data).content.decode()

    assert "Anexo B · Plan de normalización" in html
    assert "Cumplida" not in html
    # El verde del borde decía lo mismo que la palabra.
    assert "rpt-phase rpt-phase-done" not in html
    assert "En curso" in html


@pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome")
@pytest.mark.django_db
@pytest.mark.parametrize("case", ["prototype", "worst"])
def test_no_sheet_overflows_or_shrinks_the_type(client, tmp_path, case):
    login(client)
    data = v5_case.payload(heavy=case == "worst")
    findings = []
    if case == "worst":
        long = (
            "Revisar el incidente del 12-12-2026 (CC-T1): informe escrito fuera del "
            "plazo interno, sin dato de lesiones, sin dato de daños y sin registro "
            "de reporte a la DGAC."
        )
        data["recommendations"] = [
            {"rule": "R6", "text": long, "cost_centre": "CC-T1"}
        ] * 8
        findings = [
            {"severity": "critical", "title": "T" * 80, "text": "palabra " * 22}
        ] * 10

    small, pages, broken = small_text(
        _render(client, data, findings=findings).content.decode(), tmp_path
    )

    assert not small, small
    assert not broken, broken
    assert all(page["bodyH"] <= 0 for page in pages), pages
    assert all(page["slack"] >= 20 for page in pages[1:]), pages
    assert not any(page["wide"] for page in pages), pages


# -- El caso ficticio, congelado --------------------------------------------------------


def test_the_stored_payload_is_the_fictitious_case():
    stored = JSON.read_text("utf-8")

    assert json.loads(stored) == v5_case.payload()
    assert not re.search(r"\d{7,8}-[\dkK]", stored)


@pytest.mark.django_db
def test_the_monthly_report_in_layout_five_does_not_change(client, monkeypatch):
    from apps.core.testing import pin_now
    from apps.reporting.test_lv464_fleet_templates import NOW
    from apps.reporting.test_snapshot_monthly import _check

    pin_now(monkeypatch, NOW + timedelta(days=40))
    login(client)

    response = _render(
        client,
        json.loads(JSON.read_text("utf-8")),
        findings=[],
        period_note="Nota ficticia del periodo para la prueba.",
    )

    _check("monthly_2026_12_v5", response.content.decode())
