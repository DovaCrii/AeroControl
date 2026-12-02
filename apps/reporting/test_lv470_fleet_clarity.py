"""LV-470: «puede operar» se dice igual en la sección 3, la 5.1 y el resumen.

El pedido de jefatura: «debe ser más claro los CC que están con los permisos y los
equipos: la cantidad que tienen y con cuáles están operando». La 3 decía «✕ 1 de 3» y la
5.1 «✕ 2 de 3 drones operativos · 2 con permiso vigente»: dos cuentas con rótulos
parecidos que se leían como contradicción.

Una sola definición, la que acá se protege:

- **operativo** = seguro JAC al día, fuera de servicio técnico y sin daño;
- **puede operar** = operativo Y nombrado en un permiso vigente de su Centro de Costo.

Datos ficticios. `CC901` es el centro con tres drones (uno puede operar, uno es operativo
sin permiso que lo nombre y uno no es operativo por seguro vencido); `CC902` no tiene
drones; `CC903` tiene todos operando.
"""

# ruff: noqa: F811

import re

from apps.reporting import invariants
from apps.reporting.fleet_sheet import (
    can_operate_row,
    drone_pill_parts,
    fleet_blocks,
    fleet_summary,
)
from apps.reporting.test_lv464_fleet_templates import (
    fleet_page,
    html_of,
    page_with,
    payload as base_payload,
    reader,  # noqa: F401  (fixture)
)

ROWS = [
    ("RPA-T1", "CC901", "in_force", []),
    ("RPA-T2", "CC901", None, []),
    (
        "RPA-T3",
        "CC901",
        "in_force",
        [{"code": "insurance_expired", "since": "2026-11-10", "as_of": "cutoff"}],
    ),
    ("RPA-T5", "CC903", "in_force", []),
    ("RPA-T6", "CC903", "in_force", []),
]


def fleet_payload():
    data = base_payload()
    data["fleet_status"]["rows"] = [
        {
            "registration": reg,
            "cost_centre": cc,
            "operational": not reasons,
            "permit": permit,
            "reasons": reasons,
        }
        for reg, cc, permit, reasons in ROWS
    ]
    for row in data["cost_centres"]:
        counts = {"CC901": (3, 1, 0), "CC903": (2, 2, 0)}.get(row["code"], (0, 0, 0))
        row.update(
            fleet_total=counts[0],
            fleet_covered=counts[1],
            fleet_covered_pending=counts[2],
            fleet_uncovered=[],
        )
    kpis = data["kpis"]
    kpis["aircraft_total"]["value"] = 5
    kpis["aircraft_not_operational"]["value"] = 1
    kpis["aircraft_without_permit"]["value"] = 1
    return data


def units(data):
    return {b["code"]: b for b in fleet_blocks(data) if b["kind"] == "cc"}


def codes(data):
    return {code for code, _detail in invariants.violations(data)}


def test_the_fixture_is_coherent():
    assert "I13" not in codes(fleet_payload())
    assert invariants.violations(fleet_payload()) == []


# -- La definición única ---------------------------------------------------------


class TestOneDefinition:
    def test_can_operate_needs_operational_and_a_permit_naming_it(self):
        assert can_operate_row({"reasons": [], "permit": "in_force"})
        assert not can_operate_row({"reasons": [], "permit": None})
        assert not can_operate_row({"reasons": [], "permit": "pending"})
        assert not can_operate_row(
            {"reasons": [{"code": "workshop"}], "permit": "in_force"}
        )

    def test_the_pill_says_the_final_state(self):
        def parts(**row):
            return drone_pill_parts({"registration": "RPA-T1", **row})

        ok = parts(reasons=[], permit="in_force")
        assert (ok["symbol"], ok["tone"], ok["word"]) == (
            "●",
            "nominal",
            "puede operar",
        )
        none = parts(reasons=[], permit=None)
        assert (none["symbol"], none["tone"], none["word"]) == (
            "▲",
            "warning",
            "operativo, sin permiso vigente que lo nombre",
        )
        pending = parts(reasons=[], permit="pending")
        assert pending["word"] == (
            "operativo, sin permiso vigente que lo nombre (en trámite)"
        )
        for code, word in (
            ("insurance_expired", "no operativo: seguro vencido"),
            ("workshop", "no operativo: en servicio técnico"),
            ("airframe_damaged", "no operativo: dañado"),
        ):
            down = parts(reasons=[{"code": code}], permit="in_force")
            assert (down["symbol"], down["tone"], down["word"]) == (
                "✕",
                "critical",
                word,
            )

    def test_the_borrowed_equipment_pill_stays(self):
        parts = drone_pill_parts({"registration": None, "external": True})

        assert parts["word"] == "prestado · no inscrito"
        assert parts["symbol"] == "○"


# -- Sección 3 -------------------------------------------------------------------


class TestSectionThree:
    def test_the_column_is_called_pueden_operar_with_n_spelled_out(self, reader):
        html = html_of(reader, fleet_payload())
        page = page_with(html, "Cobertura por Centro de Costo")

        assert "Pueden operar" in page
        assert "Operativos con permiso" not in page
        assert "✕ 1 de 3 drones" in page
        assert "2 de 2 drones" in page
        assert "✕ 2 de 2 drones" not in page

    def test_a_site_without_drones_says_so(self, reader):
        data = fleet_payload()
        row = next(r for r in data["cost_centres"] if r["code"] == "CC902")
        assert row["fleet_total"] == 0

        cell = re.search(
            r'rpt2-cc-code">CC902</div>(.*?)rpt2-cc-code', html_of(reader, data), re.S
        )

        assert "Sin drones" in cell.group(1)

    def test_a_single_drone_is_singular(self, reader):
        data = fleet_payload()
        row = next(r for r in data["cost_centres"] if r["code"] == "CC902")
        row.update(fleet_total=1, fleet_covered=1)

        cell = re.search(
            r'rpt2-cc-code">CC902</div>(.*?)rpt2-cc-code', html_of(reader, data), re.S
        )

        assert "1 de 1 dron<" in cell.group(1)
        assert "1 de 1 drones" not in cell.group(1)

    def test_the_grid_keeps_its_fixed_width_budget(self):
        from pathlib import Path

        css = (
            Path(__file__).resolve().parents[2] / "static/css/report-a4-v2.css"
        ).read_text("utf-8")
        widths = re.search(
            r"\.rpt2-cov-fleet \{ grid-template-columns: ([^;]+);", css
        ).group(1)
        parts = widths.split()
        fixed = sum(int(w[:-2]) for w in parts if w.endswith("px"))

        assert len(parts) == 8 and fixed < 540
        # La columna nueva es la de «k de n drones» y cabe «✕ 1 de 3 drones».
        assert int(parts[6][:-2]) >= 100


# -- Sección 5.1 -----------------------------------------------------------------


class TestSectionFiveOne:
    def test_the_header_says_drones_and_how_many_can_operate(self, reader):
        page = fleet_page(html_of(reader, fleet_payload()))

        assert "✕ 3 drones · 1 puede operar" in page
        assert "● 2 drones · 2 pueden operar" in page
        assert "operativos ·" not in page
        assert "con permiso vigente" not in page

    def test_each_pill_shows_the_final_state(self, reader):
        page = fleet_page(html_of(reader, fleet_payload()))

        assert "● RPA-T1 puede operar" in page
        assert "▲ RPA-T2 operativo, sin permiso vigente que lo nombre" in page
        assert "✕ RPA-T3 no operativo: seguro vencido" in page
        assert "○ Equipo externo prestado · no inscrito" in page

    def test_the_fixed_definition_and_the_legend(self, reader):
        page = fleet_page(html_of(reader, fleet_payload()))

        assert (
            "Un dron puede operar si está operativo (seguro vigente, fuera de "
            "servicio técnico y sin daño) y está nombrado en un permiso vigente de "
            "su Centro de Costo." in page
        )
        assert (
            "● puede operar · ▲ operativo, sin permiso vigente que lo nombre · "
            "✕ no operativo (seguro vencido, en servicio técnico o dañado) · "
            "○ equipo externo prestado, no inscrito." in page
        )

    def test_sites_with_drones_that_cannot_operate_come_first(self):
        data = fleet_payload()
        order = [u["code"] for u in units(data).values()]
        assert order == ["CC901", "CC903"]

        for row in data["fleet_status"]["rows"]:
            if row["cost_centre"] == "CC901":
                row.update(operational=True, permit="in_force", reasons=[])
        for row in data["fleet_status"]["rows"]:
            if row["registration"] == "RPA-T6":
                row["permit"] = None

        assert [u["code"] for u in units(data).values()] == ["CC903", "CC901"]

    def test_inside_a_site_the_drones_that_cannot_operate_come_first(self):
        pills = units(fleet_payload())["CC901"]["pills"]
        regs = [p["registration"] for p in pills if not p.get("external")]

        assert regs == ["RPA-T3", "RPA-T2", "RPA-T1"]

    def test_the_not_operational_table_does_not_change(self, reader):
        page = fleet_page(html_of(reader, fleet_payload()))

        assert "5.2 Equipos no operativos al corte" in page
        assert "RPA-T3 CC901 ✕ Seguro vencido 10-11-2026" in page
        # Un operativo sin permiso no es un equipo no operativo.
        assert not re.search(r"RPA-T2 CC901 ✕", page)


# -- Resumen de la página 2 ----------------------------------------------------------


class TestSummary:
    def test_the_staff_row_counts_who_can_operate(self, reader):
        page = page_with(html_of(reader, fleet_payload()), "Resumen ejecutivo")

        assert (
            "Drones que pueden operar 3 de 5 1 no operativo · 1 operativo sin "
            "permiso vigente" in page
        )
        assert "Drones operativos al corte" not in page
        # El veredicto se mantiene.
        assert "✕ 1 de 5 drones no operativos al corte" in page

    def test_the_summary_figures(self):
        summary = fleet_summary(fleet_payload())

        assert summary["total"] == 5
        assert summary["can_operate"] == 3
        assert summary["operational_no_permit"] == 1
        assert summary["not_operational"] == 1


# -- Coherencia entre las tres cuentas --------------------------------------------------


class TestThreeCountsAgree:
    def test_the_sum_of_the_sites_is_the_summary_figure(self):
        data = fleet_payload()

        by_site = sum(r["fleet_covered"] for r in data["cost_centres"])
        by_unit = sum(u["can_operate"] for u in units(data).values())

        assert by_site == by_unit == fleet_summary(data)["can_operate"] == 3

    def test_i13_catches_a_site_that_disagrees(self):
        data = fleet_payload()
        next(r for r in data["cost_centres"] if r["code"] == "CC903")[
            "fleet_covered"
        ] = 1

        assert "I13" in codes(data)

    def test_i13_ignores_payloads_without_the_keys(self):
        data = fleet_payload()
        for row in data["fleet_status"]["rows"]:
            row.pop("permit")
        assert "I13" not in codes(data)

        frozen = fleet_payload()
        frozen.pop("fleet_status")
        assert "I13" not in codes(frozen)

    def test_the_i13_message_reads_in_plain_words(self):
        data = fleet_payload()
        data["cost_centres"][0]["fleet_covered"] = 3
        data["cost_centres"][0]["fleet_total"] = 3

        text = " ".join(invariants.check(data))

        assert "I13" in codes(data)
        assert "pueden operar no cuadran" in text or "can operate" in text


def test_an_empty_fleet_has_no_i13():
    data = fleet_payload()
    data["fleet_status"]["rows"] = []
    data["kpis"]["aircraft_total"]["value"] = 0
    data["kpis"]["aircraft_not_operational"]["value"] = 0

    assert "I13" not in codes(data)
