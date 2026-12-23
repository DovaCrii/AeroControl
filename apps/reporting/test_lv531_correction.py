"""`LV-531`: «Emitir revisión N+1» sobre un informe mensual aprobado."""

from datetime import date

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.core.models import AuditEvent
from apps.core.testing import login_as, pin_today_mid_month
from apps.registry.models import CostCenter
from apps.reporting.models import ReportRun

PERIOD = date(2026, 8, 1)
ES = {"HTTP_ACCEPT_LANGUAGE": "es"}
REASON = "Faltaba registrar un permiso de la faena."
FINDING = {"severity": "warning", "title": "Cobertura", "text": "Texto de prueba."}


@pytest.fixture
def site(db):
    return CostCenter.objects.create(code="CC900", name="Faena", operates_flights=True)


@pytest.fixture
def approved(site):
    run, _created = ReportRun.freeze(PERIOD, "redactora")
    run.findings = [FINDING]
    run.period_note = "Observación de prueba."
    run.save()
    run.approve("jefatura")
    return run


def _client():
    return login_as("view_reportrun", "add_reportrun", "change_reportrun")


def _url(run):
    return reverse("monthly-report-revision", args=[run.pk])


def _page(client):
    return client.get(
        reverse("monthly-report"), {"period": "2026-08"}, **ES
    ).content.decode()


def _snapshot(run):
    return ReportRun.objects.filter(pk=run.pk).values().get()


@pytest.mark.django_db
def test_the_button_creates_the_next_draft_and_leaves_the_approved_one_alone(approved):
    before = _snapshot(approved)
    client = _client()

    response = client.post(_url(approved), {"reason": REASON}, **ES)

    assert response.status_code == 302
    assert _snapshot(approved) == before
    draft = ReportRun.objects.get(period=PERIOD, revision=1)
    assert draft.status == ReportRun.STATUS_DRAFT
    assert draft.generated_by == client.user.username
    assert draft.payload["meta"]["correction_reason"] == REASON
    assert draft.payload["meta"]["cutoff"] == "2026-08-31"
    assert draft.findings == [FINDING]
    assert draft.period_note == "Observación de prueba."
    event = AuditEvent.objects.filter(object_id=str(draft.pk)).get()
    assert event.action == "create"
    assert event.metadata["reason"] == REASON
    assert event.metadata["corrects_revision"] == 0


@pytest.mark.django_db
def test_approving_the_correction_supersedes_the_previous_one_and_audits_it(approved):
    client = _client()
    client.post(_url(approved), {"reason": REASON})
    draft = ReportRun.objects.get(period=PERIOD, revision=1)

    client.post(reverse("monthly-report-approve", args=[draft.pk]))

    approved.refresh_from_db()
    draft.refresh_from_db()
    assert draft.status == ReportRun.STATUS_APPROVED
    assert approved.status == ReportRun.STATUS_SUPERSEDED
    assert approved.approved_by == "jefatura"
    assert AuditEvent.objects.filter(object_id=str(approved.pk)).exists()


@pytest.mark.django_db
def test_the_figures_are_those_of_today(approved):
    CostCenter.objects.create(code="CC901", name="Otra", operates_flights=True)
    old_total = len(approved.payload["cost_centres"])

    draft = approved.issue_correction("redactora", REASON)

    assert len(draft.payload["cost_centres"]) == old_total + 1
    approved.refresh_from_db()
    assert len(approved.payload["cost_centres"]) == old_total


@pytest.mark.django_db
def test_a_second_open_draft_is_refused(approved):
    client = _client()
    client.post(_url(approved), {"reason": REASON})

    response = client.post(_url(approved), {"reason": REASON}, follow=True, **ES)

    assert ReportRun.objects.filter(period=PERIOD).count() == 2
    assert "Ya existe una revisión posterior" in response.content.decode()


@pytest.mark.django_db
def test_a_draft_cannot_be_corrected(site):
    run, _created = ReportRun.freeze(PERIOD, "redactora")

    with pytest.raises(ValidationError):
        run.issue_correction("redactora", REASON)

    assert ReportRun.objects.count() == 1


@pytest.mark.django_db
def test_an_open_month_cannot_be_corrected(site, monkeypatch):
    today = pin_today_mid_month(monkeypatch)
    period = today.replace(day=1)
    run, _created = ReportRun.freeze(
        period, "redactora", early_cutoff=today, reason=REASON
    )
    run.approve("jefatura")

    with pytest.raises(ValidationError):
        run.issue_correction("redactora", REASON)

    assert ReportRun.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize("reason", ["", "corto", "   "])
def test_the_reason_is_mandatory(approved, reason):
    response = _client().post(_url(approved), {"reason": reason})

    assert response.status_code == 200
    assert ReportRun.objects.count() == 1
    with pytest.raises(ValidationError):
        approved.issue_correction("redactora", reason)


@pytest.mark.django_db
def test_a_get_only_asks_for_the_reason_and_confirmation(approved):
    response = _client().get(_url(approved), **ES)

    html = response.content.decode()
    assert response.status_code == 200
    assert "data-confirm=" in html and "Emitir revisión 1" in html
    assert ReportRun.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "codenames",
    [
        ("view_reportrun",),
        ("view_reportrun", "add_reportrun"),
        ("view_reportrun", "change_reportrun"),
    ],
)
def test_without_both_permissions_it_is_forbidden_and_hidden(approved, codenames):
    client = login_as(*codenames)

    assert client.get(_url(approved)).status_code == 403
    assert client.post(_url(approved), {"reason": REASON}).status_code == 403
    assert _url(approved) not in _page(client)
    assert ReportRun.objects.count() == 1


@pytest.mark.django_db
def test_the_screen_shows_the_button_then_the_reason_and_never_prints_it(approved):
    client = _client()
    html = _page(client)
    assert _url(approved) in html and "Emitir revisión 1" in html

    client.post(_url(approved), {"reason": REASON})
    html = _page(client)

    screen, printed = html.split('<div class="rpt-doc">')
    assert REASON in screen and "Cifras recalculadas el " in screen
    assert f"{timezone.localdate():%d-%m-%Y}" in screen
    assert REASON not in printed
    assert "/revision/" not in screen


@pytest.mark.django_db
def test_the_command_force_still_works_on_top(approved):
    approved.issue_correction("redactora", REASON)

    call_command("generate_monthly_report", period="2026-08", force=True)

    drafts = ReportRun.objects.filter(status=ReportRun.STATUS_DRAFT)
    assert [run.revision for run in drafts] == [2]


def test_only_compliance_and_administrator_get_it(db):
    call_command("bootstrap_roles")

    holders = Permission.objects.get(codename="change_reportrun").group_set.all()

    assert sorted(group.name for group in holders) == ["Administrator", "Compliance"]
