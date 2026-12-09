"""LV-478: el plan de normalización pasa al «Anexo B» del diseño 3 y se retira desde enero de 2027.

Decisión del usuario (2026-12-04). Hasta entonces el diseño 3 imprimía el plan siempre como la
sección 4, en hoja propia a mitad del informe: en enero habría salido una hoja entera con «plan
concluido». Ahora es el último anexo (después del Anexo A, el registro permiso a permiso), las
secciones se renumeran sin él, y `settings.REPORT_PLAN_ANNEX_UNTIL` (último período AAAA-MM que lo
trae) lo retira sin tocar plantillas.

Tres modos, decididos por `meta.period` del payload (nunca por «hoy»):

- **antes de `REPORT_PLAN_ANNEX_FROM` (2026-12)**: el informe de noviembre, ya emitido, se dibuja
  **exactamente como se emitió** (plan como sección 4, numeración 5/6, «Anexo ·»);
- **2026-12**: estructura nueva, con el Anexo B;
- **desde 2027-01**: estructura nueva, sin plan.

Todo es **sólo del diseño 3**. Las fechas de los casos son fijas (`layout3_case`, corte
30-11-2026); el período del payload se cambia a mano para decidir de qué lado del corte cae.
"""

import copy
import hashlib
import json
import re
from pathlib import Path

import pytest
from django.utils import translation

from apps.reporting import checks, compare, layout3_case
from apps.reporting.fleet_sheet import (
    annex_structure,
    fleet_section_number,
    manual_section_number,
    plan_annex_printed,
)
from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _pdf_of
from apps.reporting.test_lv464_fleet_templates import html_of, login, pages, render

SNAPSHOTS = Path(__file__).parent / "snapshots"
NUM = re.compile(r'<span class="rpt-h2-num">([^<]+)</span>')
ANNEX_B = "Anexo B · Plan de normalización de operaciones aéreas"
OLD_PLAN = 'rpt-h2-num">4</span><span class="rpt-h2-text">Plan de normalización'
#: Lo único que el plan trae y ninguna otra hoja dice.
PLAN_ONLY = "Exigibilidad progresiva de la reportabilidad"
PERIODS = ["2026-11", "2026-12", "2027-01"]


def at(data, period):
    """Una copia del payload con otro período: es lo que decide la estructura."""
    data = copy.deepcopy(data)
    data["meta"]["period"] = period
    return data


def with_manual(data):
    data["manual"] = json.loads(
        (SNAPSHOTS / "payload_2026_11_manual.json").read_text("utf-8")
    )["manual"]
    return data


@pytest.fixture
def reader(client, db):
    return login(client)


@pytest.fixture
def proto():
    return layout3_case.prototype_payload()


class TestNovemberIsDrawnExactlyAsItWasIssued:
    """⚠️ El informe de noviembre (diseño 3, revisión 12) ya salió: al reabrirlo no cambia."""

    def test_the_stored_snapshot_is_the_one_of_main(self):
        # La huella del HTML que `origin/main` guarda del informe de noviembre. Si falla, alguien
        # regeneró el snapshot: el informe emitido cambió.
        data = (SNAPSHOTS / "monthly_2026_11_layout3.html").read_bytes()
        digest = hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()[:16]

        assert digest == "97815b762b8f41b5"

    def test_the_prototype_is_a_november_report(self, proto):
        assert proto["meta"]["period"] == "2026-11"
        assert annex_structure(proto) is False

    def test_the_plan_is_still_section_four_in_its_place(self, reader, proto):
        response = render(reader, proto)
        html = response.content.decode()

        assert NUM.findall(html) == ["1", "2", "2", "3", "4", "5", "A"]
        assert OLD_PLAN in html and "Anexo B" not in html
        assert response.context["plan_page"] == 6
        assert [s["page"] for s in response.context["fleet_sheets"]] == [7]
        assert [s["page"] for s in response.context["roster_sheets"]] == [8]
        assert response.context["total_pages"] == 8
        assert "Anexo · Registro permiso a permiso" in html
        assert "Anexo A" not in html
        assert "permiso a permiso, en el anexo." in html

    def test_with_the_manual_it_keeps_section_five_and_the_incidents_the_sixth(
        self, reader, proto
    ):
        html = html_of(reader, with_manual(proto))
        numbers = list(dict.fromkeys(NUM.findall(html)))

        assert numbers == ["1", "2", "3", "4", "5", "6", "A"]
        assert "5.1 REG-016" in html and "4.1 REG-016" not in html
        assert html.index(OLD_PLAN) < html.index("Cumplimiento del Manual")

    def test_the_numbers_are_the_old_ones(self, proto):
        manual = {"missions": {}}

        assert manual_section_number(proto) == 5
        assert fleet_section_number(proto) == 5
        assert fleet_section_number({**proto, "manual": manual}) == 6


class TestTheAnnexIsPrintedUntilTheClosingPeriod:
    def test_december_prints_the_plan_as_the_last_sheet(self, reader, proto):
        response = render(reader, at(proto, "2026-12"))
        html = response.content.decode()

        assert ANNEX_B in html and PLAN_ONLY in html
        assert response.context["plan_page"] == response.context["total_pages"] == 8
        assert "Página 8 de 8" in pages(html)[-1]
        assert ANNEX_B in pages(html)[-1]

    def test_the_plan_is_an_annex_and_no_longer_a_numbered_section(self, reader, proto):
        html = html_of(reader, at(proto, "2026-12"))

        # El Anexo A (registro permiso a permiso) va antes que el B (el plan).
        assert NUM.findall(html) == ["1", "2", "2", "3", "4", "A", "B"]
        assert html.index("Anexo A · Registro") < html.index(ANNEX_B)
        assert OLD_PLAN not in html
        assert "permiso a permiso, en el Anexo A." in html

    def test_january_prints_no_plan_and_the_document_is_one_sheet_shorter(
        self, reader, proto
    ):
        response = render(reader, at(proto, "2027-01"))
        html = response.content.decode()

        assert ANNEX_B not in html and PLAN_ONLY not in html
        assert "Plan de normalización de operaciones aéreas" not in html
        assert response.context["plan_page"] is None
        assert response.context["total_pages"] == 7
        assert NUM.findall(html) == ["1", "2", "2", "3", "4", "A"]
        assert len(pages(html)) == 7
        for number in range(1, 8):
            assert f"Página {number} de 7" in html

    @pytest.mark.parametrize(
        ("period", "structure", "printed"),
        [
            ("2026-08", False, False),
            ("2026-11", False, False),
            ("2026-12", True, True),
            ("2027-01", True, False),
            ("2027-12", True, False),
            (None, False, False),  # sin período no se juzga: la estructura de siempre
        ],
    )
    def test_the_modes_are_the_period_of_the_payload(
        self, proto, period, structure, printed
    ):
        data = copy.deepcopy(proto)
        data["meta"].pop("period", None)
        if period:
            data["meta"]["period"] = period

        assert annex_structure(data) is structure
        assert plan_annex_printed(data) is printed

    def test_the_cut_is_a_setting_and_can_be_moved_to_bring_the_plan_back(
        self, reader, proto, settings
    ):
        settings.REPORT_PLAN_ANNEX_UNTIL = "2027-03"
        html = html_of(reader, at(proto, "2027-01"))

        assert ANNEX_B in html
        assert NUM.findall(html)[-2:] == ["A", "B"]

    def test_the_start_is_a_setting_too(self, reader, proto, settings):
        settings.REPORT_PLAN_ANNEX_FROM = "2026-11"

        assert NUM.findall(html_of(reader, proto))[-2:] == ["A", "B"]


@pytest.mark.parametrize("variant", ["proto", "heavy"])
@pytest.mark.parametrize("period", PERIODS)
def test_the_footers_count_the_sheets_in_the_three_modes(reader, variant, period):
    data = (
        layout3_case.prototype_payload()
        if variant == "proto"
        else layout3_case.heavy_payload()
    )
    response = render(reader, at(data, period))
    html = response.content.decode()
    total = response.context["total_pages"]
    ctx = response.context

    expected = (
        1
        + 1
        + len(ctx["hab_sheets"])
        + len(ctx["permit_sheets"])
        + len(ctx["manual_sheets"])
        + len(ctx["fleet_sheets"])
        + len(ctx["roster_sheets"])
        + (0 if period == "2027-01" else 1)  # la hoja del plan (sección 4 o Anexo B)
    )
    assert total == expected == len(pages(html))
    for number in range(1, total + 1):
        assert f"Página {number} de {total}" in html


class TestTheNumberingOfTheOtherSections:
    @pytest.mark.parametrize("period", ["2026-12", "2027-01"])
    def test_with_the_manual_it_is_the_fourth_and_the_incidents_the_fifth(
        self, reader, proto, period
    ):
        html = html_of(reader, with_manual(at(proto, period)))
        numbers = list(
            dict.fromkeys(NUM.findall(html))
        )  # una hoja que continúa repite su número

        assert [n for n in numbers if n.isdigit()] == ["1", "2", "3", "4", "5"]
        assert "4.1 REG-016" in html and "5.1 REG-016" not in html
        assert numbers[-1] == ("B" if period == "2026-12" else "A")

    def test_the_numbers_come_from_one_place(self, proto):
        manual = {"missions": {}}
        v3 = at(proto, "2026-12")
        v2 = {"meta": {"layout": 2, "period": "2026-12"}}

        assert (manual_section_number(v3), manual_section_number(v2)) == (4, 5)
        assert fleet_section_number(v3) == 4
        assert fleet_section_number({**v3, "manual": manual}) == 5
        assert fleet_section_number(v2) == 5
        assert fleet_section_number({**v2, "manual": manual}) == 6

    @pytest.mark.parametrize("period", PERIODS)
    def test_every_section_mentioned_in_the_text_exists(self, reader, proto, period):
        html = html_of(reader, at(proto, period))
        numbers = set(NUM.findall(html))
        mentioned = set(re.findall(r"sección (\d)", " ".join(pages(html))))

        assert mentioned and mentioned <= numbers


class TestTheFrozenDesignsKeepTheirPlan:
    """⚠️ Sólo `meta.layout == 3`: un informe de diseño 2 (o 1) de enero de 2027, o uno de
    diciembre, sigue dibujando el plan como la sección 4, en el mismo sitio de siempre."""

    @pytest.mark.parametrize("period", ["2026-12", "2027-01"])
    def test_a_layout_two_payload_still_draws_the_plan_section(self, reader, period):
        data = json.loads((SNAPSHOTS / "payload_2026_11_fleet.json").read_text("utf-8"))
        data["meta"]["period"] = period
        response = render(reader, data)
        html = response.content.decode()

        assert "Plan de normalización de operaciones aéreas" in html
        assert "Anexo B" not in html
        assert annex_structure(data) is False and plan_annex_printed(data) is False
        assert response.context["annex_structure"] is False


class TestTheNewStructureHasItsOwnSnapshot:
    """El informe de 2026-12 (ficticio) con el Anexo B, congelado. Se regenera a propósito:

    $env:UPDATE_SNAPSHOTS = "1"; uv run pytest apps/reporting/test_lv478_plan_annex.py -k Snapshot
    """

    def test_the_december_report_does_not_change(self, client, db, monkeypatch):
        from apps.core.testing import pin_now
        from apps.reporting.test_lv464_fleet_templates import NOW
        from apps.reporting.test_snapshot_monthly import _check

        pin_now(monkeypatch, NOW)
        login(client)  # después de fijar el reloj: la sesión nace en la fecha fijada

        response = render(
            client,
            at(layout3_case.prototype_payload(), "2026-12"),
            findings=[],
            period_note="Nota ficticia del periodo para la prueba.",
        )

        _check("monthly_2026_12_layout3_annex", response.content.decode())


class TestTheWarningsAndTheComparisonAreCoherentInTheThreeModes:
    def test_a_missing_plan_complains_about_nothing(self, proto):
        found = {p: checks.pre_issue_warnings(at(proto, p), None) for p in PERIODS}

        assert found["2027-01"] == found["2026-12"] == found["2026-11"]
        assert not [w for w in found["2027-01"] if re.search(r"plan|normaliz", w, re.I)]

    def test_the_manual_warning_cites_the_section_of_its_structure(self, proto):
        manual = with_manual({})["manual"]
        new = {**at(proto, "2026-12"), "manual": manual}
        old = {**at(proto, "2026-11"), "manual": manual}
        with translation.override("en"):
            found_new = " ".join(checks.manual_warnings(new))
            found_old = " ".join(checks.manual_warnings(old))

        assert "Section 4 has" in found_new and "Section 5 has" not in found_new
        assert "Section 5 has" in found_old and "Section 4 has" not in found_old

    def test_the_comparison_label_cites_the_section_of_the_report(self, db):
        from apps.reporting.models import ReportRun
        from apps.reporting.test_lv464_fleet_templates import PERIOD

        def run(revision, period, note):
            data = {"meta": {"layout": 3, "period": period}, "cost_centres": []}
            return ReportRun.objects.create(
                period=PERIOD,
                revision=revision,
                generated_by="t",
                payload=data,
                manual_note=note,
            )

        for revision, (period, number) in enumerate(
            (("2026-12", "4"), ("2026-11", "5"))
        ):
            before, after = (
                run(revision * 10, period, ""),
                run(revision * 10 + 1, period, "x"),
            )
            with translation.override("en"):
                labels = [b["label"] for b in compare.compare_narrative(before, after)]

            assert f"Note on the Manual (section {number})" in labels, period

    def test_a_v3_to_v3_comparison_across_the_cut_still_compares_the_figures(
        self, proto
    ):
        december, january = at(proto, "2026-12"), at(proto, "2027-01")

        rows = compare.compare_kpis(december, january)

        assert rows and not compare.layout_change(december, january)
        assert not [r for r in rows if r["changed"]]  # sólo cambió el período


@pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome para imprimir")
class TestNoSheetOverflowsInEdge:
    """Medido en el navegador, con el caso real (12 faenas, 13 drones) y el pesado."""

    @pytest.mark.parametrize("variant", ["proto", "heavy", "manual"])
    @pytest.mark.parametrize("period", PERIODS)
    def test_every_sheet_stays_above_the_footer(
        self, reader, tmp_path, variant, period
    ):
        from apps.reporting.test_lv475_legibility import small_text

        data = (
            layout3_case.heavy_payload()
            if variant == "heavy"
            else layout3_case.prototype_payload()
        )
        if variant == "manual":
            # La hoja del Manual y su pie propio, que cita «Anexo B del Manual».
            data = with_manual(data)
        response = render(reader, at(data, period))
        small, sheets, broken = small_text(response.content.decode(), tmp_path)
        print(
            f"\nMEDIDO {variant} {period}:", [(p["page"], p["slack"]) for p in sheets]
        )

        assert len(sheets) == response.context["total_pages"]
        assert not small and not broken
        assert all(p["bodyH"] <= 0 for p in sheets), sheets
        assert all(p["slack"] > 20 for p in sheets[1:]), sheets
        assert not any(p["wide"] for p in sheets), sheets

    @pytest.mark.parametrize("period", PERIODS)
    def test_the_printed_pdf_has_the_pages_the_footers_say(
        self, reader, tmp_path, period
    ):
        pytest.importorskip("pypdf")
        from pypdf import PdfReader

        response = render(reader, at(layout3_case.prototype_payload(), period))
        pdf = PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))
        total = response.context["total_pages"]
        last = " ".join(pdf.pages[-1].extract_text().split())

        assert len(pdf.pages) == total
        assert f"Página {total} de {total}" in last
        assert (ANNEX_B in last) is (period == "2026-12")
        expected = {
            "2026-11": "Anexo · Registro permiso a permiso",
            "2026-12": ANNEX_B,
            "2027-01": "Anexo A · Registro permiso a permiso",
        }[period]
        assert expected in last
