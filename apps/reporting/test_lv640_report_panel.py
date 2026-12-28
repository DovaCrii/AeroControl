"""`LV-640`: el informe mensual como panel de control al costado de la hoja."""

import re
from datetime import date

import pytest

from apps.core.testing import login_as, pin_today_mid_month
from apps.registry.models import CostCenter
from apps.reporting.models import ReportRun

PERIOD = date(2026, 8, 1)
ES = {"HTTP_ACCEPT_LANGUAGE": "es"}


@pytest.fixture
def site(db):
    return CostCenter.objects.create(code="CC900", name="Faena", operates_flights=True)


def _client():
    return login_as("view_reportrun", "add_reportrun", "change_reportrun")


def _page(client, **query):
    query = {"period": "2026-08", **query}
    return client.get("/reporting/monthly/", query, **ES).content.decode()


def _panel(html):
    return html.split('class="rpt-state card d-print-none"')[1].split("</section>")[0]


def _primaries(html):
    return len(re.findall(r"\bbtn-primary\b", _panel(html)))


def _many_revisions(approve=True):
    run, _created = ReportRun.freeze(PERIOD, "redactora")
    for _i in range(12):
        run, _created = ReportRun.freeze(PERIOD, "redactora", force=True)
    if approve:
        run.approve("jefatura")
    return run


@pytest.mark.django_db
def test_the_history_is_folded_and_the_current_state_comes_first(site):
    _many_revisions()

    panel = _panel(_page(_client()))

    folded = re.search(
        r'<details class="rpt-revisions"([^>]*)>(.*?)</details>', panel, re.S
    )
    assert folded and "open" not in folded.group(1)
    assert "(13)" in folded.group(2)
    assert folded.group(2).count("rpt-replaced") == 12
    assert panel.index("Emitido · vigente") < folded.start()
    assert panel.index("Descargar PDF") < folded.start()


@pytest.mark.django_db
def test_exactly_one_primary_action_in_each_state(site, monkeypatch):
    client = _client()
    assert _primaries(_page(client)) == 1  # vista previa
    run, _created = ReportRun.freeze(PERIOD, "redactora")
    assert _primaries(_page(client)) == 1  # borrador sin redactar
    run.period_note = "Observación de prueba."
    run.save()
    written = _page(client)
    assert _primaries(written) == 1  # redactado
    panel = _panel(written)
    assert panel.index("/approve/") < panel.index("/narrative/")
    run.approve("jefatura")
    assert _primaries(_page(client)) == 1  # emitido
    newer = run.issue_correction("redactora", "Motivo de prueba suficiente.")
    newer.approve("jefatura")
    assert _primaries(_page(client, revision=0)) == 1  # reemplazado


@pytest.mark.django_db
def test_the_title_names_the_month_and_the_code_stays_in_the_header(site):
    html = _page(_client())

    header = html.split('<div class="page-header d-print-none">')[1].split("<form")[0]
    assert re.search(r"<h1[^>]*>Agosto 2026</h1>", header)
    assert "INF-RPA-2026-08" in header


@pytest.mark.django_db
def test_looking_at_a_replaced_revision_the_one_in_force_is_linked_outside(site):
    _many_revisions()

    panel = _panel(_page(_client(), revision=3))

    link = re.search(
        r'<a href="\?period=2026-08&revision=12">La emisión vigente es la revisión 12\.</a>',
        panel,
    )
    assert link and link.start() < panel.index("<details")
    # La que se mira sube con la vigente; las otras once quedan de historial.
    assert panel.count("rpt-replaced") == 11


@pytest.mark.django_db
def test_the_stages_are_open_only_while_something_is_pending(site, monkeypatch):
    pin_today_mid_month(monkeypatch)
    run, _created = ReportRun.freeze(PERIOD, "redactora")
    client = _client()

    assert '<details class="rpt-stages" open>' in _page(client)
    run.approve("jefatura")
    assert '<details class="rpt-stages">' in _page(client)
