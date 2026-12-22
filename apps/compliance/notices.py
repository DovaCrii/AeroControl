"""LV-509: el aviso formal de una o varias alertas, para copiarlo y pegarlo en Outlook.

Sólo arma texto: no envía correo, no genera PDF y no escribe nada. Usa únicamente lo que la
alerta ya tiene (regla, registro vigilado, fecha congelada, dueño y centro de costo); **no**
incluye `message`, `notes` ni datos de contacto.
"""

import base64
import re
from functools import lru_cache
from pathlib import Path

from django.contrib.staticfiles import finders
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

LOGO_STATIC_PATH = "img/brand-ld/LD_movil_claro.png"

# Tope de alertas por aviso: más que eso no es un correo que alguien lea.
MAX_NOTICE_ALERTS = 50

# Correos y RUT que un título o nombre escrito a mano pudiera traer.
_PRIVATE_PATTERNS = (
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b"),
)

# (modelo, campo vigilado) -> (qué vence, acción requerida).
_SUBJECTS = {
    ("registry.aircraft", "insurance_expiry"): (
        gettext_lazy("JAC insurance"),
        gettext_lazy(
            "Renew the JAC insurance and upload the new policy to AeroControl."
        ),
    ),
    ("registry.operator", "credential_expiry"): (
        gettext_lazy("DGAC credential"),
        gettext_lazy("Renew the DGAC credential and update its expiry in AeroControl."),
    ),
    ("registry.qualification", "expiry_date"): (
        gettext_lazy("Qualification"),
        gettext_lazy("Renew the qualification and record it in AeroControl."),
    ),
    ("registry.knowledgeassessment", "expires_on"): (
        gettext_lazy("Knowledge assessment"),
        gettext_lazy("Take the knowledge assessment again and record the result."),
    ),
    ("compliance.document", "expiry_date"): (
        gettext_lazy("Document"),
        gettext_lazy(
            "Obtain the renewed document and upload it as the new version in AeroControl."
        ),
    ),
    ("operations.flightpermission", "valid_until"): (
        gettext_lazy("Flight permit"),
        gettext_lazy(
            "Request the renewal of the flight permit if the operation continues."
        ),
    ),
    ("maintenance.maintenancerecord", "scheduled_date"): (
        gettext_lazy("Maintenance"),
        gettext_lazy("Schedule the maintenance and record it in AeroControl."),
    ),
    ("compliance.monthlycompliancereview", "status"): (
        gettext_lazy("Monthly compliance review"),
        gettext_lazy("Complete the monthly review of the cost center."),
    ),
    ("compliance.missionreview", "due_on"): (
        gettext_lazy("Mission review"),
        gettext_lazy("Review the mission record and mark it in AeroControl."),
    ),
}


def _clean(value):
    """Una sola línea y sin correos ni RUT."""
    text = " ".join(str(value or "").split())
    for pattern in _PRIVATE_PATTERNS:
        text = pattern.sub("…", text)
    return text


def person_name(user):
    """Nombre completo; si no hay, el usuario, salvo que éste sea un correo."""
    if user is None:
        return ""
    name = " ".join(user.get_full_name().split())
    if name:
        return name
    return "" if "@" in user.username else user.username


@lru_cache(maxsize=1)
def logo_data_uri():
    """El PNG del membrete como data URI (Outlook no admite SVG ni rutas relativas)."""
    path = finders.find(LOGO_STATIC_PATH)
    if not path:
        return ""
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _situation(due, today):
    if due is None:
        return _("Pending; no expiry date is recorded."), ""
    days = (due - today).days
    if days > 0:
        return (
            ngettext(
                "About to expire: %(days)s day left.",
                "About to expire: %(days)s days left.",
                days,
            )
            % {"days": days},
            "due",
        )
    if days == 0:
        return _("Expires today."), "due"
    return (
        ngettext("Overdue by %(days)s day.", "Overdue by %(days)s days.", -days)
        % {"days": -days},
        "overdue",
    )


def _item(alert, cost_center, today):
    rule = alert.alert_rule
    subject = alert.content_object
    key = f"{alert.content_type.app_label}.{alert.content_type.model}"
    known = _SUBJECTS.get((key, rule.field_to_watch))
    if known:
        what, action = str(known[0]), str(known[1])
    else:
        what = _clean(rule.name)
        action = _("Review the record in AeroControl and bring it up to date.")

    if subject is None:
        entity = _("Record unavailable")
    elif key in ("compliance.monthlycompliancereview", "compliance.missionreview"):
        # Su `__str__` arrastra el `__str__` del centro de costo, con el responsable.
        when = getattr(subject, "period", None) or subject.mission_date
        entity = f"{subject.cost_center.code} · {when:%d-%m-%Y}"
    else:
        entity = _clean(subject)
    if key == "compliance.document" and subject is not None and known:
        what = _("Document: %(type)s") % {"type": _clean(subject.doc_type.name)}

    center = ""
    if cost_center is not None:
        center = " - ".join(
            part for part in (cost_center.code, _clean(cost_center.name)) if part
        )
    due = alert.triggering_date
    situation, tone = _situation(due, today)
    return {
        "what": what,
        "entity": entity,
        "cost_center": center,
        "cost_center_code": cost_center.code if cost_center else "",
        "due": due,
        "due_text": due.strftime("%d-%m-%Y") if due else "",
        "situation": situation,
        "tone": tone,
        "rule": _clean(rule.name),
        "action": action,
    }


def build_notice(alerts, cost_centers, user, today):
    """El aviso de `alerts` (ya acotadas y ordenadas). `None` si no hay ninguna."""
    alerts = list(alerts)
    if not alerts:
        return None
    items = [
        _item(a, cost_centers.get((a.content_type_id, a.object_id)), today)
        for a in alerts
    ]
    single = len(items) == 1

    owners = {a.assigned_to_id for a in alerts}
    owner = person_name(alerts[0].assigned_to) if len(owners) == 1 else ""
    greeting = (
        _("Dear %(name)s:") % {"name": owner} if owner else _("Dear administrator:")
    )

    if single:
        item = items[0]
        parts = [
            item["what"],
            item["entity"],
            item["cost_center_code"],
            item["due_text"],
        ]
        intro = _("We are writing to inform you of the following pending expiry.")
    else:
        codes = {item["cost_center_code"] for item in items}
        dates = [item["due"] for item in items if item["due"]]
        parts = [
            _("%(count)s pending items") % {"count": len(items)},
            codes.pop() if len(codes) == 1 else _("Several cost centers"),
            min(dates).strftime("%d-%m-%Y") if dates else "",
        ]
        intro = _("We are writing to inform you of the following pending items.")
    subject = "[AeroControl] " + " · ".join(part for part in parts if part)

    notice = {
        "subject": subject,
        "single": single,
        "items": items,
        "greeting": greeting,
        "intro": intro,
        "reply": _(
            "Please reply to this message with the person responsible, the action to "
            "be taken and the committed date."
        ),
        "closing": _("Kind regards,"),
        "signature": [
            line
            for line in (
                person_name(user),
                "Levantamiento Digital",
                _("Reality Capture and Modelling"),
            )
            if line
        ],
    }
    notice["text"] = _plain_text(notice)
    return notice


def _plain_text(notice):
    lines = ["Levantamiento Digital", "", notice["greeting"], "", notice["intro"]]
    for number, item in enumerate(notice["items"], 1):
        lines.append("")
        head = f"{item['what']}: {item['entity']}"
        lines.append(head if notice["single"] else f"{number}. {head}")
        if item["cost_center"]:
            lines.append(f"{_('Cost center')}: {item['cost_center']}")
        if item["due_text"]:
            lines.append(f"{_('Expiry')}: {item['due_text']}")
        lines.append(f"{_('Situation')}: {item['situation']}")
        lines.append(f"{_('Rule')}: {item['rule']}")
        lines.append(f"{_('Required action')}: {item['action']}")
    lines += ["", notice["reply"], "", notice["closing"], *notice["signature"]]
    return "\n".join(lines)
