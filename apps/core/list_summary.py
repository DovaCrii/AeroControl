"""LV-512/LV-515: la línea de resumen de las tablas compactas (total y filtros quitables)."""

from datetime import date

from django.utils.translation import gettext as _
from django.utils.translation import ngettext

# Filtro que es una fecha: se muestra DD-MM-AAAA.
DATE = "date"


def total_records(count):
    return ngettext("%(counter)s record", "%(counter)s records", count) % {
        "counter": count
    }


def _shown_value(raw, choices):
    """El texto del filtro, o `None` si ese valor no filtra (desconocido o el de partida)."""
    if not raw:
        return None
    if choices is None:
        return raw
    if choices == DATE:
        try:
            return date.fromisoformat(raw).strftime("%d-%m-%Y")
        except ValueError:
            return raw
    return {str(value): label for value, label in choices}.get(raw)


def active_filters(params, specs):
    """Cada filtro puesto, con la URL que quita sólo ese.

    `specs` son `(parámetro, rótulo, opciones)`: opciones `None` (texto libre), `DATE` o
    pares `(valor, texto)`. Los rótulos de centro de costo salen de las opciones que la
    vista ya acotó por empresa, así que un id ajeno no se nombra.
    """
    result = []
    for key, label, choices in specs:
        value = _shown_value(params.get(key, ""), choices)
        if value is None:
            continue
        query = params.copy()
        for drop in (key, "page", "export", "view"):
            query.pop(drop, None)
        # Vacíos fuera: el formulario manda todos sus campos, también los sin usar.
        for name in [n for n in query if not any(query.getlist(n))]:
            query.pop(name)
        result.append(
            {
                "key": key,
                "label": label,
                "value": value,
                "url": f"?{query.urlencode()}",
            }
        )
    return result


def list_summary(context, params, specs, more=(), total=None):
    """Agrega al contexto lo que dibujan `_list_summary.html` y «Más filtros».

    `more` son los parámetros escondidos tras «Más filtros»: su contador.
    """
    chips = active_filters(params, specs)
    if total is None:
        page = context.get("page_obj")
        count = page.paginator.count if page else len(context.get("objects") or [])
        total = total_records(count)
    context["summary_total"] = total
    context["active_filters"] = chips
    context["more_filters_count"] = sum(1 for chip in chips if chip["key"] in more)


def cost_center_choices(centres, unassigned=False):
    """Opciones `(id, código)` para nombrar el centro de costo filtrado."""
    choices = [(str(centre.pk), centre.code) for centre in centres]
    if unassigned:
        choices.append(("none", _("Unassigned")))
    return choices
