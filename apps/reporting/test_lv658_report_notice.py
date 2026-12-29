"""LV-658: Dirección se entera del borrador y, el día 4, de que sigue sin aprobar."""

import smtplib
from datetime import date

import pytest
from django.core import mail
from django.core.management import CommandError, call_command
from django.utils.translation import gettext

from apps.compliance.test_lv267_digest_fallback import _director
from apps.core.models import JobRun
from apps.reporting.models import ReportRun

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _outbox(settings):
    settings.MAILERS = {
        "default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}
    }


def _today(monkeypatch, day):
    monkeypatch.setattr("django.utils.timezone.localdate", lambda *a, **k: day)


def _report(status=ReportRun.STATUS_DRAFT, revision=0):
    return ReportRun.objects.create(
        period=date(2026, 11, 1),
        revision=revision,
        status=status,
        generated_by="test",
    )


def _smtp_down(self, *args, **kwargs):
    raise smtplib.SMTPException("down")


class TestTheDraftIsReady:
    def test_direction_is_told(self):
        _director("direccion@example.test")

        call_command("generate_monthly_report", period="2026-08")

        [message] = mail.outbox
        assert message.to == ["direccion@example.test"]
        assert message.subject == gettext(
            "AeroControl · monthly report %(period)s draft ready"
        ) % {"period": "2026-08"}
        assert "?period=2026-08" in message.body

    def test_a_repeated_run_and_a_dry_run_stay_silent(self):
        _director("direccion@example.test")
        call_command("generate_monthly_report", period="2026-08", dry_run=True)
        assert mail.outbox == []

        call_command("generate_monthly_report", period="2026-08")
        call_command("generate_monthly_report", period="2026-08")

        assert len(mail.outbox) == 1

    def test_without_recipients_it_says_so(self):
        call_command("generate_monthly_report", period="2026-08")

        assert mail.outbox == []
        assert "sin destinatarios" in JobRun.objects.get().summary

    def test_an_smtp_failure_does_not_fail_the_job(self, monkeypatch):
        _director("direccion@example.test")
        monkeypatch.setattr("django.core.mail.EmailMessage.send", _smtp_down)

        call_command("generate_monthly_report", period="2026-08")

        run = JobRun.objects.get()
        assert run.result == JobRun.RESULT_OK
        assert "SMTPException" in run.summary


class TestTheReminderOnTheFourth:
    def test_a_draft_is_reminded(self, monkeypatch):
        _director("direccion@example.test")
        _report()
        _today(monkeypatch, date(2026, 12, 4))

        call_command("send_alert_digest")

        [message] = mail.outbox
        assert message.to == ["direccion@example.test"]
        assert message.subject == gettext(
            "AeroControl · monthly report %(period)s still not approved"
        ) % {"period": "2026-11"}
        assert "report reminder" in JobRun.objects.get().summary

    @pytest.mark.parametrize("day", [date(2026, 12, 3), date(2026, 12, 5)])
    def test_only_on_the_fourth(self, monkeypatch, day):
        _director("direccion@example.test")
        _report()
        _today(monkeypatch, day)

        call_command("send_alert_digest")

        assert mail.outbox == []

    def test_an_approved_report_is_not_reminded(self, monkeypatch):
        _director("direccion@example.test")
        _report(status=ReportRun.STATUS_APPROVED)
        _today(monkeypatch, date(2026, 12, 4))

        call_command("send_alert_digest")

        assert mail.outbox == []

    def test_dry_run_only_says_it(self, monkeypatch, capsys):
        _director("direccion@example.test")
        _report()
        _today(monkeypatch, date(2026, 12, 4))

        call_command("send_alert_digest", "--dry-run")

        assert mail.outbox == []
        assert "report reminder" in capsys.readouterr().out

    def test_an_smtp_failure_fails_the_job(self, monkeypatch):
        _director("direccion@example.test")
        _report()
        _today(monkeypatch, date(2026, 12, 4))
        monkeypatch.setattr("django.core.mail.EmailMessage.send", _smtp_down)

        with pytest.raises(CommandError):
            call_command("send_alert_digest")

        assert JobRun.objects.get().result == JobRun.RESULT_ERROR
