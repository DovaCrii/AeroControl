import logging
import smtplib

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.compliance.digest import (
    BUCKETS,
    archived_centers_with_active_dependents,
    build_digest,
    cost_centers_to_notify,
)
from apps.core.groups import direction_emails
from apps.core.jobs import record_job_run
from apps.core.mail import send_verb, warn_undelivered_mail
from apps.reporting.notices import draft_awaiting_approval, send_report_notice

logger = logging.getLogger("aerocontrol.notifications")

BUCKET_TITLES = {
    # Distinct from the "Overdue" badge in the alert list: this labels a section
    # of several items, so it needs plural wording of its own.
    "overdue": (_("Already expired"), "#c0392b"),
    "due_7": (_("Due within 7 days"), "#a8440a"),
    "due_15": (_("Due within 15 days"), "#7a4a00"),
    "due_30": (_("Due within 30 days"), "#2a7f78"),
}


class Command(BaseCommand):
    help = (
        "Email each cost center's responsible person (operator or external "
        "contact) a summary of documents and qualifications expiring within "
        "30 days, grouped by urgency."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print what would be sent without sending any email.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        with record_job_run("send_alert_digest") as run:
            # LV-658: antes de los resúmenes, porque `_run` levanta si falló algún
            # envío y el recordatorio no puede perderse por eso.
            reminded, reminder_error = self._remind_report(dry_run)
            sent, skipped, items = self._run(dry_run)
            # LV-119: `mailed` sólo si de verdad se compuso correo. Un día sin
            # vencimientos no envía nada, y marcarlo "no enviado" sería mentir
            # en la otra dirección.
            run["mailed"] = bool(sent or reminded) and not dry_run
            run["summary"] = (
                f"{'[dry-run] ' if dry_run else ''}"
                f"{sent} digests, {items} items, {skipped} skipped"
                f"{', report reminder' if reminded else ''}"
            )
            if reminder_error:
                raise CommandError(
                    f"The report reminder failed to send ({reminder_error}); "
                    f"{sent} digests sent."
                )
        self.stdout.write(
            self.style.SUCCESS(
                f"{send_verb(dry_run)} {sent} digests "
                f"({items} items); skipped {skipped} cost centers."
            )
        )

    def _remind_report(self, dry_run):
        """LV-658: (se envió el recordatorio, nombre del error de envío o "")."""
        report = draft_awaiting_approval(timezone.localdate())
        if report is None:
            return False, ""
        if dry_run:
            self.stdout.write(f"[dry-run] report reminder: {report.code}")
            return False, ""
        try:
            sent = send_report_notice(self, report, reminder=True)
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("report_reminder_failed", extra={"reason": type(exc).__name__})
            return False, type(exc).__name__
        if not sent:
            self.stdout.write(
                self.style.WARNING(
                    f"{report.code} is still a draft but the Dirección group has no "
                    "email; reminder not sent."
                )
            )
        return sent, ""

    def _run(self, dry_run):
        today = timezone.localdate()
        sent = skipped = total_items = 0
        failed = []
        # Archived centers fall out of the loop below by design, but falling
        # out silently while they still have active operators or aircraft is a
        # compliance blind spot: their documents stop being watched with no
        # trace. Report it every run until the dependents are reassigned.
        for center, operators, aircraft in archived_centers_with_active_dependents():
            logger.warning(
                "digest_archived_center_with_dependents",
                extra={
                    "recipient": "",
                    "item_count": operators + aircraft,
                    "send_result": "skipped",
                    "reason": "archived_cost_center_with_active_dependents",
                },
            )
            self.stdout.write(
                self.style.WARNING(
                    f"{center.code} is archived but still has {operators} active "
                    f"operator(s) and {aircraft} active aircraft: their expiries "
                    "are not being watched. Reassign them or restore the center."
                )
            )
        # LV-267: quien no tiene responsable no se queda sin aviso. En producción
        # 11 de 15 faenas estaban así, incluidas las dos que vencían esa semana, y
        # el resumen las saltaba: la función existía y no llegaba a nadie. El
        # respaldo es el grupo Dirección, el mismo que ya recibe lo de
        # infraestructura. Una sola consulta, no una por faena.
        fallback = direction_emails()
        # LV-658: el último es `None`, lo que no tiene faena (drones y operadores sin
        # centro de costo). Ningún resumen por faena lo lleva, así que va sólo a
        # Dirección y sin repetir nada.
        for cost_center in [*cost_centers_to_notify(), None]:
            buckets = build_digest(
                cost_center, today=today, without_cost_center=cost_center is None
            )
            item_count = sum(len(items) for items in buckets.values())
            if not item_count:
                continue
            responsible = cost_center.notification_email if cost_center else None
            recipients = [responsible] if responsible else fallback
            unassigned = cost_center is not None and not responsible
            code = cost_center.code if cost_center else "no cost center"
            recipient = ", ".join(recipients)
            if not recipients:
                skipped += 1
                # Reaching nobody is an operational gap, not a crash: report it
                # and keep going so the other cost centers still get their mail.
                logger.warning(
                    "digest_recipient_missing",
                    extra={
                        "recipient": "",
                        "item_count": item_count,
                        "send_result": "skipped",
                        "reason": "no_reachable_responsible",
                    },
                )
                self.stdout.write(
                    self.style.WARNING(
                        f"{code}: {item_count} expiring items but no "
                        "reachable responsible operator or contact, and the "
                        "Dirección group has no email either; skipped."
                    )
                )
                continue

            context = self._context(cost_center, buckets, item_count)
            context["unassigned"] = unassigned
            if cost_center:
                subject = _("AeroControl · expiry summary for %(center)s") % {
                    "center": cost_center.name
                }
            else:
                subject = _("AeroControl · expiries without a cost center")
            if dry_run:
                self.stdout.write(
                    f"[dry-run] {recipient} <- {code}: {item_count} items"
                    f"{' (fallback)' if unassigned else ''}"
                )
            else:
                # LV-119: antes del primer envío, no después -- puesto al final
                # quedaría debajo del volcado del propio correo cuando el
                # backend es el de consola, que es el único caso en que importa.
                warn_undelivered_mail(self)
                message = EmailMultiAlternatives(
                    subject=subject,
                    body=render_to_string("compliance/email/alert_digest.txt", context),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=recipients,
                )
                message.attach_alternative(
                    render_to_string("compliance/email/alert_digest.html", context),
                    "text/html",
                )
                try:
                    message.send()
                except (smtplib.SMTPException, OSError) as exc:
                    # LV-418: one center's SMTP failure must not cut the mail of
                    # the rest. Center code and error type only: no recipients.
                    failed.append(code)
                    logger.error(
                        "digest_send_failed",
                        extra={
                            "recipient": "",
                            "item_count": item_count,
                            "send_result": "failed",
                            "reason": type(exc).__name__,
                            "cost_center": code,
                        },
                    )
                    self.stdout.write(
                        self.style.ERROR(
                            f"{code}: the digest could not be sent "
                            f"({type(exc).__name__})."
                        )
                    )
                    continue
            sent += 1
            total_items += item_count
            # Recipient and counts only: the digest body is never logged.
            logger.info(
                "digest_sent",
                extra={
                    "recipient": recipient,
                    "item_count": item_count,
                    "send_result": "dry_run" if dry_run else "sent",
                },
            )
        if failed:
            # The job ends in error so the watchdog sees it; the other centers
            # were already mailed above.
            raise CommandError(
                f"{len(failed)} digest(s) failed to send ({', '.join(failed)}); "
                f"{sent} sent."
            )
        return sent, skipped, total_items

    @staticmethod
    def _context(cost_center, buckets, item_count):
        groups = []
        for key, _bound in BUCKETS:
            title, color = BUCKET_TITLES[key]
            groups.append(
                {"key": key, "title": title, "color": color, "items": buckets[key]}
            )
        return {
            "cost_center": cost_center,
            "groups": groups,
            "item_count": item_count,
            "base_url": settings.SITE_BASE_URL,
        }
