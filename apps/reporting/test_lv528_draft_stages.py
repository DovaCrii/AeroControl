"""`LV-528`: las etapas del borrador y los mensajes del informe mensual."""

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import translation

from apps.core.testing import login_as, pin_today_mid_month
from apps.registry.models import CostCenter
from apps.reporting.forms import ActionForm, FindingForm, PeriodNoteForm
from apps.reporting.models import ReportRun
from apps.reporting.stages import report_stages

PERIOD = date(2026, 8, 1)
ES = {"HTTP_ACCEPT_LANGUAGE": "es"}


def _client():
    return login_as("view_reportrun", "add_reportrun", "change_reportrun")


def _run(**extra):
    run, _created = ReportRun.freeze(PERIOD, "redactora")
    for name, value in extra.items():
        setattr(run, name, value)
    run.save()
    return run


def _page(client, period="2026-08"):
    return client.get(
        reverse("monthly-report"), {"period": period}, **ES
    ).content.decode()


def _messages(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


def _panel(html):
    return html.split('class="rpt-state card d-print-none"')[1].split("</section>")[0]


def _top_level_classes(fragment):
    """Las clases de cada elemento de primer nivel del fragmento."""
    found, depth = [], [0]
    void = {"input", "br", "hr", "img", "link", "meta"}

    class Parser(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if not depth[0]:
                found.append((dict(attrs).get("class") or "").split())
            if tag not in void:
                depth[0] += 1

        def handle_endtag(self, tag):
            if tag not in void:
                depth[0] -= 1

    Parser().feed(fragment)
    return found


@pytest.fixture
def site(db):
    return CostCenter.objects.create(code="CC900", name="Faena", operates_flights=True)


def _states(stages):
    return {step["key"]: step["state"] for step in stages["steps"]}


def test_the_stages_of_a_preview():
    stages = report_stages(None, [])

    assert _states(stages) == {
        "preview": "current",
        "frozen": "todo",
        "writing": "todo",
        "review": "todo",
        "approved": "todo",
    }
    assert "Compliance" in stages["next"]


@pytest.mark.django_db
def test_the_bar_is_screen_only_and_separates_figures_from_wording(site):
    run = _run()

    html = _page(_client())

    # Entre el encabezado y la primera hoja (lo que las huellas no comparan) no puede
    # haber nada imprimible.
    screen = html[html.index('<div class="page-header d-print-none">') :]
    screen = screen[: screen.index('<div class="rpt-doc">')]
    assert _top_level_classes(screen) and all(
        "d-print-none" in classes for classes in _top_level_classes(screen)
    )
    block = _panel(html)
    assert "Qué falta para aprobar" in block
    assert "Hallazgos 0/5" in block
    assert "Redacción pendiente: <strong>2</strong>" in block
    assert "Cifras que no cuadran: <strong>0</strong>" in block
    assert f"Revisión {run.revision}" in block
    assert "redactora" in block
    assert "Quién sigue" in block
    confirm = re.search(r'data-confirm="([^"]+)"', html).group(1)
    assert "se emite la revisión 1" in confirm and "generate_monthly_report" in confirm


@pytest.mark.django_db
def test_an_approved_report_says_who_approved_and_nothing_is_missing(site):
    run = _run()
    run.approve("jefatura")

    html = _page(_client())

    block = _panel(html)
    assert "jefatura" in block
    assert "Qué falta para aprobar" not in block


@pytest.mark.django_db
def test_with_the_month_open_the_freeze_button_says_from_when(site, monkeypatch):
    today = pin_today_mid_month(monkeypatch)

    html = _page(_client(), f"{today:%Y-%m}")

    assert re.search(r"<button[^>]*disabled[^>]*>\s*Congelar", html)
    assert "Disponible desde el " in html
    assert reverse("monthly-report-draft") not in html
    assert "Vista previa: las cifras cambian con la base. Desde el " in html


@pytest.mark.django_db
def test_freezing_says_the_revision_and_that_figures_no_longer_change(site):
    client = _client()
    url = reverse("monthly-report-draft")

    first = client.post(url, {"period": "2026-08"}, **ES)
    second = client.post(url, {"period": "2026-08"}, **ES)

    assert _messages(first)[-1].startswith("Borrador congelado (revisión 0).")
    assert "se abre la revisión 0 (Borrador)" in _messages(second)[-1]


@pytest.mark.django_db
@pytest.mark.parametrize(("layout", "section"), [(2, 2), (3, 3), (4, 3)])
def test_the_observation_warning_names_the_section_of_the_design(site, layout, section):
    from apps.reporting.checks import pre_issue_warnings

    run = _run()
    run.payload["meta"]["layout"] = layout

    with translation.override("es"):
        warnings = pre_issue_warnings(run.payload, run)
        texts = [str(w) for w in warnings if "observación del período" in str(w)]

    assert texts == [
        f"La observación del período (sección {section}) todavía no está redactada."
    ]


@pytest.mark.django_db
def test_an_approved_report_does_not_open_the_writing_screen(site):
    run = _run()
    run.approve("jefatura")

    response = _client().get(reverse("monthly-report-narrative", args=[run.pk]), **ES)

    assert response.status_code == 302
    assert "revisión 1" in _messages(response)[-1]
    assert "generate_monthly_report --force" in _messages(response)[-1]


@pytest.mark.django_db
def test_approving_again_says_how_a_correction_is_issued(site):
    run = _run()
    run.approve("jefatura")

    with pytest.raises(ValidationError) as refused:
        run.approve("otra")

    assert "generate_monthly_report --force" in refused.value.messages[0]


@pytest.mark.django_db
def test_the_writing_screen_says_where_each_block_is_printed(site):
    run = _run()

    html = (
        _client()
        .get(reverse("monthly-report-narrative", args=[run.pk]), **ES)
        .content.decode()
    )

    for anchor in ("findings", "period_note", "actions"):
        assert f'id="{anchor}"' in html
    assert "hoja 2 · Resumen" in html
    assert "sección 3" in html
    assert "solo en el Dato Ejecutivo" in html


@pytest.mark.django_db
def test_without_a_manual_section_the_note_is_hidden_and_survives_saving(site):
    run = _run(manual_note="Nota guardada")
    assert not run.payload.get("manual")
    client = _client()
    url = reverse("monthly-report-narrative", args=[run.pk])

    assert 'name="manual_note"' not in client.get(url).content.decode()
    data = {"period_note": "Observación", "manual_note": ""}
    for prefix in ("findings", "actions"):
        data.update({f"{prefix}-TOTAL_FORMS": "0", f"{prefix}-INITIAL_FORMS": "0"})
    assert client.post(url, data).status_code == 302

    run.refresh_from_db()
    assert (run.period_note, run.manual_note) == ("Observación", "Nota guardada")


@pytest.mark.django_db
def test_the_writing_widgets_carry_bootstrap_classes(site):
    assert "form-select" in FindingForm().fields["severity"].widget.attrs["class"]
    assert "form-control" in FindingForm().fields["text"].widget.attrs["class"]
    assert "form-control" in ActionForm().fields["action"].widget.attrs["class"]
    note = PeriodNoteForm(instance=_run())
    assert "form-control" in note.fields["period_note"].widget.attrs["class"]


def test_the_stage_sheet_only_uses_tokens():
    css = (Path(settings.BASE_DIR) / "static" / "css" / "report-stages.css").read_text(
        "utf-8"
    )

    assert not re.search(r"#[0-9a-fA-F]{3,6}\b|rgb\(", css)


@pytest.mark.django_db
def test_every_notice_is_one_line_in_one_panel_with_a_fix_link_and_reminders_folded(
    site,
):
    run = _run()
    run.payload["cost_centres"][0]["note"] = "Nota ficticia"
    run.missing_fields = ["a", "b"]
    run.save()
    from apps.reporting.checks import grouped_pre_issue_warnings

    html = _page(_client())

    panel = _panel(html)
    with translation.override("es"):
        expected = grouped_pre_issue_warnings(run.payload, run)
    assert panel.count('class="rpt-check"') == len(expected) + 1
    assert "2 campos sin dato" in panel
    assert '<details class="rpt-checks is-other">' in panel
    narrative = reverse("monthly-report-narrative", args=[run.pk])
    for anchor in ("period_note", "findings"):
        assert f'href="{narrative}#{anchor}"' in panel
    # La caja apilada no queda en ninguna parte y la acción de la etapa es la destacada.
    assert "alert-warning d-print-none" not in html
    assert re.search(r'class="btn btn-primary" href="[^"]*/narrative/', panel)
    assert re.search(r'btn-outline-primary">\s*Aprobar', panel)


@pytest.mark.django_db
def test_a_reader_sees_the_notices_but_no_fix_link_nor_writing_actions(site):
    _run()

    panel = _panel(_page(login_as("view_reportrun")))

    assert 'class="rpt-check"' in panel
    assert "rpt-check-fix" not in panel
    assert "data-confirm" not in panel


def test_every_token_of_the_panel_exists():
    folder = Path(settings.BASE_DIR) / "static" / "css"
    used = set(
        re.findall(
            r"var\((--[\w-]+)", (folder / "report-stages.css").read_text("utf-8")
        )
    )
    defined = set()
    for sheet in folder.glob("*.css"):
        defined |= set(re.findall(r"(--[\w-]+)\s*:", sheet.read_text("utf-8")))

    assert used - defined == set()
