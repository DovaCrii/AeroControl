"""LV-658: el borrador del informe mensual se vigila por mes calendario.

Con la antigüedad de 35 días, un día 1 sin borrador se avisaba recién el mes
siguiente. Desde el día 2 (hora local) tiene que haber una corrida correcta y real
del mes; las `--dry-run` no cuentan.
"""

from datetime import datetime

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.core.jobs import job_health
from apps.core.models import JobRun

pytestmark = pytest.mark.django_db

COMMAND = "generate_monthly_report"


def _local(*args):
    return timezone.make_aware(datetime(*args))


def _run(when, *, summary="congelado", result=JobRun.RESULT_OK):
    JobRun.objects.create(
        command=COMMAND,
        started_at=when,
        finished_at=when,
        result=result,
        summary=summary,
    )


def _row(monkeypatch, now):
    monkeypatch.setattr("apps.core.jobs.timezone.now", lambda: now)
    return next(r for r in job_health() if r["command"] == COMMAND)


def test_on_january_first_december_is_enough(monkeypatch):
    _run(_local(2026, 12, 1, 3, 30))

    assert not _row(monkeypatch, _local(2027, 1, 1, 9))["stale"]


def test_on_january_second_december_is_not_enough(monkeypatch):
    _run(_local(2026, 12, 1, 3, 30))

    assert _row(monkeypatch, _local(2027, 1, 2, 0, 5))["stale"]


def test_a_failed_run_does_not_count(monkeypatch):
    _run(_local(2027, 1, 1, 3, 30), result=JobRun.RESULT_ERROR)

    row = _row(monkeypatch, _local(2027, 1, 2, 9))

    assert row["stale"] and row["result"] == JobRun.RESULT_ERROR


def test_a_dry_run_neither_counts_nor_hides_the_error(monkeypatch):
    _run(_local(2027, 1, 1, 3, 30), result=JobRun.RESULT_ERROR)
    _run(_local(2027, 1, 1, 10), summary="[dry-run] Se congelaría 2026-12")

    row = _row(monkeypatch, _local(2027, 1, 2, 9))

    assert row["stale"] and row["result"] == JobRun.RESULT_ERROR


def test_a_real_run_followed_by_an_error_still_covers_the_month(monkeypatch):
    _run(_local(2027, 1, 1, 3, 30))
    _run(_local(2027, 1, 3, 3, 30), result=JobRun.RESULT_ERROR)

    assert not _row(monkeypatch, _local(2027, 1, 4, 9))["stale"]


def test_already_exists_counts(monkeypatch):
    _run(_local(2027, 1, 1, 3, 30), summary="INF rev. 0 ya existe (Borrador).")

    assert not _row(monkeypatch, _local(2027, 1, 20, 9))["stale"]


def test_a_dry_run_over_an_existing_report_is_marked(monkeypatch):
    call_command(COMMAND, period="2026-08")

    call_command(COMMAND, period="2026-08", dry_run=True)

    latest = JobRun.objects.filter(command=COMMAND).order_by("-started_at").first()
    assert latest.summary.startswith("[dry-run] ")
