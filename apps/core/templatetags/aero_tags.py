import re

from django import template
from django.db import models
from django.utils.translation import gettext as _, gettext_noop

from apps.core.detail_layout import ALWAYS_SHOWN, CODE_FIELDS, LAYOUTS, OTHER_GROUP
from apps.core.forms import translate_field_label

register = template.Library()

# LV-581: rótulos que la ficha arma del nombre del campo (sin `verbose_name`) y que
# por eso no los ve el extractor.
_FIELD_LABELS = (gettext_noop("Purpose legacy"),)

# Bookkeeping columns that mean nothing to an operator reading a record: the
# UUID, the audit timestamps, the archive flag and the tenancy key. They stay
# available in the Django admin.
TECHNICAL_FIELDS = frozenset(
    {"id", "created_at", "updated_at", "is_active", "tenant", "color_slot"}
)


@register.filter
def fields_detail(obj, exclude=""):
    """Return a list of dicts with label/value/type info for each model field.

    `exclude` (comma-separated field names) is for a field that a detail page
    replaced with something better -- e.g. Operator.authorizations (R5.8),
    superseded on the ficha by a real Qualification section. Distinct from
    TECHNICAL_FIELDS, which hides bookkeeping columns on every model; this is
    a per-page opt-out for one specific business field.
    """
    if not obj:
        return []
    excluded = TECHNICAL_FIELDS | {
        name.strip() for name in exclude.split(",") if name.strip()
    }
    result = []
    for field in obj._meta.fields:
        if field.name in excluded:
            continue
        raw = getattr(obj, field.name)
        is_boolean = isinstance(field, (models.BooleanField, models.NullBooleanField))
        is_choice = bool(getattr(field, "choices", None))
        is_date = isinstance(field, (models.DateField, models.DateTimeField))
        is_url = (
            isinstance(field, models.URLField) if hasattr(models, "URLField") else False
        )

        choice_value = None
        if is_choice and raw is not None:
            choice_value = dict(field.choices).get(raw, raw)

        url = ""
        if field.is_relation and raw is not None and hasattr(raw, "get_absolute_url"):
            url = raw.get_absolute_url()

        result.append(
            {
                "name": field.name,
                "url": url,
                "is_code": field.name in CODE_FIELDS,
                # Same normalise-then-translate path AeroModelForm uses for its
                # labels, so the detail page and the edit form agree instead of
                # showing English here and Spanish there.
                "label": _(translate_field_label(field.verbose_name)),
                "value": raw if raw is not None else "",
                "is_boolean": is_boolean,
                "is_choice": is_choice,
                "choice_value": choice_value,
                "is_date": is_date,
                "is_url": is_url,
            }
        )
    return result


@register.filter
def fields_grouped(obj, exclude=""):
    """Group `fields_detail` into cards per `detail_layout.LAYOUTS` (LV-450).

    Returns {"groups": [...], "empty": [labels]}. A field with a value appears
    in its group; an empty one is listed once in `empty` -- unless it is in
    ALWAYS_SHOWN, which stays in its card marked `is_empty`. A group with no
    fields to show is not drawn. Models without a layout return no groups.
    """
    layout = LAYOUTS.get(obj._meta.label_lower) if obj else None
    if layout is None:
        return {"groups": [], "empty": []}
    always = ALWAYS_SHOWN.get(obj._meta.label_lower, frozenset())
    by_name = {f["name"]: f for f in fields_detail(obj, exclude)}
    named = {name for _key, _label, names in layout for name in names}
    spec = list(layout) + [
        (OTHER_GROUP[0], OTHER_GROUP[1], tuple(n for n in by_name if n not in named))
    ]
    groups, empty = [], []
    for key, label, names in spec:
        shown = []
        for name in names:
            field = by_name.get(name)
            if field is None:
                continue
            is_empty = field["value"] in ("", None)
            if is_empty and name not in always:
                empty.append(field["label"])
                continue
            shown.append({**field, "is_empty": is_empty})
        if shown:
            groups.append({"key": key, "label": label, "fields": shown})
    return {"groups": groups, "empty": empty}


@register.filter
def model_verbose_name(obj):
    """Return the verbose name for a model instance or class."""
    if hasattr(obj, "_meta"):
        return obj._meta.verbose_name.title()
    return ""


@register.simple_tag
def model_verbose_name_plural(model):
    """Return the verbose name plural for a model class."""
    if hasattr(model, "_meta"):
        return model._meta.verbose_name_plural.title()
    return ""


@register.inclusion_tag("generic/_pagination.html", takes_context=True)
def render_pagination(context, page_obj):
    """Render pagination controls for a page object.

    LV-512: an inclusion tag renders with a fresh context, so without passing
    `request` along every page link lost the active filters.
    """
    return {"page_obj": page_obj, "request": context.get("request")}


@register.simple_tag(takes_context=True)
def pager_query(context):
    """The current query string without `page` (nor `export`), for page links."""
    request = context.get("request")
    if request is None:
        return ""
    query = request.GET.copy()
    for key in ("page", "export"):
        query.pop(key, None)
    return query.urlencode()


@register.inclusion_tag("generic/_worktable_th.html", takes_context=True)
def worktable_th(context, label, column="", align="", css=""):
    """UX-07/UX-09: a column header, with whatever the view lets it do.

    `column` is **the column's name**, and it does two separate jobs:

    - identity, for hiding it (`UX-09`). The name travels to the browser as
      `data-col`, and `worktable.js` copies it onto every cell in the column, so
      hiding needs no change in any row partial.
    - the sort key, **only if the view listed it** in `sortable_columns`.

    Splitting the two is what lets a column be hideable without being sortable:
    "Entidad" in the alert list is a generic relation with nothing to order by,
    and it is still one of the columns somebody would want out of the way.

    The allow-list lives in the view and never in the template: `?sort=` lands in
    `order_by`, and an unvalidated one there is a way to order by -- and so probe
    -- a related table nobody meant to expose.

    Degrades to a plain `<th>` when the column is not sortable, rather than
    drawing a link that does nothing.
    """
    sort = context.get("worktable_sort") or {}
    columns = sort.get("columns") or {}
    if not column or column not in columns:
        return {"label": label, "align": align, "css": css, "column": column, "url": ""}
    state = sort.get("column") == column and sort.get("direction") or ""
    # Clicking the column you are already on flips it; a fresh column starts
    # ascending, which is what every table on the planet does.
    nxt = "desc" if state == "asc" else "asc"
    return {
        "label": label,
        "align": align,
        "css": css,
        "column": column,
        "state": state,
        # `url_prefix`/`url_suffix` (opcionales; las listas no los ponen): un fragmento htmx
        # que se pinta dentro de OTRA página (la sección «Cumplimiento» del panel) necesita
        # que el enlace lleve su propia ruta —un `?sort=` suelto resolvería contra el panel— y
        # su ancla.
        "url": (
            f"{sort.get('url_prefix', '')}?{sort['base_query']}sort={column}&dir={nxt}"
            f"{sort.get('url_suffix', '')}"
        ),
    }


@register.filter
def as_datetime(value):
    """Una marca ISO como `datetime`, para poder darle formato.

    `UX-16`: el pronóstico guarda su hora de consulta en ISO porque viaja por la
    caché y por el payload de una revisión meteorológica, y la plantilla la
    dibuja en `Y-m-d H:i`. Sin esta conversión saldría el ISO crudo con su `T` y
    su zona, que en una tarjeta de una línea se lee como ruido.

    Vive acá y no en `report_leaf` —donde está su gemelo `as_date`— porque el
    clima no es parte del informe: ese módulo carga sólo en las cinco hojas.

    Devuelve el valor tal cual si no es una marca reconocible, en vez de
    reventar: quien llama está dibujando una tarjeta de contexto, y un
    pronóstico raro no puede tumbar la ficha del plan.
    """
    from datetime import datetime

    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value


# LV-303: la ilustración de una aeronave según su serie.
#
# Pedido del usuario (2026-10-13): que los drones se vean bien, no como siluetas simples. Hay un
# dibujo propio por serie en `static/img/aircraft/` y, **si la persona deja una foto con derecho
# de uso** en `static/img/equipment/<serie>.(webp|jpg|jpeg|png)`, esa foto manda. Nada de fotos
# de terceros va en el repositorio: ver `static/img/illustrations/README.md`.
AIRCRAFT_ART_SERIES = (
    "mavic",
    "matrice",
    "matrice-4",
    "matrice-400",
    "phantom",
    "elios",
    "dock",
    "gnss-base",
)
AIRCRAFT_PHOTO_EXTENSIONS = ("webp", "jpg", "jpeg", "png")


# LV-397: dibujos propios para los equipos que la flota tiene o va a tener y que no se parecen
# al Matrice de siempre: el Matrice 4 (cuerpo compacto plegable), el Matrice 400 (plataforma
# grande con tren alto), la estación Dock y la base GNSS/RTK. Se miran **antes** que la serie,
# porque «Matrice 4 Enterprise» y «Matrice 400» comparten la primera palabra con el Matrice 300.
# El orden importa: «400» antes que «4», y la estación antes que el dron que guarda. Sólo el
# nombre escrito entero: «M4E» sigue en el genérico (ver `_SERIES_ABBREVIATIONS`).
_MODEL_DRAWINGS = (
    (re.compile(r"\bdock\b"), "dock"),
    (re.compile(r"\bd-?rtk\b|\bgnss\b|\bbase\s+rtk\b|\brtk\s+base\b"), "gnss-base"),
    (re.compile(r"\bmatrice\s*-?\s*400\b"), "matrice-400"),
    (re.compile(r"\bmatrice\s*-?\s*4(e|t|td|d)?\b"), "matrice-4"),
)


def _model_drawing(aircraft):
    text = (getattr(aircraft, "model", "") or "").strip().lower()
    for pattern, key in _MODEL_DRAWINGS:
        if pattern.search(text):
            return key
    return ""


# Abreviaturas que el fabricante usa en el modelo y que no empiezan por el nombre de la serie
# («M3» es Mavic 3; «M300 RTK» es Matrice 300). Sólo las **inequívocas**: «M4» se deja fuera a
# propósito porque hay un Matrice 4 y un Mavic 4, y adivinar mostraría el dibujo equivocado.
# Esto vale **sólo para elegir el dibujo**; la comprobación de habilitaciones sigue usando
# `aircraft_series` tal cual, porque ahí un falso «cumple» es un riesgo y acá sólo un dibujo.
_SERIES_ABBREVIATIONS = (
    (re.compile(r"^m(2|3)(e|ea|t|m|p|c)?$"), "mavic"),
    (re.compile(r"^m(30|100|200|210|300|350|600)(t|e|rtk)?$"), "matrice"),
    # No hay un Mavic 400: «M400» es inequívoco.
    (re.compile(r"^m400(rtk)?$"), "matrice-400"),
)


def _abbreviated_series(aircraft):
    words = re.split(r"[\s_-]+", (getattr(aircraft, "model", "") or "").strip().lower())
    first = words[0] if words else ""
    for pattern, series in _SERIES_ABBREVIATIONS:
        if pattern.match(first):
            return series
    return ""


@register.simple_tag
def aircraft_art(aircraft):
    """`{"url", "photo", "series"}` para dibujar la aeronave en su ficha.

    La serie sale de `aircraft_series` (la primera palabra del modelo), la misma definición
    que usa la comprobación de habilitaciones: una sola idea de «qué serie es». Una serie sin
    dibujo cae en el genérico, vista desde arriba, y **nunca** en el de otra serie: mostrar un
    Mavic para un equipo que no lo es sería informar mal.
    """
    from django.contrib.staticfiles import finders
    from django.contrib.staticfiles.storage import staticfiles_storage

    from apps.registry.selectors import aircraft_series

    series = _model_drawing(aircraft) or aircraft_series(aircraft)
    if series not in AIRCRAFT_ART_SERIES:
        series = _abbreviated_series(aircraft)
    key = series if series in AIRCRAFT_ART_SERIES else "generic"
    for extension in AIRCRAFT_PHOTO_EXTENSIONS:
        path = f"img/equipment/{key}.{extension}"
        if finders.find(path) or staticfiles_storage.exists(path):
            try:
                return {
                    "url": staticfiles_storage.url(path),
                    "photo": True,
                    "series": key,
                }
            except ValueError:
                # Con estáticos de contenido con hash, una foto recién dejada y sin
                # `collectstatic` no tiene URL: se cae al dibujo en vez de romper la ficha.
                break
    return {
        "url": staticfiles_storage.url(f"img/aircraft/{key}.svg"),
        "photo": False,
        "series": key,
    }


# LV-317: tono del chip de estado de una ficha (`.id-chip--*`). Una sola tabla para todas las
# fichas, para que «Aprobado» no sea verde en una y azul en otra. Lo desconocido es neutro.
_STATUS_TONES = {
    "ok": {"active", "approved", "completed", "resolved", "filed", "done"},
    "critical": {
        "damaged",
        "denied",
        "rejected",
        "lapsed",
        "overdue",
        "blocked",
        "failed",
    },
    "warning": {
        "maintenance",
        "pending",
        "requested",
        "submitted",
        "in_progress",
        "scheduled",
        "missing",
        "open",
    },
}


@register.filter
def status_tone(value):
    """Variante `.id-chip--<tono>` para un valor de estado (texto crudo, no el rótulo)."""
    value = str(value or "")
    for tone, values in _STATUS_TONES.items():
        if value in values:
            return tone
    return "neutral"
