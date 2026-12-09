"""LV-464: la flota al corte y los incidentes, dibujados en el informe v2.

Lo que protege, por orden de gravedad:

1. **Los informes congelados no cambian**: sin las llaves de LV-463 no hay columna,
   ni hoja, ni líneas de resumen, ni «Corte · emitido» en el pie.
2. **Una hoja nunca recorta**: la sección 6 se reparte con alturas medidas y ninguna
   unidad se parte (la medición con Edge está en `test_lv464_fleet_pdf.py`).
3. **Sin dato es «Pendiente», nunca cero**, y **las personas no se nombran** (D7).
4. **Cada pieza dice lo que debe**: la columna «a de n» con ✕, las pastillas con símbolo y
   palabra, la tabla con «†», la tarjeta del incidente, el resumen y su semáforo.

Datos ficticios (`CC90x`, `RPA-T1…`, un incidente sin nombres) y fechas fijas. El payload
`payload_2026_11_fleet.json` se regenera a mano; el HTML con `UPDATE_SNAPSHOTS=1`.
"""

import copy
import json
import re
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission, User
from django.urls import reverse

from apps.core.testing import pin_now
from apps.reporting import invariants
from apps.reporting.fleet_sheet import (
    PILL_REASON_WORDS,
    REASON_WORDS,
    drone_pill_parts,
    fleet_blocks,
    fleet_summary,
)
from apps.reporting.models import ReportRun
from apps.reporting.pagination import (
    FOOTER_TOP_PX,
    V2_CONTINUATION_TOP_PX,
    V2_FLEET_FIRST_TOP_PX,
    V2_SAFETY_PX,
    fleet_sheets,
    fleet_unit_px,
)
from apps.reporting.templatetags.report_svg import drone_pill
from apps.reporting.test_snapshot_monthly import _check

SNAPSHOTS = Path(__file__).parent / "snapshots"
PERIOD = date(2026, 11, 1)
NOW = datetime(2026, 12, 2, 15, 0, tzinfo=dt_timezone.utc)
FLEET_JSON = SNAPSHOTS / "payload_2026_11_fleet.json"
NEW_KPIS = (
    "aircraft_total",
    "aircraft_not_operational",
    "aircraft_without_permit",
    "incidents_with_damage",
    "incidents_with_injuries",
)
NEW_ROW_KEYS = (
    "fleet_total",
    "fleet_covered",
    "fleet_covered_pending",
    "fleet_uncovered",
)


def payload():
    return json.loads(FLEET_JSON.read_text("utf-8"))


def frozen_payload():
    """El mismo informe como se emitía antes de LV-463: sin ninguna llave de flota."""
    data = payload()
    data.pop("fleet_status")
    data.pop("incident_log")
    data["meta"].pop("built_on")
    for key in NEW_KPIS:
        data["kpis"].pop(key)
    for row in data["cost_centres"]:
        for key in NEW_ROW_KEYS:
            row.pop(key)
    return data


def all_clear_payload():
    """Todos los drones operativos y ningún incidente: no hay hoja de flota."""
    data = payload()
    for row in data["fleet_status"]["rows"]:
        row.update(operational=True, permit="in_force", reasons=[])
    data["incident_log"] = {"rows": [], "late": []}
    data["kpis"]["aircraft_not_operational"]["value"] = 0
    data["kpis"]["aircraft_without_permit"]["value"] = 0
    for key in (
        "incidents",
        "incidents_open",
        "incidents_with_damage",
        "incidents_with_injuries",
    ):
        data["kpis"][key]["value"] = 0
    return data


def login(client):
    user = User.objects.create_user("reader", password="x")
    user.user_permissions.add(
        Permission.objects.get(
            codename="view_reportrun", content_type__app_label="reporting"
        )
    )
    client.force_login(user)
    return client


@pytest.fixture
def reader(client, db):
    return login(client)


def render(client, data, **extra):
    ReportRun.objects.create(
        period=PERIOD, revision=0, generated_by="t", payload=data, **extra
    )
    response = client.get(reverse("monthly-report"), {"period": "2026-11"})
    assert response.status_code == 200
    return response


def html_of(client, data, **extra):
    return render(client, data, **extra).content.decode()


def text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def pages(html):
    """El texto de cada hoja `rpt-page` del documento (la portada es la primera)."""
    return [text(part) for part in html.split('<div class="rpt-page')[1:]]


def page_with(html, needle):
    found = [page for page in pages(html) if needle in page]
    assert found, f"ninguna hoja dice {needle!r}"
    return found[0]


def fleet_page(html):
    """El texto de **todas** las hojas de la sección 6, en orden."""
    found = [page for page in pages(html) if "Flota al corte e incidentes" in page]
    assert found, "ninguna hoja de la sección 6"
    return " ".join(found)


# -- El payload ficticio es coherente ------------------------------------------------


class TestTheFictitiousPayload:
    def test_it_satisfies_the_invariants_and_names_nobody(self):
        data = payload()

        assert invariants.violations(data) == []
        assert data["meta"]["built_on"] == "2026-12-01"
        assert data["meta"]["cutoff"] == "2026-11-30"
        names = json.dumps(data["incident_log"])
        assert "pilot_name" not in names
        assert all(
            row["registration"].startswith("RPA-T")
            for row in data["fleet_status"]["rows"]
        )


# -- 1 · La columna «Pueden operar» en la cobertura -------------------------------


class TestTheCoverageColumn:
    def test_it_says_a_of_n_with_a_cross_when_a_is_below_n(self, reader):
        html = html_of(reader, payload())
        page = page_with(html, "Cobertura por Centro de Costo")

        assert "Pueden operar" in page
        # CC901: 3 de 4 pueden operar; CC903: 0 de 2.
        assert "✕ 3 de 4 drones" in page
        assert "✕ 0 de 2 drones" in page
        # Una faena sin drones dice «Sin drones», no «0 de 0».
        assert "0 de 0" not in page
        assert "Sin drones" in page

    def test_a_site_with_every_drone_covered_has_no_cross(self, reader):
        data = payload()
        row = next(r for r in data["cost_centres"] if r["code"] == "CC902")
        row.update(fleet_total=2, fleet_covered=2)

        page = page_with(html_of(reader, data), "Cobertura por Centro de Costo")

        assert "2 de 2 drones" in page
        assert "✕ 2 de 2 drones" not in page

    def test_the_status_chip_does_not_change(self, reader):
        def chips(html):
            return re.findall(r"rpt2-chip rpt2-chip-\w+\">([^<]+)<", html)

        new = chips(html_of(reader, payload()))
        old = chips(html_of(_second_client(reader), frozen_payload()))

        assert new and new == old

    def test_without_fleet_total_the_table_is_the_one_that_was_issued(self, reader):
        html = html_of(reader, frozen_payload())

        assert "Pueden operar" not in html
        assert "rpt2-cov-fleet" not in html

    def test_the_grid_has_one_more_column_and_the_same_row_height(self):
        """Medido en el navegador: 398,6 px con y sin la columna (nombres cortos)."""
        css = (
            Path(__file__).resolve().parents[2] / "static/css/report-a4-v2.css"
        ).read_text("utf-8")
        match = re.search(r"\.rpt2-cov-fleet \{ grid-template-columns: ([^;]+);", css)
        widths = match.group(1).split()

        assert len(widths) == 8  # las siete de siempre + «Pueden operar»
        fixed = sum(int(w[:-2]) for w in widths if w.endswith("px"))
        assert fixed < 690 - 150  # la columna del nombre conserva su ancho útil


# -- 2 · Sección 6: flota al corte e incidentes ---------------------------------------


class TestThePills:
    @pytest.mark.parametrize(("code", "word"), sorted(REASON_WORDS.items()))
    def test_every_reason_has_a_symbol_and_a_word(self, code, word):
        parts = drone_pill_parts(
            {"registration": "RPA-T1", "reasons": [{"code": code}]}
        )

        assert parts["symbol"] == "✕"
        assert parts["word"] == "no operativo: " + PILL_REASON_WORDS.get(code, word)
        assert parts["tone"] == "critical"

    def test_an_operational_drone_is_a_dot_and_a_word(self):
        parts = drone_pill_parts(
            {"registration": "RPA-T1", "reasons": [], "permit": "in_force"}
        )

        assert (parts["symbol"], parts["word"], parts["tone"]) == (
            "●",
            "puede operar",
            "nominal",
        )

    def test_with_two_reasons_it_shows_the_first_and_plus_one(self):
        row = {
            "registration": "RPA-T3",
            "reasons": [
                {"code": "insurance_expired", "as_of": "cutoff"},
                {"code": "level_overdue", "as_of": "cutoff"},
            ],
        }

        html = str(drone_pill(row))

        assert "no operativo: seguro vencido" in html and "+1" in html
        assert "mantención vencida" not in html

    def test_a_borrowed_unregistered_aircraft_is_a_circle_with_a_dashed_border(self):
        html = str(drone_pill({"external": True}))

        assert "○" in html and "prestado · no inscrito" in html
        assert "rpt2-pill-ext" in html

    def test_a_dagger_marks_a_reason_measured_at_the_issue_date(self):
        row = {
            "registration": "RPA-T6",
            "reasons": [{"code": "workshop", "as_of": "built_on"}],
        }

        assert "†" in str(drone_pill(row))
        row["reasons"][0]["as_of"] = "cutoff"
        assert "†" not in str(drone_pill(row))

    def test_the_registration_is_monospaced_and_escaped(self):
        html = str(drone_pill({"registration": "<b>RPA</b>", "reasons": []}))

        assert "<b>RPA</b>" not in html
        assert "&lt;b&gt;RPA&lt;/b&gt;" in html
        assert 'class="rpt2-mono"' in html


class TestSectionSixBlocks:
    def test_sites_with_a_drone_down_come_first(self):
        data = payload()
        for row in data["fleet_status"]["rows"]:
            if row["cost_centre"] == "CC901":
                row.update(operational=True, permit="in_force", reasons=[])

        units = [b for b in fleet_blocks(data) if b["kind"] == "cc"]

        assert [u["code"] for u in units] == ["CC902", "CC903", "CC901"]
        assert units[-1]["grounded"] == 0

    def test_each_unit_counts_operational_and_with_permit(self):
        units = {b["code"]: b for b in fleet_blocks(payload()) if b["kind"] == "cc"}

        assert (units["CC901"]["operational"], units["CC901"]["total"]) == (3, 4)
        assert units["CC901"]["can_operate"] == 3
        assert (units["CC903"]["operational"], units["CC903"]["can_operate"]) == (0, 0)

    def test_the_borrowed_aircraft_of_an_incident_is_a_pill_of_its_site(self):
        unit = next(
            b
            for b in fleet_blocks(payload())
            if b["kind"] == "cc" and b["code"] == "CC901"
        )

        assert sum(1 for pill in unit["pills"] if pill.get("external")) == 1
        # Y no cuenta como dron de la flota.
        assert unit["total"] == 4

    def test_no_sheet_without_a_grounded_aircraft_or_an_incident(self):
        assert fleet_blocks(all_clear_payload()) == []
        assert fleet_blocks(frozen_payload()) == []

    def test_a_late_incident_alone_still_draws_the_section(self):
        data = all_clear_payload()
        data["incident_log"]["late"] = payload()["incident_log"]["late"]

        kinds = [b["kind"] for b in fleet_blocks(data)]

        assert "late" in kinds and "incident" not in kinds


class TestSectionSix:
    def test_the_pills_say_the_symbol_and_the_word(self, reader):
        page = fleet_page(html_of(reader, payload()))

        assert "5.1 Drones por Centro de Costo · corte 30-11-2026" in page
        assert "● RPA-T1 puede operar" in page
        assert "✕ RPA-T3 no operativo: seguro vencido +1" in page
        assert "✕ RPA-T6 † no operativo: en servicio técnico" in page
        assert "○ Equipo externo prestado · no inscrito" in page
        assert "4 drones · 3 pueden operar" in page

    def test_registrations_and_site_codes_use_the_monospaced_class(self, reader):
        html = html_of(reader, payload())

        assert '<span class="rpt2-mono">RPA-T3</span>' in html
        assert re.search(r'<strong class="rpt2-mono">CC901</strong>', html)

    def test_the_not_operational_table_has_registration_site_reason_and_since(
        self, reader
    ):
        page = fleet_page(html_of(reader, payload()))

        assert (
            "5.2 Equipos no operativos al corte — no pueden operar hasta resolverse"
            in page
        )
        assert "Matrícula CC responsable Motivo Desde" in page
        assert (
            "RPA-T3 CC901 ✕ Seguro vencido ✕ Mantención vencida 10-11-2026 20-11-2026"
            in page
        )
        # Sin fecha conocida es Pendiente, nunca 0 ni la de hoy.
        assert "RPA-T8 CC903 ✕ Sin permiso que lo cubra Pendiente" in page

    def test_the_dagger_marks_only_what_has_no_history(self, reader):
        page = fleet_page(html_of(reader, payload()))

        assert re.search(r"RPA-T6 CC902 ✕ En taller †", page)
        assert "Seguro vencido †" not in page
        assert "Mantención vencida †" not in page
        assert (
            "† Estado a la fecha de emisión (01-12-2026): la aplicación no guarda "
            "historial de este dato." in page
        )

    def test_no_note_when_nothing_is_measured_at_the_issue_date(self, reader):
        data = payload()
        for row in data["fleet_status"]["rows"]:
            for reason in row["reasons"]:
                reason["as_of"] = "cutoff"

        page = fleet_page(html_of(reader, data))

        assert "†" not in page
        assert "la aplicación no guarda historial" not in page

    def test_the_incident_card_says_what_happened_without_naming_anyone(self, reader):
        data = payload()
        data["incident_log"]["rows"][0]["pilot_name"] = "Nombre Ficticio Apellido"
        data["incident_log"]["rows"][0]["pilot_rut"] = "11111111-1"

        html = html_of(reader, data)
        page = fleet_page(html)

        assert "5.3 Incidentes del período" in page
        assert (
            "▲ INCIDENTE 28-11-2026 · 14:30 · CC901 (responsable) Estado: Abierto"
            in page
        )
        assert "Tipo Daño a la propiedad, sin lesiones" in page
        assert "Lugar Sector de pruebas A" in page
        assert "Daños ▲ Sí, daño a la propiedad" in page
        assert "Lesiones Sin lesiones" in page
        assert (
            "Equipo ✕ Equipo ficticio, prestado por proveedor — NO INSCRITO en la flota"
            in page
        )
        assert "Piloto ✕ NO INSCRITO en el padrón" in page
        assert "Descripción Incidente ficticio de prueba" in page
        assert "Nombre Ficticio" not in html and "11111111-1" not in html

    def test_the_deadlines_say_pending_met_or_missed(self, reader):
        page = fleet_page(html_of(reader, payload()))

        assert "Aviso inmediato: sin registro en la aplicación" in page
        assert (
            "Informe escrito (plazo interno 24 h): ✕ 01-12-2026 fuera del plazo interno"
            in page
        )
        assert "Análisis (plazo interno 5 días): vence 03-12-2026" in page
        assert "DGAC: Pendiente" in page

        data = payload()
        deadlines = data["incident_log"]["rows"][0]["deadlines"]
        deadlines["report_24h"] = {
            "due": "2026-11-29",
            "done_on": "2026-11-29",
            "on_time": True,
        }
        data["incident_log"]["rows"][0]["reported_to_dgac_at"] = "2026-11-29"
        data["incident_log"]["rows"][0]["status"] = "closed"
        page = fleet_page(html_of(_second_client(reader), data))
        assert "Informe escrito (plazo interno 24 h): ✓ 29-11-2026 en plazo" in page
        assert "DGAC: 29-11-2026" in page
        assert "Estado: Cerrado" in page

    def test_a_missing_hour_or_report_is_pending_never_zero(self, reader):
        data = payload()
        row = data["incident_log"]["rows"][0]
        row.update(
            occurred_time=None, injuries=None, property_damage=None, location=None
        )
        row["deadlines"]["report_24h"] = {
            "due": "2026-11-29",
            "done_on": None,
            "on_time": None,
        }

        page = fleet_page(html_of(reader, data))

        assert "hora Pendiente" in page
        assert "Tipo Pendiente" in page and "Lugar Pendiente" in page
        assert "Daños Pendiente" in page and "Lesiones Pendiente" in page
        assert (
            "Informe escrito (plazo interno 24 h): Pendiente (vence 29-11-2026)" in page
        )

    def test_the_late_incidents_are_listed_with_both_dates(self, reader):
        page = fleet_page(html_of(reader, payload()))

        assert "5.4 Incidentes de meses anteriores registrados tarde" in page
        assert "Hecho del 20-10-2026, cargado el 05-11-2026 · CC902" in page

    def test_without_late_incidents_there_is_no_late_list(self, reader):
        data = payload()
        data["incident_log"]["late"] = []

        assert "registrados tarde" not in html_of(reader, data)

    def test_with_only_grounded_drones_it_says_there_were_no_incidents(self, reader):
        data = payload()
        data["incident_log"] = {"rows": [], "late": []}
        data["kpis"]["incidents"]["value"] = 0

        page = fleet_page(html_of(reader, data))

        assert "5.3 Incidentes del período" in page
        assert "Sin incidentes en el período." in page
        assert "▲ INCIDENTE" not in page

    def test_with_only_an_incident_it_says_every_drone_is_operational(self, reader):
        data = payload()
        for row in data["fleet_status"]["rows"]:
            row.update(operational=True, permit="in_force", reasons=[])

        page = fleet_page(html_of(reader, data))

        assert "5.2 Equipos no operativos al corte" in page
        assert "Todos los drones de la flota operativos al corte." in page
        assert "Matrícula CC responsable" not in page

    def test_nothing_to_say_is_no_sheet_at_all(self, reader):
        html = html_of(reader, all_clear_payload())

        assert "Flota al corte e incidentes" not in html

    def test_the_sheet_goes_after_the_plan_and_before_the_annex(self, reader):
        context = render(reader, payload()).context

        fleet = [s["page"] for s in context["fleet_sheets"]]
        annex = [s["page"] for s in context["roster_sheets"]]
        assert context["coverage_page"] < min(fleet)
        assert fleet == list(range(fleet[0], fleet[0] + len(fleet)))
        assert annex and max(fleet) + 1 == min(annex)

    def test_with_the_manual_section_the_sheet_goes_after_it(self, reader):
        manual = json.loads(
            (SNAPSHOTS / "payload_2026_11_manual.json").read_text("utf-8")
        )["manual"]
        data = payload()
        data["manual"] = manual

        context = render(reader, data).context

        after_manual = max(s["page"] for s in context["manual_sheets"])
        assert context["manual_sheets"]
        assert min(s["page"] for s in context["fleet_sheets"]) == after_manual + 1

    def test_the_numbering_counts_the_new_sheets(self, reader):
        response = render(reader, payload())
        html = response.content.decode()
        sheets = response.context["fleet_sheets"]
        found = re.findall(r"Página (\d+) de (\d+)", text(html))
        total = response.context["total_pages"]

        assert sheets and all(
            s["page"] > response.context["coverage_page"] for s in sheets
        )
        assert [int(n) for n, _ in found] == list(range(1, total + 1))
        assert {int(m) for _, m in found} == {total}
        assert total == len(pages(html))

    def test_the_new_sheets_leave_the_other_numbers_alone(self, reader):
        with_sheet = render(reader, payload()).context["total_pages"]
        without = render(_second_client(reader), all_clear_payload()).context[
            "total_pages"
        ]

        assert with_sheet == without + len(
            fleet_sheets(fleet_blocks(payload()), first_page=1)
        )


def _second_client(client):
    """Borra la revisión anterior (una por período) para volver a dibujar otro payload."""
    ReportRun.objects.all().delete()
    user = User.objects.get(username="reader")
    client.force_login(user)
    return client


# -- 3 · La hoja 2: resumen y semáforo -------------------------------------------------


class TestTheSummary:
    def test_the_grounded_line_names_up_to_two_and_the_rest(self, reader):
        page = page_with(html_of(reader, payload()), "Resumen ejecutivo")

        assert (
            "✕ 4 de 9 drones no operativos al corte: RPA-T3 (CC901, seguro vencido), "
            "RPA-T6 (CC902, en taller) y 2 más. Detalle en la sección 5." in page
        )

    def test_one_grounded_drone_is_singular_and_has_no_rest(self, reader):
        data = payload()
        rows = data["fleet_status"]["rows"]
        for row in rows:
            if row["registration"] != "RPA-T3":
                row.update(operational=True, permit="in_force", reasons=[])
        data["kpis"]["aircraft_not_operational"]["value"] = 1

        page = page_with(html_of(reader, data), "Resumen ejecutivo")

        assert (
            "✕ 1 de 9 drones no operativos al corte: RPA-T3 (CC901, seguro vencido). "
            "Detalle en la sección 5." in page
        )

    def test_the_incident_line_is_extended(self, reader):
        page = page_with(html_of(reader, payload()), "Resumen ejecutivo")

        assert (
            "✕ 1 incidente en el período (28-11-2026, CC901): daño a la propiedad, "
            "sin lesiones; equipo y piloto no inscritos. Abierto al corte." in page
        )

    def test_two_extra_rows_in_the_staff_block(self, reader):
        page = page_with(html_of(reader, payload()), "Resumen ejecutivo")

        assert "Drones que pueden operar" in page
        assert "Incidentes del período 1 1 con daño · 0 con lesiones" in page

    def test_an_unknown_damage_count_is_pending_not_zero(self, reader):
        data = payload()
        data["kpis"]["incidents_with_damage"]["value"] = None

        page = page_with(html_of(reader, data), "Resumen ejecutivo")

        assert re.search(r"Incidentes del período 1 Pendiente con daño", page)

    def test_all_clear_says_so_with_a_dot(self, reader):
        page = page_with(html_of(reader, all_clear_payload()), "Resumen ejecutivo")

        assert (
            "● Todos los 9 drones operativos al corte; sin incidentes en el período."
            in page
        )
        assert "no operativos al corte" not in page

    def test_the_four_kpi_cards_do_not_change(self, reader):
        new = page_with(html_of(reader, payload()), "Resumen ejecutivo")
        old = page_with(
            html_of(_second_client(reader), frozen_payload()), "Resumen ejecutivo"
        )

        for needle in (
            "Centros de Costo habilitados",
            "Permisos vigentes",
            "Vencen en 60 días",
            "En trámite ante la DGAC",
        ):
            assert needle in new and needle in old

    @pytest.mark.parametrize(
        ("change", "tone"),
        [
            ("injuries", "critical"),
            ("aircraft_unregistered", "critical"),
            ("pilot_unregistered", "critical"),
            ("drone_down", "critical"),
            ("incident_only", "warning"),
            ("nothing", "nominal"),
        ],
    )
    def test_the_traffic_light(self, change, tone):
        data = all_clear_payload()
        incident = copy.deepcopy(payload()["incident_log"]["rows"][0])
        incident.update(aircraft="registered", pilot="registered", injuries=False)
        if change == "drone_down":
            row = data["fleet_status"]["rows"][0]
            row.update(
                operational=False,
                reasons=[{"code": "workshop", "since": None, "as_of": "cutoff"}],
            )
            data["kpis"]["aircraft_not_operational"]["value"] = 1
        elif change != "nothing":
            if change == "injuries":
                incident["injuries"] = True
            if change == "aircraft_unregistered":
                incident["aircraft"] = "not_registered"
            if change == "pilot_unregistered":
                incident["pilot"] = "not_registered"
            data["incident_log"]["rows"] = [incident]
            data["kpis"]["incidents"]["value"] = 1

        summary = fleet_summary(data)

        assert summary["tone"] == tone
        assert (
            summary["tone_symbol"]
            == {"critical": "✕", "warning": "▲", "nominal": "●"}[tone]
        )

    def test_not_named_in_the_permit_is_a_warning_not_a_cross(self):
        data = all_clear_payload()
        incident = copy.deepcopy(payload()["incident_log"]["rows"][0])
        incident.update(aircraft="not_named", pilot="not_named", injuries=False)
        data["incident_log"]["rows"] = [incident]

        summary = fleet_summary(data)

        assert summary["tone"] == "warning"
        assert summary["incident"]["symbol"] == "▲"
        assert "no nombrado en el permiso" in summary["incident"]["text"]

    def test_the_incident_symbol_in_the_page_follows_the_light(self, reader):
        data = all_clear_payload()
        incident = copy.deepcopy(payload()["incident_log"]["rows"][0])
        incident.update(aircraft="registered", pilot="registered", injuries=False)
        data["incident_log"]["rows"] = [incident]
        data["kpis"]["incidents"]["value"] = 1

        html = html_of(reader, data)

        assert re.search(
            r'<b class="rpt2-sym-warning">▲</b> 1 incidente en el período', html
        )

    def test_a_frozen_payload_keeps_its_old_incident_line(self, reader):
        data = frozen_payload()
        data["kpis"]["incidents"]["value"] = 2
        data["kpis"]["incidents_open"]["value"] = 1

        page = page_with(html_of(reader, data), "Resumen ejecutivo")

        assert "2 incidentes en el período, 1 sin cerrar al corte." in page
        assert "no operativos" not in page and "Drones operativos al corte" not in page


# -- 4 · El pie ------------------------------------------------------------------------


class TestTheFooter:
    def test_it_says_cutoff_and_issue_date_when_the_payload_has_built_on(self, reader):
        html = html_of(reader, payload())

        footers = re.findall(r"Corte 30-11-2026 · emitido 01-12-2026 · ", text(html))
        assert len(footers) == len(pages(html))

    def test_a_frozen_payload_has_the_old_footer(self, reader):
        html = html_of(reader, frozen_payload())

        assert "emitido 01-12" not in text(html)

    def test_the_fleet_sheet_footer_names_its_source(self, reader):
        html = html_of(reader, payload())

        assert (
            "Fuente: AeroControl — Flota y Cumplimiento, corte al 30-11-2026."
            in text(html)
        )


# -- 5 · Congelados y paginación -------------------------------------------------------


NEW_MARKERS = (
    "rpt2-pill",
    "rpt2-fu",
    "rpt2-gnd",
    "rpt2-inc",
    "rpt2-cov-fleet",
    "rpt2-mono",
    "Flota al corte",
    "Corte 30-11-2026 · emitido",
)


class TestFrozenReportsDrawNothingNew:
    def test_a_payload_without_the_keys_has_no_trace_of_the_new_pieces(self, reader):
        response = render(reader, frozen_payload())
        html = response.content.decode()

        assert response.context["fleet_sheets"] == []
        for marker in NEW_MARKERS:
            assert marker not in html, marker


class TestTheFleetHtmlSnapshot:
    """El informe de noviembre con flota e incidente, congelado. Se regenera a propósito:

    $env:UPDATE_SNAPSHOTS = "1"; uv run pytest apps/reporting/test_lv464_fleet_templates.py
    """

    @pytest.mark.usefixtures("example_contact")
    def test_the_monthly_report_with_the_fleet_sheet_does_not_change(
        self, client, db, monkeypatch
    ):
        pin_now(monkeypatch, NOW)
        login(client)  # después de fijar el reloj: la sesión nace en la fecha fijada

        response = render(
            client,
            payload(),
            findings=[],
            period_note="Nota ficticia del periodo para la prueba.",
        )

        _check("monthly_2026_11_fleet", response.content.decode())


def heavy_payload():
    """47 drones en 11 faenas, 34 fuera de servicio, cuatro incidentes y cinco tardíos."""
    data = payload()
    reasons = [
        [
            {"code": "insurance_expired", "since": "2026-11-10", "as_of": "cutoff"},
            {"code": "level_overdue", "since": "2026-11-20", "as_of": "cutoff"},
            {"code": "no_permit", "since": None, "as_of": "cutoff"},
        ],
        [{"code": "registration_missing", "since": None, "as_of": "cutoff"}],
        [{"code": "workshop", "since": "2026-11-18", "as_of": "built_on"}],
        [],
    ]
    rows, n = [], 0
    for i, centre in enumerate(data["cost_centres"]):
        for j in range(2 + (i % 6)):
            n += 1
            rs = reasons[(i + j) % 4]
            rows.append(
                {
                    "registration": f"RPA-T{n}",
                    "cost_centre": centre["code"],
                    "operational": not rs,
                    "permit": "in_force" if not rs else None,
                    "reasons": copy.deepcopy(rs),
                }
            )
    data["fleet_status"] = {"rows": rows}
    first = data["incident_log"]["rows"][0]
    other = copy.deepcopy(first)
    other.update(
        title="Incidente ficticio con un título largo " * 4,
        location="Lugar ficticio extenso " * 3,
        aircraft="registered",
        aircraft_registration="RPA-T1",
        aircraft_external=None,
        pilot="not_named",
    )
    data["incident_log"]["rows"] = [first, other, copy.deepcopy(first), other]
    late = data["incident_log"]["late"][0]
    data["incident_log"]["late"] = [
        dict(late, title="Incidente tardío con título largo " * 3) for _ in range(5)
    ]
    return data


class TestThePagination:
    def test_every_block_appears_once_and_none_is_split(self):
        blocks = fleet_blocks(heavy_payload())
        sheets = fleet_sheets(blocks, first_page=7)

        placed = [id(b) for s in sheets for b in s["rows"]]
        assert sorted(placed) == sorted(id(b) for b in blocks)
        assert len(sheets) >= 5
        assert [s["page"] for s in sheets] == list(range(7, 7 + len(sheets)))
        assert all(s["of"] == len(sheets) for s in sheets)

    def test_each_sheet_fits_its_budget(self):
        sheets = fleet_sheets(fleet_blocks(heavy_payload()), first_page=1)

        for index, sheet in enumerate(sheets):
            top = V2_FLEET_FIRST_TOP_PX if index == 0 else V2_CONTINUATION_TOP_PX
            used = top + sum(fleet_unit_px(b) for b in sheet["rows"])
            # Una unidad sola más alta que la hoja no se parte: se admite por sí sola.
            assert used + V2_SAFETY_PX <= FOOTER_TOP_PX or len(sheet["rows"]) == 1

    def test_a_continued_run_repeats_its_title_and_pays_for_it(self):
        sheets = fleet_sheets(fleet_blocks(heavy_payload()), first_page=1)

        continued = [
            run for sheet in sheets[1:] for run in sheet["runs"][:1] if run["continued"]
        ]
        assert continued
        for sheet in sheets[1:]:
            first = sheet["rows"][0]
            if not first.get("head"):
                assert first.get("repeat_head") is True
                assert fleet_unit_px(first) > fleet_unit_px(
                    {**first, "repeat_head": False}
                )

    def test_the_continued_titles_are_drawn(self, reader):
        html = html_of(reader, heavy_payload())

        assert "· continuación" in html
        assert html.count("Flota al corte e incidentes · continuación") >= 3
        # Ninguna faena se repite entre hojas: cada una abre su bloque una sola vez.
        assert html.count('<strong class="rpt2-mono">CC901</strong>') == 1

    def test_a_heavier_unit_costs_more(self):
        light = {"kind": "cc", "pills": [{"reasons": []}] * 3, "head": False}
        heavy = {"kind": "cc", "pills": [{"reasons": []}] * 7, "head": False}
        card = {"kind": "incident", "rows": [], "deadlines": [], "head": False}

        assert fleet_unit_px(heavy) > fleet_unit_px(light)
        assert fleet_unit_px({**light, "head": True}) > fleet_unit_px(light)
        assert fleet_unit_px({**light, "note": True}) > fleet_unit_px(light)
        assert fleet_unit_px(card) > fleet_unit_px(light)
        row = {"kind": "grounded", "reasons": [{}], "head": False}
        assert fleet_unit_px({**row, "reasons": [{}, {}]}) > fleet_unit_px(row)
        assert fleet_unit_px({**row, "head": True}) > fleet_unit_px(row)
