"""LV-658: avisos por correo del informe mensual a Dirección.

Sólo dicen que hay un borrador esperando firma, con su enlace: el contenido del
informe no viaja en el correo. Los destinatarios son los del grupo Dirección, los
mismos que reciben el resumen de las faenas sin responsable.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _

from apps.core.groups import direction_emails
from apps.core.mail import warn_undelivered_mail
from apps.reporting.models import ReportRun
from apps.reporting.views import previous_month

logger = logging.getLogger("aerocontrol.notifications")

#: El día del mes en que se recuerda un borrador sin aprobar (se emite el 5).
REMINDER_DAY = 4


def draft_awaiting_approval(today):
    """El borrador del mes cerrado que hay que recordar hoy, o `None`."""
    if today.day != REMINDER_DAY:
        return None
    latest = (
        ReportRun.objects.filter(period=previous_month(today), is_active=True)
        .order_by("-revision")
        .first()
    )
    if latest is None or latest.status != ReportRun.STATUS_DRAFT:
        return None
    return latest


def send_report_notice(command, report, *, reminder=False):
    """Envía el aviso. `False` si Dirección no tiene correos; SMTP se propaga."""
    recipients = direction_emails()
    if not recipients:
        logger.warning(
            "monthly_report_notice_no_recipients",
            extra={"code": report.code, "reason": "no_direccion"},
        )
        return False
    period = f"{report.period:%Y-%m}"
    if reminder:
        subject = _("AeroControl · monthly report %(period)s still not approved")
    else:
        subject = _("AeroControl · monthly report %(period)s draft ready")
    context = {
        "reminder": reminder,
        "period": period,
        "code": report.code,
        "revision": report.revision,
        "url": f"{settings.SITE_BASE_URL}{reverse('monthly-report')}?period={period}",
    }
    warn_undelivered_mail(command)  # LV-119
    EmailMessage(
        subject=subject % {"period": period},
        body=render_to_string("reporting/email/report_draft.txt", context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
    ).send()
    logger.info(
        "monthly_report_notice_sent",
        extra={"code": report.code, "item_count": 1, "send_result": "sent"},
    )
    return True
