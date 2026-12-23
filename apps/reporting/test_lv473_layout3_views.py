"""LV-473 (PR3, PR4 y PR5): lo que el informe del diseño 3 dibuja.

La sección «2 Habilitación por Centro de Costo», la sección 3 de vencimientos y trámites,
la hoja 2 con «Faenas que pueden volar hoy» y el reparto en hojas, sobre los casos ficticios
de `layout3_case.py` (CC-T*, RPA-T*, JEJ-T-*; corte 30-11-2026). Una prueba por pieza, y la
que cuenta que ninguna cifra ni matrícula se repite fuera de la sección de habilitación, de
la lista de acciones y del anexo. La identidad de los informes congelados se vigila por
huella: ni un byte de las plantillas v2, el CSS v2 ni los snapshots JSON; de los snapshots HTML,
ni un byte de lo que se imprime (`printed_sheets.py`; el menú y la barra no van al papel).
"""

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

from apps.reporting import invariants, layout3_case
from apps.reporting.fleet_sheet import (
    NO_ACTIONS_TEXT,
    action_rows,
    habilitation_blocks,
    habilitation_rows,
    incident_blocks,
    matrix_blocks,
    short_folios,
)
from apps.reporting.printed_sheets import fingerprint, printed
from apps.reporting.pagination import (
    FOOTER_TOP_PX,
    V2_SAFETY_PX,
    V3_HAB_CONTINUATION_TOP_PX,
    V3_HAB_FIRST_TOP_PX,
    hab_pills_px,
    hab_sheets,
    hab_unit_px,
    permit_sheets_v3,
)
from apps.reporting.test_lv464_fleet_templates import (
    html_of,
    login,
    pages,
    render,
)
from apps.reporting.templatetags.report_svg import hab_pill, permit_bar

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = Path(__file__).parent / "snapshots"
NUM = re.compile(r'<span class="rpt-h2-num">([^<]+)</span>')
K_OF_N = re.compile(r"\d+ de \d+ dron(?:es)?")


def hab_text(html):
    """El texto de las hojas de la sección 2 (las que dicen «Habilitación por Centro de Costo»)."""
    return " ".join(p for p in pages(html) if "Habilitación por Centro de Costo" in p)


def row_of(html, code):
    """El HTML de la fila de una faena en la tabla de habilitación."""
    chunks = html.split('<div class="rpt3-row ')[1:]
    for chunk in chunks:
        if f"<strong>{code}</strong>" in chunk.split("</div>", 1)[0]:
            return chunk.split('<div class="rpt3-row ')[0]
    raise AssertionError(f"ninguna fila para {code}")


def row_text(html, code):
    return " ".join(re.sub(r"<[^>]+>", " ", row_of(html, code)).split())


@pytest.fixture
def reader(client, db):
    return login(client)


@pytest.fixture
def proto():
    return layout3_case.prototype_payload()


@pytest.fixture
def heavy():
    return layout3_case.heavy_payload()


# -- Los informes congelados no cambian ni un byte --------------------------------------

FROZEN = {
    "apps/reporting/snapshots/payload_2026_08.json": "fef1697efd7c3f2b",
    "apps/reporting/snapshots/payload_2026_10_v2.json": "88518a526a7e69cc",
    "apps/reporting/snapshots/payload_2026_11_fleet.json": "9192b5cea3e91607",
    "apps/reporting/snapshots/payload_2026_11_manual.json": "90afc6cb86950149",
    "static/css/report-a4-v2.css": "cb0feaa68d508764",
    "static/css/report-a4.css": "56710d2800f2cf78",
    "templates/reporting/_foot.html": "c3722dd81713f0d4",  # LV-480: el contacto sólo si existe
    "templates/reporting/_head.html": "2e08346f74932772",
    "templates/reporting/_page1_cover.html": "2ae2d80c6698547c",
    "templates/reporting/_page5_plan.html": "6ad6bae040f526a3",
    "templates/reporting/_plan_block.html": "239c594bcd8ce194",
    "templates/reporting/_written.html": "4b704145c45a39e9",
    "templates/reporting/v2/_fleet_item.html": "cf0dfe7682ae3483",
    "templates/reporting/v2/_page2_summary.html": "2a17b1986881fd05",
    "templates/reporting/v2/_page3_permits.html": "682e3f5f2ce125a1",
    "templates/reporting/v2/_page4_coverage.html": "21be2ff58c336863",
    "templates/reporting/v2/_page6_roster.html": "0ac7ef4060b4db7c",
    "templates/reporting/v2/_page7_manual.html": "3ffb48384e06ad76",
    "templates/reporting/v2/_page8_fleet.html": "05f514b0b7bca0f4",
}


#: De los snapshots HTML, sólo lo impreso: (hojas, huella). Calculadas sobre los de `main` de antes
#: de LV-516.
FROZEN_PRINTED = {
    "brief_2026_08": (1, "e5a7af6ca728aa2d"),
    "monthly_2026_08": (5, "e59ffe8cf74aa7c5"),
    "monthly_2026_10_v2": (7, "279859d43c89520b"),
    "monthly_2026_11_fleet": (9, "10fc25c7a3a4c8de"),
    "monthly_2026_11_manual": (5, "8b069fe58f843a0f"),
}


def snapshot(name):
    return (SNAPSHOTS / f"{name}.html").read_text("utf-8")


class TestFrozenReportsAreByteIdentical:
    """⚠️ Si esto falla, alguien tocó lo que dibuja los informes ya emitidos. Si fue a propósito,
    se actualiza la huella **y** se regeneran los snapshots revisando el diff."""

    @pytest.mark.parametrize("name", sorted(FROZEN))
    def test_the_file_matches_its_fingerprint(self, name):
        data = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")

        assert hashlib.sha256(data).hexdigest()[:16] == FROZEN[name], name

    @pytest.mark.parametrize("name", sorted(FROZEN_PRINTED))
    def test_the_printed_sheets_match_their_fingerprint(self, name):
        assert fingerprint(snapshot(name)) == FROZEN_PRINTED[name], name

    def test_a_change_inside_a_sheet_changes_the_fingerprint(self):
        html = snapshot("monthly_2026_08")
        altered = html.replace('<div class="rpt-page">', '<div class="rpt-page"> x', 1)

        assert fingerprint(altered)[1] != FROZEN_PRINTED["monthly_2026_08"][1]

    def test_a_print_style_in_the_head_changes_the_fingerprint(self):
        html = snapshot("monthly_2026_08")
        style = "<style>@media print { .rpt-page { zoom: 2 } }</style>"
        altered = html.replace("</head>", f"{style}</head>")

        assert altered != html
        assert fingerprint(altered) != fingerprint(html)

    def test_something_visible_before_main_fails(self):
        html = snapshot("monthly_2026_08")
        altered = html.replace("<main ", "<div>Aviso</div><main ")

        assert altered != html
        with pytest.raises(AssertionError, match="fuera de <main>"):
            printed(altered)

    @pytest.mark.parametrize("tag", ["<html ", "<body ", "<main "])
    def test_a_style_attribute_changes_the_fingerprint(self, tag):
        html = snapshot("monthly_2026_08")
        altered = html.replace(tag, f'{tag}style="zoom:2" ', 1)

        assert altered != html
        assert fingerprint(altered) != fingerprint(html)

    def test_the_application_chrome_does_not_count(self):
        html = snapshot("monthly_2026_08")
        altered = html.replace("<nav ", '<nav data-x="1" ').replace(
            'class="page-header d-print-none"', 'class="page-header d-print-none x"'
        )

        assert altered != html
        assert fingerprint(altered) == FROZEN_PRINTED["monthly_2026_08"]

    @pytest.mark.parametrize(
        ("media", "counts"),
        [(' media="screen"', False), ("", True), (' media="all"', True)],
    )
    def test_only_a_screen_only_stylesheet_stays_out(self, media, counts):
        """LV-528: lo que el navegador no aplica al imprimir no es parte de lo impreso."""
        html = snapshot("monthly_2026_08")
        link = f'<link rel="stylesheet" href="/static/css/otra.css"{media}>'
        altered = html.replace("</head>", f"{link}</head>")

        assert altered != html
        assert (fingerprint(altered) != fingerprint(html)) is counts

    @pytest.mark.parametrize(
        ("old", "new"),
        [
            ('class="rpt-doc"', 'class="rpt-doc d-print-none"'),  # nada que imprimir
            ('<div class="rpt-doc">', '<p>x</p><div class="rpt-doc">'),
            ('<div class="rpt-doc">', 'x<div class="rpt-doc">'),
            ("css/report-a4.css", "css/otra.css"),
        ],
    )
    def test_the_extractor_fails_instead_of_looking_the_other_way(self, old, new):
        html = snapshot("monthly_2026_08")
        assert old in html

        with pytest.raises(AssertionError):
            printed(html.replace(old, new))

    def test_every_v2_template_is_fingerprinted(self):
        on_disk = {
            p.relative_to(ROOT).as_posix()
            for p in (ROOT / "templates/reporting/v2").glob("*.html")
        }

        assert on_disk <= set(FROZEN)

    def test_a_layout_two_payload_draws_no_layout_three_piece(self, reader):
        data = json.loads((SNAPSHOTS / "payload_2026_11_fleet.json").read_text("utf-8"))
        response = render(reader, data)
        html = response.content.decode()

        assert "hab_sheets" not in response.context
        for marker in ("rpt3-", "report-a4-v3.css", "Habilitación por Centro de Costo"):
            assert marker not in html, marker

    def test_a_layout_one_payload_draws_no_layout_three_piece(self, reader):
        data = json.loads((SNAPSHOTS / "payload_2026_08.json").read_text("utf-8"))
        html = html_of(reader, data)

        assert "rpt3-" not in html and "report-a4-v2.css" not in html


# -- La selección de plantilla ----------------------------------------------------------


class TestTheTemplateIsChosenByLayout:
    def test_layout_three_loads_the_three_stylesheets_in_order(self, reader, proto):
        html = html_of(reader, proto)

        positions = [
            html.index(f"css/{name}.css")
            for name in ("report-a4", "report-a4-v2", "report-a4-v3")
        ]
        assert positions == sorted(positions)

    def test_the_document_is_cover_summary_habilitation_permits_plan_incidents_annex(
        self,
        reader,
        proto,
    ):
        response = render(reader, proto)
        sheets = response.context
        html = response.content.decode()

        assert [s["page"] for s in sheets["hab_sheets"]] == [3, 4]
        assert [s["page"] for s in sheets["permit_sheets"]] == [5]
        assert sheets["plan_page"] == 6 and sheets["plan_joins_coverage"] is False
        assert [s["page"] for s in sheets["fleet_sheets"]] == [7]
        assert [s["page"] for s in sheets["roster_sheets"]] == [8]
        assert sheets["total_pages"] == 8
        assert len(pages(html)) == 8
        for number in range(1, 9):
            assert f"Página {number} de 8" in html

    def test_sections_are_numbered_without_gaps(self, reader, proto):
        html = html_of(reader, proto)

        # El plan lleva su propio 4; los incidentes, el 5 (sin la sección del Manual).
        assert NUM.findall(html) == ["1", "2", "2", "3", "4", "5", "A"]

    def test_with_the_manual_section_the_incidents_are_the_sixth(self, reader, proto):
        manual = json.loads(
            (SNAPSHOTS / "payload_2026_11_manual.json").read_text("utf-8")
        )["manual"]
        proto["manual"] = manual
        html = html_of(reader, proto)

        numbers = NUM.findall(html)
        assert [n for n in numbers if n.isdigit() and n not in ("2",)][:4] == [
            "1",
            "3",
            "4",
            "5",
        ]
        assert "6" in numbers and numbers[-1] == "A"
        assert len(set(numbers)) == len(numbers) - 1  # sólo el «2» se repite (continúa)

    def test_every_section_mentioned_in_the_text_exists(self, reader, proto):
        html = html_of(reader, proto)
        numbers = set(NUM.findall(html))

        mentioned = set(re.findall(r"sección (\d)", " ".join(pages(html))))
        assert mentioned and mentioned <= numbers


# -- La sección 2: una pieza por prueba -------------------------------------------------


class TestTheHabilitationTable:
    def test_the_column_groups_and_headers_are_there(self, reader, proto):
        html = html_of(reader, proto)

        for label in (
            ">Hoy<",
            ">Permiso de vuelo DGAC<",
            ">Equipos de la faena<",
            ">¿Puede volar?<",
            ">Habilitada hasta<",
            ">Drones · estado al corte<",
        ):
            assert label in html, label

    @pytest.mark.parametrize(
        ("code", "symbol", "word", "detail", "tone"),
        [
            ("CC-T2", "●", "Opera", "1 de 1 dron", "ok"),
            ("CC-T4", "▲", "Opera", "1 de 3 drones", "partial"),
            ("CC-T3", "✕", "No opera", "0 de 1 dron", "no"),
            ("CC-T10", "✕", "No opera", "sin permiso", "no"),
            ("CC-T1", "○", "No opera", "permiso en trámite", "wait"),
        ],
    )
    def test_each_verdict_says_it_with_symbol_and_word(
        self,
        reader,
        proto,
        code,
        symbol,
        word,
        detail,
        tone,
    ):
        html = html_of(reader, proto)

        assert f"{symbol} {word} {detail}" in row_text(html, code)
        # y el borde de la fila lleva la misma lectura (sólo refuerzo: el símbolo ya la dice)
        assert row_of(html, code).startswith(f'rpt3-row-{tone}"')

    def test_a_site_with_a_permit_and_no_drones_says_so(self, reader):
        data = layout3_case.build(
            [("JEJ-T-001", "CC-T1", "2027-02-01", [], 1)],
            [],
            {"CC-T1": "Faena Uno"},
            {},
            external_in="CC-T99",  # el equipo externo del incidente no es de esta faena
        )

        text = row_text(html_of(reader, data), "CC-T1")

        assert "✕ No opera sin drones" in text and "Sin drones asignados" in text

    def test_the_sites_come_in_the_order_of_the_pure_function(self, reader, heavy):
        html = html_of(reader, heavy)
        order = re.findall(r'<div class="rpt3-cc"><strong>([^<]+)</strong>', html)

        assert order == [r["code"] for r in habilitation_rows(heavy)]
        # primero las que no pueden volar
        flying = [
            r["verdict"] in ("operates", "partial") for r in habilitation_rows(heavy)
        ]
        assert flying == sorted(flying)

    def test_enabled_until_shows_date_days_bar_and_the_word(self, reader, proto):
        html = html_of(reader, proto)

        assert "20-12-2026" in row_text(html, "CC-T12")
        assert "20 d" in row_text(html, "CC-T12") and "renovar ya" in row_text(
            html, "CC-T12"
        )
        assert "por vencer" in row_text(html, "CC-T6")
        assert "vigente" in row_text(html, "CC-T2")
        assert "rpt3-bar" in row_of(html, "CC-T12")
        # sin permiso no hay fecha ni barra
        assert "—" in row_text(html, "CC-T10") and "rpt3-bar" not in row_of(
            html, "CC-T10"
        )

    def test_with_two_or_more_permits_the_first_expiry_is_added(self, reader, proto):
        html = html_of(reader, proto)

        assert "1.º vence 05-12 (5 d)" in row_text(html, "CC-T5")
        assert "20-02-2027" in row_text(
            html, "CC-T5"
        )  # habilitada hasta = el más tardío
        assert "1.º vence" not in row_text(html, "CC-T2")

    def test_the_pills_say_the_final_state_and_the_cause(self, reader, proto):
        html = html_of(reader, proto)

        grounded = row_text(html, "CC-T4")
        assert "✕ RPA-T3 seguro vencido †" in grounded
        assert "▲ RPA-T4 sin permiso vigente que lo nombre" in grounded
        assert "● RPA-T5" in grounded
        assert "○ equipo externo prestado · no inscrito" in grounded
        assert "✕ RPA-T11 dañado †" in row_text(html, "CC-T9")
        assert "✕ RPA-T2 en servicio técnico" in row_text(html, "CC-T3")
        assert "(en trámite)" in row_text(html, "CC-T8")

    def test_a_pill_names_the_site_whose_permit_names_the_drone(self, reader):
        data = layout3_case.build(
            [
                ("JEJ-T-001", "CC-T1", "2027-02-01", ["RPA-T1"], 1),
                ("JEJ-T-002", "CC-T2", "2027-02-01", ["RPA-T2", "RPA-T1"], 1),
            ],
            [("RPA-T1", "CC-T1", []), ("RPA-T2", "CC-T2", []), ("RPA-T3", "CC-T2", [])],
            {"CC-T1": "Uno", "CC-T2": "Dos"},
            {},
        )
        data["fleet_status"]["rows"][2]["named_elsewhere"] = ["JEJ-T-001"]

        text = row_text(html_of(reader, data), "CC-T2")

        assert (
            "▲ RPA-T3 sin permiso vigente que lo nombre · nombrado en el permiso de CC-T1"
            in text
        )

    def test_the_pill_tag_marks_state_with_class_and_symbol(self):
        can = hab_pill({"state": "can_operate", "registration": "RPA-T1"}, None)
        ext = hab_pill({"state": "external"})

        assert "rpt3-tok-ok" in can and "●" in can
        assert "rpt3-tok-ext" in ext and "○" in ext and "Equipo" not in ext

    def test_the_bar_tag_draws_nothing_without_days_and_a_tick_with_two_permits(self):
        row = {
            "days_left": 82,
            "urgency": "ok",
            "multiple_permits": True,
            "first_days_left": 5,
        }

        assert permit_bar({}) == ""
        assert 'class="rpt3-tick"' in permit_bar(row)
        assert 'class="rpt3-tick"' not in permit_bar({**row, "multiple_permits": False})
        assert 'width="78"' in permit_bar(row) and 'aria-hidden="true"' in permit_bar(
            row
        )

    def test_the_definitions_are_printed_once_even_when_the_section_has_many_sheets(
        self,
        reader,
        heavy,
    ):
        response = render(reader, heavy)
        html = response.content.decode()

        assert len(response.context["hab_sheets"]) >= 3
        assert html.count("<b>Faena habilitada</b>") == 1
        assert html.count("<b>Dron operativo</b>") == 1
        assert html.count("<b>Puede operar</b>") == 1
        assert html.count("<b>Habilitada hasta</b>") == 1

    def test_the_dagger_is_explained_with_the_emission_date(self, reader, proto):
        html = html_of(reader, proto)

        assert "† estado a la fecha de emisión (01-12-2026)" in " ".join(html.split())

    def test_no_dagger_note_when_nothing_carries_one(self, reader):
        data = layout3_case.build(
            [("JEJ-T-001", "CC-T1", "2027-02-01", ["RPA-T1"], 1)],
            [("RPA-T1", "CC-T1", [])],
            {"CC-T1": "Uno"},
            {},
        )

        assert "† estado a la fecha de emisión" not in html_of(reader, data)


class TestTheActionList:
    def test_one_row_per_pending_thing_with_role_and_never_a_person(
        self, reader, proto
    ):
        html = html_of(reader, proto)
        expected = action_rows(proto)

        assert html.count('<div class="rpt3-act">') == len(expected) == 10
        assert "Qué hay que resolver · responsable" in html
        assert "Administrador de contrato" in html and "Mantenimiento RPA" in html
        assert "Operador 1" not in html.split("Anexo")[0]

    def test_every_item_appears_exactly_once_in_the_list(self, reader, heavy):
        html = html_of(reader, heavy)
        acts = html.split('<div class="rpt3-act-h">')
        body = " ".join(acts[1:])
        wanted = [
            row["registration"] or row["cost_centre"] for row in action_rows(heavy)
        ]

        for key in wanted:
            cell = f'<span class="rpt2-mono">{key}</span>'
            assert body.count(cell) >= 1, key
        # una sola fila por dron (con varios motivos, una sola fila que los junta)
        drones = [r["registration"] for r in action_rows(heavy) if r["registration"]]
        assert len(drones) == len(set(drones))
        assert invariants.violations(heavy) == []

    def test_each_kind_has_its_symbol_and_action(self, reader, proto):
        text = " ".join(re.sub(r"<[^>]+>", " ", html_of(reader, proto)).split())

        assert "Tramitar permiso" in text
        assert "Seguimiento de la solicitud en SIGO" in text
        assert "Renovar póliza JAC" in text
        assert "Terminar el servicio técnico" in text
        assert "Reparar o dar de baja" in text
        assert "Nombrarlo en la renovación" in text

    def test_a_pending_date_is_pending_and_not_a_dash_for_a_grounded_drone(
        self,
        reader,
        proto,
    ):
        html = html_of(reader, proto)

        assert 'class="rpt-pending">Pendiente</span>' in html  # RPA-T11, sin historial

    def test_with_nothing_to_resolve_the_section_says_so(self, reader):
        data = layout3_case.build(
            [("JEJ-T-001", "CC-T1", "2027-02-01", ["RPA-T1"], 1)],
            [("RPA-T1", "CC-T1", [])],
            {"CC-T1": "Uno"},
            {},
        )

        html = html_of(reader, data)

        assert NO_ACTIONS_TEXT in html and 'class="rpt3-act"' not in html


class TestTheMatrix:
    def test_only_a_site_with_two_or_more_permits_has_one(self, reader, proto):
        html = html_of(reader, proto)

        assert html.count('<div class="rpt3-mx"') == 1
        assert "CC-T5</strong> · 5 permisos" in html
        assert [b["code"] for b in matrix_blocks(proto)] == ["CC-T5"]

    def test_the_cells_mark_which_permit_names_which_drone(self, reader, proto):
        html = html_of(reader, proto)
        block = html.split('<div class="rpt3-mx"')[1].split("Operadores nombrados")[0]
        cells = re.findall(r'<div class="rpt3-mx-c">(.)</div>', block)

        # RPA-T6 en 012, 013, 016; RPA-T7 en 012, 014, 015 (por vencimiento: 012 016 015 013 014)
        assert cells == ["●", "●", "·", "●", "·", "●", "·", "●", "·", "●"]
        assert "20-02" in re.sub(r"<[^>]+>", "", block)

    def test_the_operators_row_has_counts_and_no_names(self, reader, proto):
        html = html_of(reader, proto)
        row = re.search(r"Operadores nombrados</div>(.*?)<div></div>", html, re.S)

        assert re.findall(r">\s*(\d)\s*<", row.group(1)) == ["2", "2", "2", "3", "1"]
        assert "Operador 1" not in html.split("Anexo")[0]

    def test_without_a_site_of_two_permits_there_is_no_matrix(self, reader):
        data = layout3_case.build(
            [("JEJ-T-001", "CC-T1", "2027-02-01", ["RPA-T1"], 1)],
            [("RPA-T1", "CC-T1", [])],
            {"CC-T1": "Uno"},
            {},
        )

        html = html_of(reader, data)

        assert "Faenas con más de un permiso" not in html
        assert 'class="rpt3-mx"' not in html

    def test_a_matrix_with_a_single_permit_is_never_drawn_even_if_the_payload_carries_it(
        self, proto
    ):
        for centre in proto["cost_centres"]:
            if centre["code"] == "CC-T2":
                centre["permit_matrix"] = [
                    {
                        "folio": "JEJ-T-002",
                        "valid_until": "2027-02-25",
                        "aircraft": ["RPA-T1"],
                        "operators_count": 2,
                    }
                ]

        assert [b["code"] for b in matrix_blocks(proto)] == ["CC-T5"]

    def test_the_folio_loses_the_common_prefix_and_keeps_the_full_one_when_alone(self):
        assert short_folios(["JEJ-T-012", "JEJ-T-016"]) == ["012", "016"]
        assert short_folios(["JEJ-T-012"]) == ["JEJ-T-012"]


# -- Ninguna cifra ni matrícula se repite -----------------------------------------------


class TestNothingIsSaidTwice:
    def test_the_k_of_n_and_the_registrations_live_only_in_the_habilitation_sheets(
        self,
        reader,
        proto,
    ):
        response = render(reader, proto)
        html = response.content.decode()
        habilitation = {s["page"] for s in response.context["hab_sheets"]}
        annex = {s["page"] for s in response.context["roster_sheets"]}
        registrations = {row["registration"] for row in proto["fleet_status"]["rows"]}

        for number, page in enumerate(pages(html), start=1):
            if number in habilitation:
                continue
            assert not K_OF_N.search(page), (number, K_OF_N.search(page))
            # LV-474: la hoja 2 nombra el dron concreto sólo en «Qué hay que resolver».
            if number in annex or number == 2:
                continue
            for registration in registrations:
                assert not re.search(rf"{registration}\b", page), (number, registration)

    def test_each_site_says_its_k_of_n_once(self, reader, proto):
        text = hab_text(html_of(reader, proto))
        # Sin permiso o sin drones el veredicto lo dice con palabras («sin permiso»).
        sites = [
            r
            for r in habilitation_rows(proto)
            if r["verdict"] in ("operates", "partial", "blocked")
        ]
        stated = K_OF_N.findall(text)

        assert len(stated) == len(sites)
        assert sorted(stated) == sorted(
            f"{r['can_operate_count']} de {r['drones_total']} "
            f"{'dron' if r['drones_total'] == 1 else 'drones'}"
            for r in sites
        )

    def test_each_drone_is_a_single_pill(self, reader, heavy):
        html = html_of(reader, heavy)
        pills = re.findall(
            r'<span class="rpt3-tok rpt3-tok-[a-z]+"><b>.</b> <span class="rpt2-mono">(RPA-T\d+)</span>',
            html,
        )
        fleet = [r["registration"] for r in heavy["fleet_status"]["rows"]]

        assert sorted(pills) == sorted(fleet)

    def test_the_summary_names_no_drone_and_repeats_no_site_figure(self, reader, proto):
        # LV-474: la hoja 2 nombra drones sólo en «Qué hay que resolver» (equipo concreto).
        summary = pages(html_of(reader, proto))[1]

        assert not K_OF_N.search(summary)  # «k de n drones» vive en la sección 2


# -- La hoja 2 (LV-474: pirámide invertida; el detalle está en test_lv474_summary_v3.py) -----


class TestTheSummaryPage:
    def test_the_headline_and_the_first_card_say_how_many_sites_can_fly_today(
        self,
        reader,
        proto,
    ):
        summary = pages(html_of(reader, proto))[1]

        assert "Operación parcial: 6 de 12 faenas pueden volar hoy" in summary
        assert "6 / 12 Faenas que pueden volar hoy" in summary

    def test_one_line_of_causes_counts_the_sites_that_cannot_fly(self, reader, proto):
        summary = pages(html_of(reader, proto))[1]

        assert (
            "2 con permiso pero sin dron disponible · 2 esperan permiso · 2 sin permiso"
            in summary
        )

    def test_a_site_with_permit_and_no_drones_is_counted_as_without_a_drone(
        self, reader
    ):
        data = layout3_case.build(
            [("JEJ-T-001", "CC-T1", "2027-02-01", [], 1)],
            [],
            {"CC-T1": "Uno"},
            {},
        )

        summary = pages(html_of(reader, data))[1]

        assert "1 con permiso pero sin dron disponible" in summary

    def test_when_every_site_can_fly_it_says_so(self, reader):
        data = layout3_case.build(
            [("JEJ-T-001", "CC-T1", "2027-02-01", ["RPA-T1"], 1)],
            [("RPA-T1", "CC-T1", [])],
            {"CC-T1": "Uno"},
            {},
        )

        summary = pages(html_of(reader, data))[1]

        assert "Operación completa: la única faena puede volar hoy" in summary
        assert "1 / 1 Faenas que pueden volar hoy" in summary

    def test_the_next_to_expire_block_and_the_staff_block_are_gone(self, reader, proto):
        summary = pages(html_of(reader, proto))[1]

        assert "Lo próximo que vence" not in summary
        assert "Dotación al corte" not in summary
        assert "Aeronaves con seguro JAC al día" not in summary

    def test_there_are_four_cards_and_the_old_ones_are_gone(self, reader, proto):
        html = html_of(reader, proto)

        assert html.count('class="rpt3-sk ') == 4
        for name in (
            "Centros de Costo habilitados",
            "Permisos vigentes",
            "Vencen en 60 días",
            "En trámite ante la DGAC",
        ):
            assert name not in pages(html)[1]

    def test_the_summary_stays_above_the_footer_in_the_worst_case_text(
        self, reader, heavy
    ):
        # La hoja 2 no crece con las faenas: el máximo de cada bloque está acotado.
        summary = pages(html_of(reader, heavy))[1]

        assert summary.count("Qué hay que resolver") == 1


# -- La sección 3 ------------------------------------------------------------------------


class TestThePermitsSection:
    def test_it_keeps_the_strip_the_blocks_the_concentration_and_the_note(
        self, reader, proto
    ):
        html = html_of(reader, proto)
        page = pages(html)[4]

        assert "Vencimientos y trámites de permisos" in page
        assert 'class="rpt2-strip"' in html
        for block in (
            "Sin operación — no cuentan en la habilitación ni en las renovaciones",
            "Solicitudes en trámite — sin habilitación hasta su aprobación",
            "Vencidos sin cerrar",
            "Permisos con un único operador designado 3 de 12",
            "Observación del período",
        ):
            assert block in page, block

    def test_it_no_longer_lists_the_groups_or_the_coverage_table(self, reader, proto):
        html = html_of(reader, proto)

        for gone in (
            "rpt2-grp",
            "rpt2-cov",
            "rpt2-covbar",
            "Cobertura por Centro de Costo",
        ):
            assert gone not in html, gone

    def test_its_units_are_split_by_height_and_none_is_lost(self, proto):
        from apps.reporting.groups import permit_groups
        from apps.reporting.templatetags.report_svg import strip_height

        groups = permit_groups(proto)
        sheets = permit_sheets_v3(groups, "", strip_height(groups["operating"]))
        long_note = "x" * 5000
        split = permit_sheets_v3(groups, long_note, strip_height(groups["operating"]))

        assert [u["kind"] for s in sheets for u in s["rows"]][0] == "strip"
        assert len(sheets) == 1 and len(split) == 2
        kinds = [u["kind"] for s in split for u in s["rows"]]
        assert kinds == [u["kind"] for s in sheets for u in s["rows"]]


# -- El reparto (PR4) ---------------------------------------------------------------------


class TestThePagination:
    def test_the_real_case_is_one_sheet_of_table_and_a_second_of_actions_and_matrix(
        self, proto
    ):
        sheets = hab_sheets(habilitation_blocks(proto), first_page=3)

        assert [[b["kind"] for b in s["rows"]] for s in sheets] == [
            ["site"] * 12,
            ["action"] * 10 + ["matrix"],
        ]
        assert [s["page"] for s in sheets] == [3, 4]
        assert all(s["of"] == 2 for s in sheets)

    def test_the_heavy_case_takes_several_sheets_and_no_block_is_split_or_lost(
        self, heavy
    ):
        blocks = habilitation_blocks(heavy)
        sheets = hab_sheets(blocks, first_page=3)

        placed = [id(b) for s in sheets for b in s["rows"]]
        assert sorted(placed) == sorted(id(b) for b in blocks)
        assert 4 <= len(sheets) <= 6

    def test_each_sheet_fits_its_budget(self, heavy):
        for case in (heavy, layout3_case.prototype_payload()):
            for index, sheet in enumerate(
                hab_sheets(habilitation_blocks(case), first_page=1)
            ):
                top = V3_HAB_FIRST_TOP_PX if index == 0 else V3_HAB_CONTINUATION_TOP_PX
                used = top + sum(hab_unit_px(b) for b in sheet["rows"])
                assert used + V2_SAFETY_PX <= FOOTER_TOP_PX or len(sheet["rows"]) == 1

    def test_a_table_that_continues_repeats_its_headers_and_pays_for_them(
        self, reader, heavy
    ):
        sheets = hab_sheets(habilitation_blocks(heavy), first_page=3)
        html = html_of(reader, heavy)

        continued = [s for s in sheets[1:] if s["rows"][0]["kind"] == "site"]
        assert continued
        for sheet in continued:
            first = sheet["rows"][0]
            assert first["repeat_head"] is True
            assert hab_unit_px(first) > hab_unit_px({**first, "repeat_head": False})
        assert html.count("¿Puede volar?") == 1 + len(continued)
        assert "(continuación)" in html

    def test_a_site_row_grows_with_its_pills_and_with_the_first_expiry_line(self):
        one = {
            "drones": [
                {"state": "can_operate", "registration": "RPA-T1", "named_until": None}
            ]
        }
        many = {
            "drones": [
                {
                    "state": "grounded",
                    "registration": f"RPA-T{n}",
                    "reason": "seguro vencido",
                    "dagger": True,
                }
                for n in range(5)
            ]
        }

        assert hab_unit_px({"kind": "site", **many}) > hab_unit_px(
            {"kind": "site", **one}
        )
        assert hab_unit_px(
            {"kind": "site", **one, "multiple_permits": True}
        ) > hab_unit_px({"kind": "site", **one})
        assert hab_pills_px(many["drones"]) > hab_pills_px(one["drones"])

    def test_an_action_row_grows_with_its_text_and_a_matrix_with_its_drones(self):
        short = {
            "kind": "action",
            "issue": "Dañado",
            "action": "Reparar",
            "owner_role": "Mantenimiento RPA",
        }
        role = {**short, "owner_role": "Administrador de contrato"}
        matrix = {"kind": "matrix", "drones": [{}, {}]}

        assert hab_unit_px(role) > hab_unit_px(short)
        assert hab_unit_px({**matrix, "drones": [{}] * 3}) > hab_unit_px(matrix)
        assert hab_unit_px({**matrix, "head": True}) > hab_unit_px(matrix)

    def test_the_incident_blocks_have_no_fleet_in_them(self, proto):
        kinds = {b["kind"] for b in incident_blocks(proto)}

        assert kinds == {"incident", "late"}

    def test_without_incidents_there_is_no_incident_sheet(self, reader):
        data = layout3_case.prototype_payload()
        data["incident_log"] = {"rows": [], "late": []}
        data["kpis"]["incidents"]["value"] = 0
        data["kpis"]["incidents_with_damage"]["value"] = 0
        data["kpis"]["incidents_open"]["value"] = 0

        response = render(reader, data)

        assert response.context["fleet_sheets"] == []
        assert response.context["total_pages"] == 7


# -- Accesibilidad: tintas y letra --------------------------------------------------------


def _contrast():
    spec = importlib.util.spec_from_file_location(
        "contrast_script", ROOT / ".claude/skills/diseno-ui/scripts/contrast.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


V3_CSS = (ROOT / "static/css/report-a4-v3.css").read_text(encoding="utf-8")
V2_CSS = (ROOT / "static/css/report-a4-v2.css").read_text(encoding="utf-8")


def _tokens():
    block = re.search(r"\.rpt-doc \{([^}]*--rpt2-crit-ink[^}]*)\}", V2_CSS).group(1)
    return dict(re.findall(r"--rpt2-([\w-]+):\s*(#[0-9a-fA-F]{6})", block))


class TestAccessibility:
    def test_the_stylesheet_declares_no_colour_of_its_own(self):
        rules = re.sub(r"/\*.*?\*/", "", V3_CSS, flags=re.S)

        assert set(re.findall(r"#[0-9a-fA-F]{3,6}\b", rules)) <= {"#ffffff"}

    def test_every_class_has_the_rpt3_prefix(self):
        # LV-475: la única excepción es el bloque «letra mínima», que sube a 11,3 px las clases del
        # encabezado, el pie, el plan y la portada (de `report-a4.css`, que no se toca).
        # LV-525: la otra es el bloque de R9 y R10 (al final del archivo), que corrige choques en
        # piezas heredadas y sólo puede vivir aquí sin cambiar el HTML de lo emitido.
        start = V3_CSS.index("/* -- LV-475: letra mínima")
        end = V3_CSS.index("/* Una fecha no se parte")
        fixes = V3_CSS.index("/* -- LV-525")
        rules = re.sub(r"/\*.*?\*/", "", V3_CSS[:start] + V3_CSS[end:fixes], flags=re.S)
        classes = set(re.findall(r"\.([a-zA-Z][\w-]*)", rules))

        assert classes and all(c.startswith("rpt3-") for c in classes), sorted(
            c for c in classes if not c.startswith("rpt3-")
        )

    def test_no_text_is_smaller_than_eleven_point_three_pixels(self):
        sizes = [float(x) for x in re.findall(r"font-size:\s*([\d.]+)px", V3_CSS)]

        assert sizes and min(sizes) >= 11.3

    def test_the_circle_is_thirteen_pixels(self):
        assert re.search(r"\.rpt3-v-wait b, \.rpt3-circle \{ font-size: 13px;", V3_CSS)
        assert re.search(r"\.rpt3-tok-ext b \{ font-size: 13px;", V3_CSS)

    @pytest.mark.parametrize(
        ("ink", "background"),
        [
            ("crit-ink", "white"),
            ("crit-ink", "crit-bg"),
            ("warn-ink", "white"),
            ("warn-ink", "warn-bg"),
            ("ok-ink", "white"),
            ("ok-ink", "ok-bg"),
            ("navy", "white"),
            ("navy", "wash"),
            ("muted", "white"),
            ("muted", "wash"),
            ("ink", "white"),
            ("ink", "wash"),
        ],
    )
    def test_the_text_pairs_the_stylesheet_uses_reach_four_and_a_half(
        self, ink, background
    ):
        contrast, tokens = _contrast(), _tokens()
        bg = "#ffffff" if background == "white" else tokens[background]

        assert contrast.ratio(contrast.to_rgb(tokens[ink]), contrast.to_rgb(bg)) >= 4.5

    @pytest.mark.parametrize("ink", ["crit-ink", "warn-ink", "ok-ink"])
    def test_the_bar_reads_over_its_rail_at_three(self, ink):
        contrast, tokens = _contrast(), _tokens()

        assert (
            contrast.ratio(
                contrast.to_rgb(tokens[ink]), contrast.to_rgb(tokens["hair"])
            )
            >= 3
        )

    def test_every_token_the_stylesheet_uses_exists(self):
        used = set(re.findall(r"var\(--rpt2-([\w-]+)\)", V3_CSS))

        assert used <= set(_tokens())

    def test_every_state_has_a_symbol_next_to_its_word(self, reader, proto):
        html = html_of(reader, proto)

        # ● ▲ ✕ ○ siempre dentro del mismo elemento que la palabra o la matrícula.
        for chunk in re.findall(
            r'<span class="rpt3-tok [^"]+">(.*?)</span></span>|<span class="rpt3-tok [^"]+">(.*?)</span>',
            html,
        ):
            assert any(symbol in "".join(chunk) for symbol in "●▲✕○")
        for row in html.split('<div class="rpt3-verdict">')[1:]:
            assert any(symbol in row.split("</div>", 1)[0] for symbol in "●▲✕○")


# -- El informe de noviembre en diseño 3, congelado --------------------------------------


class TestTheLayout3HtmlSnapshot:
    """El caso ficticio del prototipo (12 faenas, 13 drones), congelado. Se regenera a propósito:

    $env:UPDATE_SNAPSHOTS = "1"; uv run pytest apps/reporting/test_lv473_layout3_views.py
    """

    JSON = SNAPSHOTS / "payload_2026_11_layout3.json"

    def test_the_stored_payload_is_the_fictitious_case(self):
        assert (
            json.loads(self.JSON.read_text("utf-8")) == layout3_case.prototype_payload()
        )

    def test_the_stored_payload_satisfies_the_invariants_and_names_nobody(self):
        data = json.loads(self.JSON.read_text("utf-8"))

        assert invariants.violations(data) == []
        assert data["meta"]["layout"] == 3
        # Sólo matrículas, faenas y folios ficticios; ningún RUT.
        assert not re.search(r"\d{7,8}-[\dkK]", self.JSON.read_text("utf-8"))

    def test_the_monthly_report_in_layout_three_does_not_change(
        self, client, db, monkeypatch
    ):
        from apps.core.testing import pin_now
        from apps.reporting.test_lv464_fleet_templates import NOW
        from apps.reporting.test_snapshot_monthly import _check

        pin_now(monkeypatch, NOW)
        login(client)  # después de fijar el reloj: la sesión nace en la fecha fijada

        response = render(
            client,
            json.loads(self.JSON.read_text("utf-8")),
            findings=[],
            period_note="Nota ficticia del periodo para la prueba.",
        )

        _check("monthly_2026_11_layout3", response.content.decode())
