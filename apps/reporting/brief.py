"""LV-524: la primera hoja del Dato Ejecutivo (conclusión, cifras y qué resolver).

Todo sale **del payload** (el mismo del informe mensual, congelado o en vista previa):
nada se consulta al dibujar. Sólo `collect_linked_drones` toca la base, y se llama al
**armar** el payload.

Un payload sin la llave `linked_drones` es anterior a esta hoja y se dibuja con la
plantilla de siempre: los informes ya emitidos no cambian.
"""

from django.utils.translation import gettext as _, ngettext

from django.db.models import F

from apps.registry.models import Aircraft


def collect_linked_registrations(cutoff):
    """`{código de faena: [matrículas vinculadas al servicio]}`, registrados al corte.

    La misma definición que `selectors.linked_drones_count` (activas, no dadas de baja, de la
    empresa de la faena), en una consulta. Es de toda la organización (`view_reportrun` es el
    permiso que la gobierna).
    """
    rows = (
        Aircraft.objects.filter(
            is_active=True,
            cost_center__is_active=True,
            cost_center__tenant_id=F("tenant_id"),
            created_at__date__lte=cutoff,
        )
        .exclude(status__in=Aircraft.TERMINAL_STATUSES)
        .order_by("registration")
        .values_list("cost_center__code", "registration")
    )
    found = {}
    for code, registration in rows:
        found.setdefault(code, []).append(registration)
    return found


def collect_linked_drones(cutoff):
    """`{código de faena: drones vinculados al servicio}`, registrados al corte."""
    return {
        code: len(registrations)
        for code, registrations in collect_linked_registrations(cutoff).items()
    }


def _value(payload, key):
    return ((payload.get("kpis") or {}).get(key) or {}).get("value")


def brief_sheet(payload):
    """`{conclusion, rows, others, total_drones, todo}` para la plantilla."""
    linked = payload.get("linked_drones") or {}
    centres = payload.get("cost_centres") or []
    rows = [{**row, "drones": linked.get(row["code"], 0)} for row in centres]
    listed = {row["code"] for row in centres}
    others = [(code, n) for code, n in sorted(linked.items()) if code not in listed]
    return {
        "rows": rows,
        "others": others,
        "total_drones": sum(linked.values()),
        "todo": _todo(payload),
        "conclusion": _conclusion(payload),
    }


#: Las hojas del payload que piden algo, en orden de urgencia.
TODO_KEYS = (
    ("insurance_lapsed", "critical"),
    ("credentials_lapsed", "critical"),
    ("permits_expiring_30d", "warning"),
    ("insurance_missing", "warning"),
    ("credentials_missing", "warning"),
)


def _line(key, count):
    """La frase de cada asunto, concordada con su número (LV-161)."""
    text = {
        "insurance_lapsed": lambda: ngettext(
            "Renew the JAC insurance: %(count)s aircraft expired.",
            "Renew the JAC insurance: %(count)s aircraft expired.",
            count,
        ),
        "credentials_lapsed": lambda: ngettext(
            "Renew the DGAC credential: %(count)s operator expired.",
            "Renew the DGAC credential: %(count)s operators expired.",
            count,
        ),
        "permits_expiring_30d": lambda: ngettext(
            "Renew flight permits: %(count)s expires within 30 days.",
            "Renew flight permits: %(count)s expire within 30 days.",
            count,
        ),
        "insurance_missing": lambda: ngettext(
            "Enter the JAC insurance date: %(count)s aircraft without it.",
            "Enter the JAC insurance date: %(count)s aircraft without it.",
            count,
        ),
        "credentials_missing": lambda: ngettext(
            "Enter the DGAC credential date: %(count)s operator without it.",
            "Enter the DGAC credential date: %(count)s operators without it.",
            count,
        ),
        "unreported": lambda: ngettext(
            "Report to the DGAC: %(count)s incident not reported.",
            "Report to the DGAC: %(count)s incidents not reported.",
            count,
        ),
    }[key]()
    return text % {"count": count}


def _todo(payload):
    todo = [
        {"level": level, "text": _line(key, _value(payload, key))}
        for key, level in TODO_KEYS
        if _value(payload, key)
    ]
    unreported = sum(
        1 for row in payload.get("incidents") or [] if not row.get("reported_to_dgac")
    )
    if unreported:
        todo.insert(0, {"level": "critical", "text": _line("unreported", unreported)})
    return todo


def _conclusion(payload):
    """Nunca en verde sin algo que medir: sin permisos vigentes es «sin datos»."""
    todo = _todo(payload)
    critical = [item for item in todo if item["level"] == "critical"]
    unknown = [key for key, _level in TODO_KEYS if _value(payload, key) is None]
    in_force = _value(payload, "permits_in_force")
    detail = ""
    if in_force is not None:
        detail = _("Flight permits in force at the cut-off date: %(count)s.") % {
            "count": in_force
        }
    if critical:
        level = "critical"
        headline = ngettext(
            "Action required: %(count)s matter to resolve now.",
            "Action required: %(count)s matters to resolve now.",
            len(critical),
        ) % {"count": len(critical)}
    elif todo:
        level = "warning"
        headline = ngettext(
            "Attention: %(count)s matter to follow up.",
            "Attention: %(count)s matters to follow up.",
            len(todo),
        ) % {"count": len(todo)}
    elif not in_force or unknown:
        level = "nodata"
        headline = _("No data: there is not enough information to conclude.")
    else:
        level = "ok"
        headline = _("No expired or expiring items in the period.")
    return {"level": level, "headline": headline, "detail": detail}
