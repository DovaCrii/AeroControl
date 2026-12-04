"""LV-474: el resumen ejecutivo del diseño 3 (pirámide invertida) y la nota de la faena.

Pedido del usuario (2026-12-04): *«ese resumen: corregir y verificar; no me convence; es
confuso cómo se expresa»*. Cada bloque de la hoja 2, el veredicto en sus tres estados, la
comparación con el mes anterior (sólo si ese informe la trae), el recorte de los hallazgos
(la hoja no desborda nunca), `max_num` y el contador del formulario, y la nota de la faena
(que el informe imprime y que no debe nombrar personas). Datos ficticios (`CC-T*`, `RPA-T*`).
"""

import re
from datetime import date
from types import SimpleNamespace

import pytest
from django.urls import reverse

from apps.reporting import checks, layout3_case
from apps.reporting.builder import collect_cost_centres
from apps.reporting.fleet_sheet import (
    SITE_NOTE_MAX,
    action_rows,
    clip_text,
    habilitation_rows,
    site_note,
)
from apps.reporting.forms import (
    FINDING_TEXT_MAX,
    MAX_FINDINGS,
    FindingFormSet,
)
from apps.reporting.models import ReportRun
from apps.reporting.summary import (
    executive_summary_v3,
    summary_figures,
    summary_findings,
)
from apps.reporting.test_lv464_fleet_templates import (
    html_of,
    login,
    pages,
    render,
    text,
)

NOTE = (
    "Registro del 04-12-2026: la faena CC-T10 está en proceso de la DAN 151 para continuar "
    "sus operaciones. Su dron permanece en casa matriz para las aprobaciones de la DGAC y "
    "las pruebas en terreno. Mientras tanto no tiene permiso de vuelo vigente."
)
LONG = " ".join(["palabra"] * 80)


@pytest.fixture
def reader(client, db):
    return login(client)


def proto():
    return layout3_case.prototype_payload()


def summary_page(html):
    found = [p for p in pages(html) if "Qué cambió" in p and "Cómo leer" in p]
    assert len(found) == 1
    return found[0]


# -- el recorte ---------------------------------------------------------------------------


class TestClip:
    def test_short_text_is_untouched_and_spaces_collapse(self):
        assert clip_text("  hola \n  mundo ", 50) == "hola mundo"

    def test_long_text_fits_the_limit_with_the_ellipsis_and_no_cut_word(self):
        out = clip_text(LONG, 180)
        assert len(out) <= 180 and out.endswith("…")
        assert all(word == "palabra" for word in out.rstrip("…").split())

    def test_exactly_the_limit_is_not_clipped(self):
        assert clip_text("a" * 180, 180) == "a" * 180
        assert clip_text("a" * 181, 180).endswith("…")

    def test_a_word_longer_than_the_limit_is_cut_anyway(self):
        out = clip_text("x" * 300, 50)
        assert len(out) == 50 and out.endswith("…")

    def test_dangling_punctuation_is_dropped_before_the_ellipsis(self):
        assert clip_text("uno dos, tres cuatro", 11) == "uno dos…"

    def test_finding_titles_and_texts_have_their_own_limits(self):
        items = summary_findings(
            [{"severity": "warning", "title": LONG, "text": LONG}]
        )["items"]
        assert len(items[0]["title"]) <= 80 and len(items[0]["text"]) <= 180
        assert items[0]["clipped"] is True

    def test_at_most_five_findings_critical_first(self):
        found = [
            {
                "severity": "warning" if i % 2 else "critical",
                "title": f"T{i}",
                "text": "x",
            }
            for i in range(8)
        ]
        out = summary_findings(found)
        assert len(out["items"]) == 5 and out["more"] == 3
        assert [i["severity"] for i in out["items"]] == ["critical"] * 4 + ["warning"]

    def test_title_gets_its_period_unless_it_already_ends_in_punctuation(self):
        items = summary_findings(
            [
                {"severity": "warning", "title": "Corto", "text": "x"},
                {"severity": "warning", "title": LONG, "text": "x"},
            ]
        )["items"]
        assert items[0]["sep"] == "." and items[1]["sep"] == ""


# -- el veredicto, las cifras y la comparación ---------------------------------------------


def _small(permit, awaiting=0, named=True):
    names = {"CC-T1": "Faena uno"}
    permits = (
        [("JEJ-T-001", "CC-T1", "2027-03-01", ["RPA-T1"] if named else [], 1)]
        if permit
        else []
    )
    return layout3_case.build(
        permits,
        [("RPA-T1", "CC-T1", [])],
        names,
        {"CC-T1": awaiting} if awaiting else {},
    )


class TestVerdict:
    def test_partial(self):
        v = executive_summary_v3(proto())["verdict"]
        assert (v["state"], v["symbol"]) == ("partial", "▲")
        assert v["text"] == "Operación parcial: 6 de 12 faenas pueden volar hoy"

    def test_none_fly(self):
        v = executive_summary_v3(_small(permit=False))["verdict"]
        assert (v["state"], v["symbol"]) == ("none", "✕")
        assert v["text"] == "Sin operación: la única faena no puede volar hoy"

    def test_all_fly(self):
        s = executive_summary_v3(_small(permit=True))
        assert (s["verdict"]["state"], s["verdict"]["symbol"]) == ("all", "●")
        assert s["cause_line"] == ""

    def test_the_cause_line_counts_sites_by_cause(self):
        s = executive_summary_v3(proto())
        assert s["cause_line"] == (
            "2 con permiso pero sin dron disponible · 2 esperan permiso · 2 sin permiso"
        )
        assert sum(int(n) for n in re.findall(r"(\d+) ", s["cause_line"])) == 12 - 6


class TestFigures:
    def test_four_cards_with_their_values(self):
        cards = {c["key"]: c for c in executive_summary_v3(proto())["cards"]}
        assert list(cards) == ["flying", "drones", "expiring", "incidents"]
        assert (cards["flying"]["value"], cards["flying"]["of"]) == (6, 12)
        assert cards["drones"]["of"] == 13
        assert (
            cards["expiring"]["tone"] == "critical"
            and cards["expiring"]["symbol"] == "✕"
        )
        assert cards["expiring"]["note"].startswith(
            "el primero: JEJ-T-012 · CC-T5 · 05-12-2026"
        )
        assert cards["incidents"]["value"] == 1

    def test_drone_note_says_who_is_not_operational_and_who_has_no_permit(self):
        note = {c["key"]: c for c in executive_summary_v3(proto())["cards"]}["drones"][
            "note"
        ]
        assert re.fullmatch(
            r"\d+ no operativos? · \d+ operativos? sin permiso que (lo|los) nombre",
            note,
        )

    def test_no_comparison_without_previous_report(self):
        for card in executive_summary_v3(proto())["cards"]:
            assert card["delta"] is None
        assert executive_summary_v3(proto())["changes"] is None

    def test_comparison_with_a_layout3_previous_report(self):
        data = layout3_case.with_previous_month(proto())
        cards = {c["key"]: c for c in executive_summary_v3(data)["cards"]}
        assert cards["flying"]["delta"] == "oct. 7 · −1"
        assert cards["drones"]["delta"] == "oct. 8 · −1"
        assert cards["expiring"]["delta"] == "oct. 2 · +1"
        assert cards["incidents"]["delta"] == "oct. 0 · +1"

    def test_an_equal_figure_says_igual(self):
        data = layout3_case.with_previous_month(proto())
        data["changes"]["previous_figures"]["flying"] = 6
        assert {c["key"]: c for c in executive_summary_v3(data)["cards"]}["flying"][
            "delta"
        ] == "oct. 6 · igual"

    def test_a_previous_report_that_is_not_layout3_is_not_invented(self):
        data = layout3_case.with_previous_month(proto(), figures=False)
        s = executive_summary_v3(data)
        assert all(c["delta"] is None for c in s["cards"])
        assert s["changes"]["month"] == "octubre"  # «qué cambió» sí: viene de `changes`

    def test_figures_to_freeze_come_only_from_layout3(self):
        assert summary_figures(proto())["flying"] == 6
        assert summary_figures({"meta": {"layout": 2}}) is None

    def test_changes_lines_are_short(self):
        lines = executive_summary_v3(
            layout3_case.with_previous_month(proto(), heavy=True)
        )["changes"]["lines"]
        assert 1 <= len(lines) <= 4
        assert any(
            "y 2 más" in line["text"] or "y 1 más" in line["text"] for line in lines
        )

    def test_unchanged_is_said(self):
        data = layout3_case.with_previous_month(proto())
        for key in ("in_force", "awaiting", "without_permit"):
            data["changes"][key] = {"added": [], "removed": []}
        lines = executive_summary_v3(data)["changes"]["lines"]
        assert lines[-1]["text"].startswith("Sin cambios")


# -- la hoja dibujada -----------------------------------------------------------------------


class TestThePage:
    def test_every_block_in_order(self, reader, client):
        page = summary_page(
            html_of(
                client,
                layout3_case.with_previous_month(proto()),
                findings=[
                    {"severity": "critical", "title": "Uno", "text": "Texto uno."}
                ],
            )
        )
        order = [
            "Resumen ejecutivo",
            "Operación parcial: 6 de 12 faenas pueden volar hoy",
            "Faenas que pueden volar hoy",
            "Qué hay que resolver",
            "Qué cambió desde octubre",
            "Hallazgos del período",
            "Cómo leer este informe",
        ]
        positions = [page.index(item) for item in order]
        assert positions == sorted(positions)
        assert "Corte 30-11-2026" in page
        assert "Permisos vigentes: 15 → 14" in page  # la lista de «Qué cambió»

    def test_the_old_blocks_are_gone(self, reader, client):
        page = summary_page(html_of(client, proto()))
        for gone in (
            "Habilitadas",
            "Dotación al corte",
            "contando sólo",
            "Permisos vigentes",
            "En trámite ante la DGAC",
            "Y 3 faena",
            "Indicadores al",
        ):
            assert gone not in page, gone

    def test_no_k_of_n_figure_is_printed_twice(self, reader, client):
        page = summary_page(html_of(client, layout3_case.with_previous_month(proto())))
        phrases = re.findall(r"\d+ de \d+", page)
        assert len(phrases) == len(set(phrases)), phrases
        cards = re.findall(r"\d+ / \d+", page)
        assert len(cards) == len(set(cards)), cards
        # La única repetición deliberada: el veredicto lleva la cifra de la primera tarjeta.
        in_cards = {tuple(c.split(" / ")) for c in cards}
        in_text = {tuple(p.split(" de ")) for p in phrases}
        assert in_cards & in_text == {("6", "12")}

    def test_definitions_and_legend_are_printed_once_in_the_document(
        self, reader, client
    ):
        html = html_of(client, proto())
        assert text(html).count("Faena habilitada") == 1
        assert text(html).count("Puede volar hoy") == 1
        assert text(html).count("al día") >= 1
        assert "actuar ya" in summary_page(html)

    def test_manual_pending_is_stated_only_when_the_payload_says_so(
        self, reader, client
    ):
        data = proto()
        data["meta"]["manual_section_pending"] = "pendiente"
        assert "Lo que este informe no incluye" in summary_page(html_of(client, data))
        # (el helper de pruebas ya creó un ReportRun del período: otro cliente, otra base)

    def test_actions_are_the_first_five_and_say_how_many_more(self, reader, client):
        data = proto()
        n = len(action_rows(data))
        page = summary_page(html_of(client, data))
        assert f"y {n - 5} más en la sección 2" in page
        assert "Administrador de contrato" not in page  # abreviado en la hoja 2
        assert "Adm. de contrato" in page

    def test_findings_are_clipped_and_full_text_stays_stored(self, reader, client):
        written = [
            {"severity": "critical", "title": "T" * 80, "text": "palabra " * 60}
            for _ in range(5)
        ]
        html = html_of(client, proto(), findings=written)
        page = summary_page(html)
        runs = re.findall(r"(?:palabra ?)+", page)
        assert len(runs) == 5 and all(len(r.strip()) <= 180 for r in runs)
        assert len(re.findall(r"…", page)) >= 5
        assert ReportRun.objects.get().findings == written  # lo guardado no se toca

    def test_without_findings_the_sheet_says_they_are_pending(self, reader, client):
        assert "Pendiente" in summary_page(html_of(client, proto()))


# -- el formulario de narrativa --------------------------------------------------------------


def _post_data(findings):
    data = {
        "findings-TOTAL_FORMS": str(len(findings)),
        "findings-INITIAL_FORMS": "0",
        "findings-MIN_NUM_FORMS": "0",
        "findings-MAX_NUM_FORMS": "5",
        "actions-TOTAL_FORMS": "0",
        "actions-INITIAL_FORMS": "0",
        "actions-MIN_NUM_FORMS": "0",
        "actions-MAX_NUM_FORMS": "6",
        "period_note": "",
        "manual_note": "",
    }
    for i, text_ in enumerate(findings):
        data[f"findings-{i}-severity"] = "warning"
        data[f"findings-{i}-title"] = f"Titulo {i}"
        data[f"findings-{i}-text"] = text_
    return data


class TestTheNarrativeForm:
    def test_limits(self):
        assert MAX_FINDINGS == 5 and FINDING_TEXT_MAX == 180
        assert FindingFormSet.max_num == 5

    def test_the_field_has_maxlength_and_a_visible_counter(self, reader, client):
        run = ReportRun.objects.create(
            period=date(2026, 11, 1),
            revision=0,
            generated_by="t",
            payload=proto(),
            findings=[{"severity": "warning", "title": "A", "text": "abc"}],
        )
        self._allow(client)
        html = client.get(
            reverse("monthly-report-narrative", args=[run.pk])
        ).content.decode()
        assert 'maxlength="180"' in html
        assert 'data-counter-for="id_findings-0-text"' in html
        assert "3/180" in html
        assert "js/finding-counter.js" in html
        assert "At most 180 characters" not in html  # traducido
        assert "Hasta 180 caracteres" in html
        assert "<script>" not in html  # la CSP no admite scripts en línea

    def _run(self, **extra):
        return ReportRun.objects.create(
            period=date(2026, 11, 1),
            revision=0,
            generated_by="t",
            payload=proto(),
            **extra,
        )

    def _allow(self, client):
        from django.contrib.auth.models import Permission, User

        User.objects.get(username="reader").user_permissions.add(
            *Permission.objects.filter(
                codename__in=["change_reportrun", "view_reportrun"],
                content_type__app_label="reporting",
            )
        )

    def test_server_truncates_a_long_text_and_warns(self, reader, client):
        self._allow(client)
        run = self._run()
        response = client.post(
            reverse("monthly-report-narrative", args=[run.pk]),
            _post_data(["x" * 250]),
            follow=True,
        )
        run.refresh_from_db()
        assert len(run.findings[0]["text"]) == 180
        assert (
            "Se recortaron textos de hallazgos a 180 caracteres"
            in response.content.decode()
        )

    def test_a_short_text_is_saved_without_warning(self, reader, client):
        self._allow(client)
        run = self._run()
        response = client.post(
            reverse("monthly-report-narrative", args=[run.pk]),
            _post_data(["corto"]),
            follow=True,
        )
        assert "Se recortaron" not in response.content.decode()

    def test_six_written_findings_are_rejected(self, reader, client):
        self._allow(client)
        run = self._run()
        response = client.post(
            reverse("monthly-report-narrative", args=[run.pk]), _post_data(["a"] * 6)
        )
        assert response.status_code == 200
        assert "Se pueden escribir como máximo 5 hallazgos" in response.content.decode()
        run.refresh_from_db()
        assert run.findings == []

    def test_five_findings_plus_the_empty_extra_form_are_accepted(self, reader, client):
        self._allow(client)
        run = self._run()
        data = _post_data(["a"] * 5 + [""])
        data["findings-5-severity"] = data["findings-5-title"] = ""
        client.post(reverse("monthly-report-narrative", args=[run.pk]), data)
        run.refresh_from_db()
        assert len(run.findings) == 5

    def test_findings_saved_before_the_limit_are_not_broken(self, reader, client):
        """Un informe con siete hallazgos largos escritos con el tope viejo se abre y se
        dibuja (recortado); no estalla."""
        old = [
            {"severity": "warning", "title": f"T{i}", "text": "y" * 400}
            for i in range(7)
        ]
        self._allow(client)
        run = self._run(findings=old)
        assert (
            client.get(reverse("monthly-report-narrative", args=[run.pk])).status_code
            == 200
        )
        page = summary_page(
            client.get(
                reverse("monthly-report"), {"period": "2026-11"}
            ).content.decode()
        )
        assert "y" * 181 not in page
        assert "2 hallazgos más escritos" in page


# -- la nota de la faena -------------------------------------------------------------------


class TestSiteNote:
    def test_prefix_removed_one_line_and_clipped(self):
        out = site_note(NOTE)
        assert not out.startswith("Registro del")
        assert out.startswith("la faena CC-T10 está en proceso de la DAN 151")
        assert len(out) <= SITE_NOTE_MAX and out.endswith("…")
        assert "\n" not in site_note("uno\n\ndos   tres")

    def test_empty_gives_nothing(self):
        assert site_note("") == "" and site_note(None) == "" and site_note(" \n ") == ""

    def test_short_note_is_kept_whole(self):
        assert site_note("Registro del 04-12-2026: Cerrada.") == "Cerrada."

    def test_builder_writes_the_key_only_when_there_is_a_note(self):
        centres = [
            SimpleNamespace(code="CC-T1", name="Uno", notes=NOTE),
            SimpleNamespace(code="CC-T2", name="Dos", notes=""),
        ]
        rows = collect_cost_centres(date(2026, 11, 30), [], centres=centres)
        assert rows[0]["note"] == site_note(NOTE)
        assert "note" not in rows[1]

    def test_action_changes_only_with_a_note(self):
        plain = {
            r["cost_centre"]: r
            for r in action_rows(proto())
            if r["kind"] == "site_no_permit"
        }
        assert plain["CC-T10"]["action"] == "Tramitar permiso"
        data = layout3_case.with_notes(proto(), {"CC-T10": NOTE})
        noted = {
            r["cost_centre"]: r
            for r in action_rows(data)
            if r["kind"] == "site_no_permit"
        }
        assert noted["CC-T10"]["action"].startswith("En curso: la faena CC-T10")
        assert len(noted["CC-T10"]["action"]) <= len("En curso: ") + 100
        assert noted["CC-T11"]["action"] == "Tramitar permiso"
        assert noted["CC-T1"]["action"] == plain["CC-T1"]["action"]  # en trámite: igual

    def test_a_site_with_an_awaiting_request_keeps_its_sigo_action(self):
        data = layout3_case.with_notes(proto(), {"CC-T1": NOTE})
        row = next(r for r in action_rows(data) if r["cost_centre"] == "CC-T1")
        assert row["action"] == "Seguimiento de la solicitud en SIGO"

    def test_habilitation_row_exposes_the_note(self):
        data = layout3_case.with_notes(proto(), {"CC-T10": NOTE})
        row = next(r for r in habilitation_rows(data) if r["code"] == "CC-T10")
        assert row["note"] == site_note(NOTE) and len(row["note_line"]) <= 110
        assert (
            next(r for r in habilitation_rows(data) if r["code"] == "CC-T11")["note"]
            == ""
        )

    def test_section_2_shows_one_italic_line_and_the_summary_action(
        self, reader, client
    ):
        data = layout3_case.with_notes(proto(), {"CC-T10": NOTE})
        html = html_of(client, data)
        assert html.count('class="rpt3-site-note"') == 1
        assert "En curso: la faena CC-T10" in text(html)

    def test_pre_issue_warning_lists_the_sites_with_a_note(self):
        none = checks.pre_issue_warnings(proto(), None)
        data = layout3_case.with_notes(proto(), {"CC-T10": NOTE, "CC-T1": NOTE})
        warned = [
            w
            for w in checks.pre_issue_warnings(data, None)
            if "nombres de personas" in str(w) and "CC-T1, CC-T10" in str(w)
        ]
        assert len(warned) == 1
        assert not any("nombres de personas" in str(w) for w in none)

    def test_frozen_layouts_have_no_note(self):
        import json
        from pathlib import Path

        for name in (
            "payload_2026_08",
            "payload_2026_10_v2",
            "payload_2026_11_manual",
            "payload_2026_11_fleet",
        ):
            payload = json.loads(
                (Path(__file__).parent / "snapshots" / f"{name}.json").read_text(
                    "utf-8"
                )
            )
            assert all("note" not in c for c in payload["cost_centres"])
            assert habilitation_rows(payload) == []

    def test_the_cost_centre_form_tells_not_to_write_names(self, reader, client):
        from apps.registry.forms import CostCenterForm

        assert "nombres de personas" in str(CostCenterForm().fields["notes"].help_text)

    def test_the_cost_centre_page_draws_the_help_text(self, db, client):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_superuser("root", "r@example.com", "x")
        client.force_login(user)
        html = client.get(reverse("costcenter-create")).content.decode()
        assert "no escriba nombres de personas" in html


# -- Garantía de no desborde (Edge sin cabeza) ----------------------------------------------------

#: Lo que tiene que quedar libre entre lo último de la hoja 2 y el pie (px; 1 px = 0,75 pt).
CLEARANCE_PX = 20


def _worst(maker):
    """El peor caso de la hoja 2: cinco hallazgos de largo máximo (80 + 180), comparación con
    el mes anterior, cada línea de «Qué cambió» llena y la nota de todas las faenas."""
    data = layout3_case.with_previous_month(maker(), heavy=True)
    notes = {c["code"]: NOTE for c in data["cost_centres"]}
    return layout3_case.with_notes(data, notes)


def _max_findings():
    return [
        {
            "severity": "critical" if i < 2 else "warning",
            "title": ("Título ficticio " + "t" * 80)[:80],
            "text": " ".join(["palabra"] * 40)[:FINDING_TEXT_MAX],
        }
        for i in range(MAX_FINDINGS)
    ]


@pytest.mark.parametrize("variant", ["proto", "heavy"])
def test_the_summary_sheet_never_overflows(client, db, tmp_path, variant):
    from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _pdf_of
    from apps.reporting.test_lv445_manual_pdf import FOOT_LIMIT_PT, _lowest

    if _edge() is None:
        pytest.skip("sin Edge/Chrome para imprimir")
    pypdf = pytest.importorskip("pypdf")
    login(client)
    maker = (
        layout3_case.prototype_payload
        if variant == "proto"
        else layout3_case.heavy_payload
    )
    response = render(client, _worst(maker), findings=_max_findings())
    pdf = pypdf.PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))

    last = _lowest(pdf, 2, "cuándo renovar")
    fifth = _lowest(pdf, 2, "Título ficticio")
    assert last is not None and fifth is not None
    assert last > FOOT_LIMIT_PT + CLEARANCE_PX * 0.75, (
        variant,
        round(1123 - last / 0.75, 1),
    )
    print(
        f"\nHOJA 2 {variant} (peor caso): termina a {round(1123 - last / 0.75, 1)} px"
    )


@pytest.mark.parametrize("variant", ["proto", "heavy"])
def test_the_notes_in_section_2_do_not_push_rows_under_the_footer(
    client, db, tmp_path, variant
):
    """La nota de la faena suma una línea a su fila: el reparto de hojas lo sabe
    (`V3_HAB_SITE_NOTE_PX`) y Edge imprime lo último de cada hoja sobre el pie."""
    from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _pdf_of
    from apps.reporting.test_lv445_manual_pdf import FOOT_LIMIT_PT, _lowest
    from apps.reporting.test_lv473_layout3_pdf import _bottom

    if _edge() is None:
        pytest.skip("sin Edge/Chrome para imprimir")
    pypdf = pytest.importorskip("pypdf")
    login(client)
    maker = (
        layout3_case.prototype_payload
        if variant == "proto"
        else layout3_case.heavy_payload
    )
    data = maker()
    data = layout3_case.with_notes(
        data, {c["code"]: NOTE for c in data["cost_centres"]}
    )
    response = render(client, data)
    pdf = pypdf.PdfReader(str(_pdf_of(response.content.decode(), tmp_path)))
    for sheet in response.context["hab_sheets"]:
        for block in sheet["rows"]:
            needle, exact = _bottom(block)
            y = _lowest(pdf, sheet["page"], needle, exact)
            assert y is not None and y > FOOT_LIMIT_PT, (
                sheet["page"],
                block["kind"],
                needle,
            )
        print(
            f"\nNOTAS {variant}: hoja {sheet['page']} con {len(sheet['rows'])} bloques; "
            f"último a {round(1123 - min(_lowest(pdf, sheet['page'], *_bottom(b)) for b in sheet['rows']) / 0.75, 1)} px"
        )
