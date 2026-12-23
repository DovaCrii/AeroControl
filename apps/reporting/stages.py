"""`LV-528`: las etapas de un borrador del informe mensual, para dibujarlas en pantalla.

Puro: recibe el `ReportRun` (o `None`) y los avisos ya agrupados (`checks`), sin consultas ni
reglas nuevas. No decide nada: aprobar sigue siendo `ReportRun.approve`.
"""

from django.utils.timezone import localtime
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from apps.reporting.checks import FIGURES, OTHER, WRITING
from apps.reporting.forms import MAX_FINDINGS

DONE, CURRENT, TODO = "done", "current", "todo"

#: El rol que redacta y aprueba (`bootstrap_roles`: el único con `change_reportrun`).
WRITER_ROLE = "Compliance"


def report_stages(run, grouped, no_data=0):
    """`grouped` es lo de `grouped_pre_issue_warnings`; `no_data`, campos sin dato al corte."""
    approved = run is not None and not run.is_editable
    written = run is not None and bool(run.findings or run.period_note or run.actions)
    if no_data:
        # El aviso que la cabecera daba junto al estado: ahora es un recordatorio más.
        text = ngettext(
            "%(counter)s field had no data at the cutoff.",
            "%(counter)s fields had no data at the cutoff.",
            no_data,
        ) % {"counter": no_data}
        grouped = [*grouped, (OTHER, text, None)]
    counts = {
        group: sum(1 for name, _text, _target in grouped if name == group)
        for group in (FIGURES, WRITING, OTHER)
    }

    steps = [
        _step("preview", _("Preview"), CURRENT if run is None else DONE),
        _step("frozen", _("Frozen draft"), TODO if run is None else DONE),
        _step("writing", _("Writing"), TODO),
        _step("review", _("Pre-issue review"), TODO),
        # Un borrador reemplazado tampoco se edita, pero nunca se aprobó.
        _step("approved", _("Approved"), DONE if run and run.approved_at else TODO),
    ]
    if run is not None:
        frozen = steps[1]
        frozen["details"] = [
            _("Revision %(number)s") % {"number": run.revision},
            f"{localtime(run.created_at):%d-%m-%Y}",
            run.generated_by,
        ]
        writing = steps[2]
        writing["details"] = [
            _("Findings %(count)s/%(max)s")
            % {"count": len(run.findings or []), "max": MAX_FINDINGS},
            _("Observation written") if run.period_note else _("Observation pending"),
            ngettext("%(count)s action", "%(count)s actions", len(run.actions or []))
            % {"count": len(run.actions or [])},
        ]
        writing["state"] = DONE if approved or written else CURRENT
        review = steps[3]
        review["state"] = DONE if approved else (CURRENT if written else TODO)
    if run is not None and run.approved_at:
        steps[4]["details"] = [
            f"{localtime(run.approved_at):%d-%m-%Y}",
            run.approved_by,
        ]
    if not approved:
        total = sum(counts.values())
        steps[3]["details"] = [
            ngettext("%(count)s notice", "%(count)s notices", total) % {"count": total}
        ]

    def items(group):
        return [
            {
                "text": text,
                "anchor": target if target is not None and ":" not in target else None,
                "centre": target.split(":", 1)[1]
                if target and target.startswith("centre:")
                else "",
            }
            for name, text, target in grouped
            if name == group
        ]

    checks = [
        {
            "key": key,
            "title": title,
            "severity": severity,
            "icon": icon,
            "count": counts[key],
            "items": items(key),
        }
        for key, title, severity, icon in (
            (FIGURES, _("Figures that do not add up"), _("Does not add up"), "✕"),
            (WRITING, _("Writing pending"), _("To write or review"), "✎"),
            (OTHER, _("Reminders"), _("Reminder"), "ℹ"),
        )
    ]
    if approved:
        primary = "print"
    elif run is None:
        primary = "freeze"
    else:
        primary = "approve" if written else "write"

    return {
        "steps": steps,
        "approved": approved,
        "checks": checks,
        "primary": primary,
        "next": _next_step(run, approved),
    }


def _step(key, label, state):
    return {"key": key, "label": label, "state": state, "details": []}


def _next_step(run, approved):
    """Quién sigue: el rol, nunca personas."""
    if run is not None and run.status == run.STATUS_SUPERSEDED:
        return _("A later revision replaced this one: it is read only.")
    if approved:
        return _(
            "Nothing is pending: the report is an issued document and is not edited."
        )
    if run is None:
        return _("Role %(role)s: freeze the period as a draft.") % {"role": WRITER_ROLE}
    return _("Role %(role)s: write, review the notices and approve.") % {
        "role": WRITER_ROLE
    }
