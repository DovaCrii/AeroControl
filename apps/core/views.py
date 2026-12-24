import csv
import json
import logging
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import Any, NamedTuple

from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import (
    ImproperlyConfigured,
    PermissionDenied,
    ValidationError,
)
from django.db import models, transaction
from django.http import HttpResponse, JsonResponse, StreamingHttpResponse
from django.conf import settings
from django.db import connection
from django.shortcuts import get_object_or_404, redirect, render
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string, select_template
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views import View
from django.views.generic import ListView, TemplateView
from .audit import set_audit_context
from .dates import parse_safe_date
from .exports import neutralize


class SortableColumnsMixin:
    """UX-07: order a list by clicking its column headers.

    `sortable_columns` maps the key that travels in `?sort=` to the ORM path it
    orders by. **It is an allow-list and that is the whole point**: `?sort=`
    comes from the URL and lands in `order_by`, so passing it through would let
    anyone order by a related table's column -- and ordering is a read oracle,
    since the resulting sequence tells you about values you were never shown. An
    unknown key is ignored, not rejected: a stale bookmark should render the
    list, not an error page.

    Declaring nothing keeps a view exactly as it was, which is why this can sit
    on the shared mixin without touching the 26 lists one by one.

    The chosen order is applied **on top of** whatever the view already had, not
    instead of it: a list ordered by `-created_at` keeps that as the tiebreaker,
    so two rows sharing a value do not shuffle between pages. Without a stable
    tiebreaker, paginating an ordering with ties can show the same row twice and
    drop another -- and nothing in the page would say so.
    """

    sortable_columns = {}

    def get_sortable_columns(self):
        """Override to compute the allow-list; the attribute is the simple case."""
        return self.sortable_columns

    def _requested_sort(self):
        column = self.request.GET.get("sort", "")
        if column not in self.get_sortable_columns():
            return "", ""
        direction = "desc" if self.request.GET.get("dir") == "desc" else "asc"
        return column, direction

    def get_queryset(self):
        queryset = super().get_queryset()
        column, direction = self._requested_sort()
        if not column:
            return queryset
        field = self.get_sortable_columns()[column]
        previous = list(queryset.query.order_by) or list(queryset.model._meta.ordering)
        # LV-288: **los vacíos van al final en los dos sentidos.** Sin esto SQLite
        # pone los `NULL` primero al ascender y la lista «ascendente» de vigencias
        # abría con una fila «Esperando a la DGAC» —que no tiene fecha— y parecía mal
        # ordenada; al descender quedaban al final, así que el mismo vacío saltaba de
        # un extremo al otro. El usuario lo reportó como «funciona mal».
        expression = models.F(field)
        primary = (
            expression.desc(nulls_last=True)
            if direction == "desc"
            else expression.asc(nulls_last=True)
        )
        # `pk` cierra la lista siempre, y no es un detalle: un orden con empates
        # no define una secuencia, y paginar una secuencia indefinida puede
        # repetir una fila en la página 2 y perder otra sin que nada lo diga.
        return queryset.order_by(primary, *previous, "pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        column, direction = self._requested_sort()
        # Everything in the query except the three keys this owns, so ordering
        # keeps the filter the person just applied and never keeps them on a
        # page number that belonged to the previous order.
        query = self.request.GET.copy()
        for key in ("sort", "dir", "page"):
            query.pop(key, None)
        base = query.urlencode()
        context["worktable_sort"] = {
            "columns": self.get_sortable_columns(),
            "column": column,
            "direction": direction,
            "base_query": f"{base}&" if base else "",
        }
        return context


class ListPreferenceMixin:
    """UX-09/UX-12: las columnas de esta persona y sus vistas guardadas.

    Un solo mixin para las dos filas porque un solo modelo las guarda, y la
    lectura es la misma consulta: *qué guardó esta persona para esta lista*.
    Hacerlo en dos habría significado dos consultas por render para responder la
    misma pregunta.

    `list_key` es **el nombre de la ruta**, no la URL: una URL cambia cuando
    alguien reorganiza `urls.py`, y ahí las preferencias de todos apuntarían a una
    pantalla que ya no existe -- sin ningún error, simplemente dejando de
    aplicarse.

    Una vista anónima no tiene preferencias que leer y tampoco falla: devuelve el
    estado vacío, que dibuja la lista como siempre.
    """

    def list_key(self):
        match = getattr(self.request, "resolver_match", None)
        return getattr(match, "url_name", "") or ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from apps.core.models import ListPreference

        key = self.list_key()
        user = self.request.user
        if not key or not user.is_authenticated:
            context["worktable_prefs"] = {"hidden": [], "views": [], "key": key}
            return context
        # Las propias más las compartidas por otros, en una sola consulta. Lo
        # compartido es de lectura: quien no la creó no la edita ni la borra, y
        # por eso cada fila viaja sabiendo si es suya.
        rows = list(
            ListPreference.objects.filter(
                models.Q(user=user) | models.Q(is_shared=True),
                list_key=key,
                is_active=True,
            ).select_related("user")
        )
        mine_default = next(
            (row for row in rows if row.user_id == user.pk and not row.name), None
        )
        views = [row for row in rows if row.name]
        active = self.request.GET.get("view", "")
        current = next((row for row in views if str(row.pk) == active), None)
        # Una vista activa manda sobre las columnas por omisión: si alguien
        # guardó "Seguros vencidos" con tres columnas, volver a ella con las
        # columnas de otra vista sería devolver algo que no es lo que guardó.
        hidden = (
            list((current or mine_default).hidden_columns)
            if (current or mine_default)
            else []
        )
        context["worktable_prefs"] = {
            "key": key,
            "hidden": hidden,
            "views": views,
            "active": current,
            "can_save": True,
        }
        return context


class SearchMixin(ListPreferenceMixin, SortableColumnsMixin):
    """Add text search and the common active/archive filter to list views."""

    search_fields = []
    htmx_template_name = "generic/_table_body.html"
    # LV-372 (F-08): ruta ORM del modelo a su tenant ("cost_center__tenant_id",
    # "aircraft__tenant_id"; "tenant_id" si el modelo lo tiene propio). Con valor, la lista, su
    # búsqueda, filtros, paginación, parciales htmx y exportaciones sólo ven las filas de las
    # empresas de la persona. `None` (lo de siempre) no acota: es para listas de catálogos
    # globales o que acotan por su cuenta.
    tenant_scope = None
    # Con `True`, las filas sin empresa (el camino llega a NULL) también se ven; ver
    # `scope_queryset_to_visible_tenants(include_unowned=...)`.
    tenant_scope_include_unowned = False

    def get_sortable_columns(self):
        """UX-07: the three columns the generic table always draws, when the
        model really has them.

        Derived from the model's own fields instead of listed per view, because
        listing them 26 times is 26 chances to name a field that does not exist
        -- and a bad ORM path in `order_by` raises `FieldError` at request time,
        on a screen nobody opened during the change.

        **"Name" only appears where the model really has a `name` column.** That
        header renders `{{ object }}`, which is `__str__` and not a field: on
        `Aircraft` it is registration plus model, on `CostCenter` code plus name
        plus the person responsible. Where there is no `name` to order by, the
        header stays a plain `<th>` -- an order that does not match what the eye
        reads down the column is worse than no order at all.
        """
        if self.sortable_columns:
            return self.sortable_columns
        names = {f.name for f in self.model._meta.fields}
        columns = {}
        if "name" in names:
            columns["name"] = "name"
        if "created_at" in names:
            columns["created"] = "created_at"
        if "is_active" in names:
            columns["status"] = "is_active"
        return columns

    def get_template_names(self):
        if self.request.headers.get("HX-Request") == "true":
            return [self.htmx_template_name]
        return super().get_template_names()

    def _list_action_exists(self, suffix):
        """Whether `<list-path><suffix>` (e.g. `new/`) resolves to a view."""
        from django.urls import Resolver404, resolve

        try:
            resolve(f"{self.request.path}{suffix}")
        except Resolver404:
            return False
        return True

    def _row_action_exists(self, suffix=""):
        """Whether `<list-path><pk>/<suffix>` resolves to a real view.

        The generic table builds its row links relatively, and it offered View
        and Edit on every list whether or not the URLs existed: on document
        types, alert rules, flight records and maintenance history the buttons
        were 404s (or a modal stuck on "Loading...").
        """
        from uuid import uuid4

        from django.urls import Resolver404, resolve

        probe = f"{self.request.path}{uuid4()}/{suffix}"
        try:
            resolve(probe)
        except Resolver404:
            return False
        return True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        meta = self.model._meta
        context["has_detail_url"] = self._row_action_exists()
        context["has_update_url"] = self._row_action_exists(
            "edit/"
        ) and self.request.user.has_perm(f"{meta.app_label}.change_{meta.model_name}")
        # Restore shows only on archived rows, for models that support it and
        # users allowed to change them.
        context["has_restore_url"] = self._row_action_exists(
            "restore/"
        ) and self.request.user.has_perm(f"{meta.app_label}.change_{meta.model_name}")
        context["has_create_url"] = self._list_action_exists(
            "new/"
        ) and self.request.user.has_perm(f"{meta.app_label}.add_{meta.model_name}")
        # An empty table means two different things: no data yet (guide the
        # user to create the first record) or a filter that matched nothing
        # (offer to clear it). The template needs to know which.
        context["is_filtered"] = bool(
            self.request.GET.get("q") or self.request.GET.get("is_active")
        )
        # Row partials emit the out-of-band pagination update only on an HTMX
        # response; on a full page it would duplicate the #pagination-container
        # the list template already renders (and nest a <div> inside <tbody>).
        context["is_htmx"] = self.request.headers.get("HX-Request") == "true"
        return context

    def search_filter(self, query_text):
        """La condición de `?q=`: un `icontains` por cada `search_fields`, unidos por O.

        LV-413: es un método para que una lista pueda sumar una forma más de encontrar
        (el RUT sin puntos ni guion, en operadores) sin reescribir el resto.
        """
        from django.db.models import Q

        query = Q()
        for field in self.search_fields:
            query |= Q(**{f"{field}__icontains": query_text})
        return query

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.tenant_scope:
            from apps.core.tenancy import scope_queryset_to_visible_tenants

            queryset = scope_queryset_to_visible_tenants(
                queryset,
                self.request.user,
                self.tenant_scope,
                include_unowned=self.tenant_scope_include_unowned,
            )
        query_text = self.request.GET.get("q", "").strip()
        if query_text and self.search_fields:
            queryset = queryset.filter(self.search_filter(query_text))

        active = self.request.GET.get("is_active")
        if active == "active":
            queryset = queryset.filter(is_active=True)
        elif active == "archived":
            queryset = queryset.filter(is_active=False)
        return queryset if queryset.ordered else queryset.order_by("created_at")


class _CsvEchoBuffer:
    """File-like object whose write() returns what it was given.

    csv.writer needs something with write(); returning the value lets each
    writerow() feed a StreamingHttpResponse instead of accumulating the whole
    export in memory.
    """

    def write(self, value):
        return value


def lookup_by_pk(queryset, raw_pk):
    """`queryset.filter(pk=raw_pk).first()`, treating a malformed UUID the same
    as "not found" instead of a 500.

    A bookmarked URL, browser autofill, or a bot probing query strings can hand
    this a value that is not a UUID at all -- and `.filter(pk=...)` on a
    UUIDField raises ValidationError (uncaught, a 500) rather than just finding
    nothing, unlike every other mismatch (wrong-but-valid UUID, wrong tenant,
    archived row).

    LV-145: promoted here from `apps.compliance.report_views._lookup_by_pk` when
    the catastro report became its second user -- the repo extracts on the
    second use, not before.
    """
    try:
        return queryset.filter(pk=raw_pk).first()
    except (ValueError, ValidationError):
        return None


def is_uuid(value):
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def filter_or_none(queryset, **lookups):
    """`queryset.filter(**lookups)`, or an empty queryset when a value is malformed.

    The list version of `lookup_by_pk`: `?doc_type=abc` on a UUID column raises
    while the filter is built (a 500). A value that cannot exist matches
    nothing, the same as a well-formed id that is not there.
    """
    try:
        return queryset.filter(**lookups)
    except (ValueError, ValidationError):
        return queryset.none()


def apply_cost_center_filter(request, queryset, path):
    """LV-351: `?cost_center=<uuid>` sobre una lista, y qué mostrar de él.

    Es el destino de los chips de «Requiere atención» del panel cuando hay una
    faena elegida: la cifra del chip es de esa faena, así que la lista a la que
    enlaza tiene que serlo también.

    La faena se busca **acotada al tenant** de la persona y activa (como el
    panel): una de otra empresa, archivada, inexistente o que no es un UUID da la
    lista **vacía** y no "sin filtro" —mostrar todo afirmaría que eso es lo de la
    faena pedida— y sin decir nada de lo que hay detrás.

    Devuelve `(queryset, info)`; `info` es `None` sin filtro, y si no, el nombre a
    rotular y la URL que lo quita (conserva el resto de la consulta).
    """
    raw = request.GET.get("cost_center", "")
    if not raw:
        return queryset, None
    from apps.core.tenancy import scope_queryset_to_tenant
    from apps.registry.models import CostCenter

    centre = lookup_by_pk(
        scope_queryset_to_tenant(
            CostCenter.objects.filter(is_active=True), request.user
        ),
        raw,
    )
    remaining = request.GET.copy()
    remaining.pop("cost_center", None)
    remaining.pop("page", None)
    query = remaining.urlencode()
    info = {
        "name": (f"{centre.code} - {centre.name}" if centre.name else centre.code)
        if centre
        else None,
        "clear_url": f"{request.path}?{query}" if query else request.path,
    }
    if centre is None:
        return queryset.none(), info
    return queryset.filter(**{path: centre}), info


def filter_options(user, model, permission, order_field):
    """Filas activas para un desplegable de filtro, vacío sin el permiso.

    LV-146: extraído de `CalendarView.filter_options` cuando la bandeja de
    alertas se volvió su segundo usuario — el repo extrae en el segundo uso, no
    antes. Un filtro que no resuelve es un no-op, no un error: sin el permiso el
    desplegable no se dibuja y el parámetro no puede tener efecto.
    """
    if not user.has_perm(permission):
        return model.objects.none()
    # LV-372 (F-08): sólo filas de las empresas de quien mira (el desplegable de la bandeja de
    # alertas y los del calendario nombraban faenas, aeronaves y personas de todas).
    from apps.core.tenancy import scope_queryset_for_model

    return scope_queryset_for_model(
        model.objects.filter(is_active=True), user
    ).order_by(order_field)


class CsvColumn(NamedTuple):
    """LV-146: una columna calculada de un export, con su encabezado ya traducido.

    `csv_fields` sólo sabe de campos del modelo —lee `verbose_name`,
    `is_relation`, `many_to_many` y hace `getattr(obj, field.name)`—, y hay
    columnas que no lo son: el sujeto de una `GenericForeignKey`, o el centro de
    costo que se resuelve fuera del ORM. Acá se aporta el valor; **la
    neutralización de fórmulas y el formato de fecha siguen siendo los del
    mixin**, que es lo que AGENTS.md exige no reimplementar.
    """

    header: str
    value: Callable[[Any], Any]


class CsvExportMixin:
    """Add ``?export=csv`` support to list views."""

    csv_filename = None
    csv_fields = None

    def get_csv_filename(self):
        if self.csv_filename:
            return self.csv_filename
        model_name = self.model._meta.verbose_name_plural.replace(" ", "_")
        return f"{model_name}.csv"

    def render_csv_response(self, queryset):
        fields = self.csv_fields or [
            field
            for field in self.model._meta.fields
            if field.name
            not in {
                "id",
                "notes",
                "is_active",
                "created_at",
                "updated_at",
                "color_slot",
            }
        ]
        # str(value) on an FK column used to fire one query per relation per
        # row, and the whole table was materialised in memory: a full flight
        # log export was ~3 queries per row. Join the relations up front and
        # stream in chunks instead. select_related only accepts forward FK/O2O,
        # never M2M (OPS-4's FlightPermission.operators/aircraft_fleet), so
        # those are prefetched instead.
        # LV-146: las columnas calculadas (`CsvColumn`) no son campos del modelo,
        # as\u00ed que no pueden entrar ac\u00e1 -- `field.is_relation` sobre una de ellas
        # ser\u00eda un AttributeError.
        model_fields = [field for field in fields if not isinstance(field, CsvColumn)]
        related = [
            field.name
            for field in model_fields
            if field.is_relation and not field.many_to_many
        ]
        if related:
            queryset = queryset.select_related(*related)
        many_related = [field.name for field in model_fields if field.many_to_many]
        if many_related:
            queryset = queryset.prefetch_related(*many_related)

        def header_for(field):
            # El encabezado de una columna calculada viene ya traducido: `.title()`
            # sobre una cadena en espa\u00f1ol la estropear\u00eda ("Centro De Costo").
            if isinstance(field, CsvColumn):
                return field.header
            return field.verbose_name.title()

        def rows():
            yield "\ufeff"  # the BOM makes UTF-8 CSV open correctly in Excel
            buffer = _CsvEchoBuffer()
            writer = csv.writer(buffer, lineterminator="\r\n")
            yield writer.writerow([header_for(field) for field in fields])
            for obj in queryset.iterator(chunk_size=2000):
                row = []
                for field in fields:
                    if isinstance(field, CsvColumn):
                        value = field.value(obj)
                        row.append(neutralize(value))
                        continue
                    if field.many_to_many:
                        # getattr() on a M2M field returns a manager, not a
                        # value; a plain str(value) would print a repr like
                        # "<RelatedManager ...>" instead of the members.
                        value = ", ".join(
                            str(item) for item in getattr(obj, field.name).all()
                        )
                        row.append(neutralize(value))
                        continue
                    # LV-146: acá vivía una segunda copia de `neutralize` --
                    # misma lógica campo por campo (None → "", fecha → ISO,
                    # prefijo `'` para = + - @), escrita dos veces en el repo.
                    # AGENTS.md pide no reimplementar la neutralización, y dos
                    # implementaciones es cómo una de ellas se queda atrás.
                    row.append(neutralize(getattr(obj, field.name)))
                yield writer.writerow(row)

        response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="{self.get_csv_filename()}"'
        )
        return response

    def selected_queryset(self, request):
        """El `queryset` de la lista, acotado a lo que la persona marcó.

        `UX-11`. Sin `ids` se exporta todo lo filtrado, que es lo que esta
        exportación hacía y sigue haciendo: la selección **añade** un camino, no
        reemplaza el que había.

        **Se parte del `queryset` de la vista y se le aplica `pk__in`, nunca al
        revés.** Un `Model.objects.filter(pk__in=ids)` construido desde el
        parámetro se saltaría el filtro por tenant y el de permisos que
        `get_queryset` ya aplica, y convertiría una lista de ids pegada a mano en
        una forma de exportar filas de otra faena. Acá los ids sólo pueden
        recortar lo que la persona ya podía ver.

        Los ids que no son UUID válidos se descartan en silencio: llegan de la
        URL, y una lista con basura tiene que exportar lo que sí existe en vez de
        devolver un 500 — pero **una selección entera inválida exporta cero
        filas**, no todo, porque "no encontré nada de lo que marcaste" no es lo
        mismo que "no marcaste nada".
        """
        queryset = self.get_queryset()
        raw = request.GET.getlist("ids")
        if not raw:
            return queryset
        valid = []
        for value in raw:
            try:
                valid.append(uuid.UUID(value))
            except (AttributeError, TypeError, ValueError):
                continue
        return queryset.filter(pk__in=valid)

    def get(self, request, *args, **kwargs):
        if request.GET.get("export") == "csv":
            if hasattr(self, "has_permission") and not self.has_permission():
                return self.handle_no_permission()
            return self.render_csv_response(self.selected_queryset(request))
        return super().get(request, *args, **kwargs)


#: `UX-20`. Más de ocho campos visibles y el formulario deja de caber en un
#: cuadro: el permiso de vuelo llegó a anidar tres barras de desplazamiento —la
#: de la página, la del cuadro y la de un `<select>` múltiple— y ahí ya no se ve
#: dónde está uno. El umbral sale del plan, no de una medición: es el punto donde
#: el cuadro deja de ser una interrupción corta y pasa a ser la tarea.
UX20_FIELD_THRESHOLD = 8


class TenantScopedChoicesMixin:
    """Acota los desplegables del formulario de la vista a las empresas de la persona.

    LV-372 (F-08): ver `apps.core.tenancy.scope_form_choices`. Va en la base de las vistas de
    formulario para que ninguna alta ni edición ofrezca (ni acepte) filas de otra empresa.
    """

    def get_form(self, form_class=None):
        from apps.core.tenancy import scope_form_choices

        return scope_form_choices(super().get_form(form_class), self.request.user)


def modal_template(request):
    """LV-580: el fragmento para el cuadro, o la página entera si se abrió directo."""
    if request.headers.get("HX-Request") == "true":
        return "generic/_form_content.html"
    return "generic/form.html"


class HtmxFormMixin(TenantScopedChoicesMixin):
    """Return form fragments for HTMX while preserving normal form behavior."""

    htmx_template_name = "generic/_form_content.html"

    def get_template_names(self):
        if self.request.headers.get("HX-Request") == "true":
            return [self.htmx_template_name]
        return super().get_template_names()

    def form_is_long(self, form):
        """`UX-20`: si este formulario merece página propia en vez del cuadro.

        Dos criterios, los del plan. Los **campos visibles**, porque los ocultos
        no ocupan pantalla y contarlos mandaría a página completa formularios que
        se ven de tres renglones. Y **cualquier selección múltiple**, sin importar
        el total: un `<select multiple>` trae su propio desplazamiento, y una
        barra dentro de otra dentro de otra es exactamente lo que la fila nombra.
        """
        visible = [field for field in form if not field.is_hidden]
        if any(
            getattr(field.field.widget, "allow_multiple_selected", False)
            for field in visible
        ):
            return True
        return len(visible) > UX20_FIELD_THRESHOLD

    def get(self, request, *args, **kwargs):
        """`UX-20`: un formulario largo no se abre en el cuadro, se navega.

        Se decide **acá y no en cada plantilla** porque el disparador del cuadro
        está escrito en decenas de listados, y una regla que cada uno tiene que
        recordar estaría mal la primera vez que alguien la olvide, y en silencio.
        Se responde con `HX-Redirect`, que es como htmx entiende "esto no va a
        ser un fragmento": el navegador va a la misma URL sin la cabecera y la
        vista sirve su página completa.

        ⚠️ **Sólo si esa página existe de verdad.** Hay vistas que sólo viven en
        el cuadro y no declaran `template_name`; ahí el nombre por defecto de
        Django apunta a una plantilla que nadie escribió, y redirigir a ciegas
        cambiaría un cuadro incómodo por un 500. Sin página a la que ir, el
        cuadro se abre como siempre.
        """
        response = super().get(request, *args, **kwargs)
        if request.headers.get("HX-Request") != "true":
            return response
        form = getattr(response, "context_data", {}).get("form")
        if form is None or not self.form_is_long(form):
            return response
        try:
            select_template([name for name in super().get_template_names() if name])
        except TemplateDoesNotExist:
            return response
        redirect_response = HttpResponse(status=204)
        redirect_response["HX-Redirect"] = request.get_full_path()
        return redirect_response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["duplicate_hint"] = self._duplicate_hint(context.get("form"))
        return context

    def _duplicate_hint(self, form):
        """LV-142: `{label, url, archived}` del registro que ya existe, o None.

        El formulario encuentra la fila (`form.duplicate_of`); acá se decide si
        se puede **ofrecer**. La separación no es ceremonia: el formulario no
        tiene el `request`, así que no puede saber si esta persona tiene lectura
        sobre ese modelo, y un enlace que termina en 403 enseña a desconfiar de
        la pantalla (LV-130). Sin el permiso el mensaje igual nombra el registro
        — que es información que quien tipeó el valor ya tenía.

        No abre nada cross-tenant: la consulta del formulario ya estaba acotada
        al tenant en que se escribe, la vista de detalle lleva
        `TenantScopedQuerysetMixin`, y el enlace sólo se emite con `view_*`.
        """
        existing = getattr(form, "duplicate_of", None)
        if existing is None:
            return None
        meta = existing._meta
        if not self.request.user.has_perm(f"{meta.app_label}.view_{meta.model_name}"):
            return None
        try:
            url = reverse(f"{meta.model_name}-detail", args=[existing.pk])
        except NoReverseMatch:
            # Un modelo sin ficha propia: no hay a dónde enlazar y el mensaje de
            # error, que nombra el registro, es todo lo que se puede ofrecer.
            return None
        return {
            "label": str(existing),
            "url": url,
            "archived": not existing.is_active,
        }

    def form_invalid(self, form):
        if self.request.headers.get("HX-Request") == "true":
            return render(
                self.request,
                self.htmx_template_name,
                self.get_context_data(form=form),
                status=422,
            )
        return super().form_invalid(form)

    def get_success_message(self):
        """El aviso de guardado, en un gancho para que se pueda matizar.

        Existe por `UX-22`: quien guarda y sigue cargando necesita que el aviso
        diga que el formulario en blanco que apareció es el siguiente y no el que
        acaba de escribir. Empujar un segundo `messages.success` habría dejado
        dos avisos apilados diciendo casi lo mismo.
        """
        return _("Saved successfully.")

    def form_valid(self, form):
        response = super().form_valid(form)
        set_audit_context(self.request, getattr(self, "object", None))
        messages.success(self.request, self.get_success_message())
        if self.request.headers.get("HX-Request") == "true":
            return HttpResponse(
                status=204, headers={"HX-Trigger": "modal-form-success"}
            )
        return response


#: `UX-22`. El nombre del botón viaja en el POST, así que es contrato entre la
#: plantilla y la vista: en un solo sitio para que no se separen.
SAVE_AND_ADD_ANOTHER = "_save_and_add_another"


class SaveAndAddAnotherMixin:
    """`UX-22`: "Guardar y crear otro" en las altas repetitivas.

    Se pone **por vista y a mano**, no en todas las de alta, porque no toda alta
    es repetitiva: un centro de costo se crea una vez al año y ofrecerle el botón
    sólo agrega ruido. Las repetitivas son las que el plan nombra — vuelos,
    documentos y movimientos— y ahí cargar diez seguidos es la jornada normal:
    hoy cada uno cuesta volver al listado y buscar "Nuevo" otra vez.

    ⚠️ **Sólo en el alta.** Un "guardar y crear otro" en una edición diría que
    modificar un registro y crear otro son el mismo gesto, y el formulario que
    quedaría abierto vendría cargado con los datos del que se acaba de editar —
    la forma más limpia de duplicar un registro sin querer.
    """

    save_and_add_another = True

    def get_success_url(self):
        if SAVE_AND_ADD_ANOTHER in self.request.POST:
            # La misma URL de alta, o sea el formulario en blanco. Se conserva la
            # query porque de ahí salen los valores iniciales (`get_initial()` de
            # `FlightRecordCreate` y de `DocumentCreate` leen `?permission=`,
            # `?aircraft=`…): quien está cargando diez vuelos del mismo permiso
            # quiere el siguiente ya apuntando al mismo permiso.
            return self.request.get_full_path()
        return super().get_success_url()

    def get_success_message(self):
        # El aviso por defecto —"Guardado correctamente"— es cierto, pero deja la
        # duda de si el formulario en blanco que apareció es el mismo que no se
        # guardó. Decirlo cierra esa duda.
        if SAVE_AND_ADD_ANOTHER in self.request.POST:
            return _("Saved. You can enter the next one.")
        return super().get_success_message()


class ServiceWorkerView(TemplateView):
    """`UX-26`: `/sw.js`, con su interruptor leído **en cada petición**.

    Existe por lo mismo que `SignInView` en vez de un `extra_context` en las
    URLs: `extra_context={"enabled": settings.SERVICE_WORKER_ENABLED}` congela el
    ajuste al importar el módulo. Acá pesa más que en la pantalla de acceso —
    este ajuste es un **interruptor de apagado**, y uno que "no se aplica hasta
    reiniciar" sin decirlo es el peor tipo de interruptor. De paso lo vuelve
    comprobable: con el valor congelado, ningún test podía ejercitar las dos
    ramas.

    Se sirve desde la raíz y no desde `/static/` porque el alcance de un service
    worker es el directorio del que se descarga.
    """

    template_name = "sw.js"
    content_type = "application/javascript"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["version"] = settings.SERVICE_WORKER_VERSION
        # ⛔ Apagado, la plantilla sirve el worker que se desinstala solo. La
        # ruta sigue existiendo a propósito: es el único camino por el que se
        # sana un navegador que ya se quedó con uno roto.
        context["enabled"] = settings.SERVICE_WORKER_ENABLED
        return context


class SignInView(auth_views.LoginView):
    """La pantalla de acceso, con la ayuda y el entorno.

    **Los dos valores se leen en cada petición y no al importar**, y eso es la
    razón de que exista esta subclase en vez de un `extra_context` en las URLs:
    `extra_context={"support_contact": settings.SUPPORT_CONTACT}` congela el
    ajuste al cargar el módulo. En producción daría igual, pero un ajuste que
    "no se aplica hasta reiniciar" sin decirlo es de las cosas que se descubren
    tarde y mal — y ningún test podría comprobarlo.

    No es un context processor por lo contrario: son dos valores que sólo usa
    esta pantalla, y un processor los calcularía en cada petición de la
    aplicación entera para que no los lea nadie.
    """

    template_name = "registration/login.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["support_contact"] = getattr(settings, "SUPPORT_CONTACT", "")
        # Marca la instancia que no es producción. `DEBUG` es la señal que ya
        # distingue la demo y el entorno local del servidor real, así que no se
        # inventa un ajuste nuevo para lo mismo.
        context["debug"] = settings.DEBUG
        return context

    def get_success_url(self):
        """`UX-31`: cada rol entra por su pantalla.

        ⚠️ **Sólo acá, y sólo cuando nadie pidió otra cosa.** Un `?next=` gana
        siempre: quien siguió un enlace a una ficha y tuvo que autenticarse
        quiere esa ficha, no su pantalla de rol — pisarlo convertiría cada enlace
        compartido en un viaje al inicio.

        Y no hay redirección desde `/`. El panel sigue exactamente donde estaba y
        su entrada de menú sigue llevando ahí: redirigir la raíz lo habría vuelto
        inalcanzable para tres de los cinco roles, que es esconder con otro
        nombre. La fila dice lo contrario — *"ocultar genera desconfianza;
        priorizar genera velocidad"*.
        """
        from .roles import landing_url_name

        if self.get_redirect_url():
            return super().get_success_url()
        landing = landing_url_name(self.request.user)
        return reverse(landing) if landing else super().get_success_url()


class ModelPermissionRequiredMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """Require the Django model permission declared by a mutating view."""

    permission_action = None
    raise_exception = True

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            return redirect_to_login(
                self.request.get_full_path(),
                self.get_login_url(),
                self.get_redirect_field_name(),
            )
        return super().handle_no_permission()

    def get_permission_required(self):
        if not self.permission_action or self.model is None:
            raise ImproperlyConfigured(
                "A protected model view needs model and permission_action."
            )
        meta = self.model._meta
        return (f"{meta.app_label}.{self.permission_action}_{meta.model_name}",)


class ModelViewPermissionRequiredMixin(ModelPermissionRequiredMixin):
    """Require the model's Django view permission for lists and exports."""

    permission_action = "view"


class TenantScopedQuerysetMixin:
    """Scope a detail/edit/delete view's object lookup to the user's tenant
    (F-03/F-06), so another tenant's record cannot be opened by its URL. Set
    `tenant_path` for models that reach the tenant through a relation (e.g.
    "cost_center__tenant_id"); leave it None for a direct `tenant` FK (auto).
    A no-op for superusers and single-tenant setups."""

    tenant_path = None
    # LV-372: con `True`, también las filas sin empresa (el camino llega a NULL), p. ej. una no
    # conformidad sin centro de costo. Usa la variante de subconsulta, que lo admite.
    tenant_include_unowned = False

    def get_queryset(self):
        from apps.core.tenancy import (
            scope_queryset_to_tenant,
            scope_queryset_to_visible_tenants,
        )

        if self.tenant_include_unowned:
            return scope_queryset_to_visible_tenants(
                super().get_queryset(),
                self.request.user,
                self.tenant_path,
                include_unowned=True,
            )
        return scope_queryset_to_tenant(
            super().get_queryset(), self.request.user, self.tenant_path
        )


# The calendar aggregates seven models, so no single model permission describes
# it. Each source is gated by the view permission of its own model instead: a
# user sees the event types they are allowed to see and nothing else.
CALENDAR_EVENT_PERMISSIONS = {
    "permission": "operations.view_flightpermission",
    "flight": "operations.view_flightrecord",
    "assignment": "registry.view_assignment",
    "maintenance": "maintenance.view_maintenancerecord",
    "document": "compliance.view_document",
    "qualification": "registry.view_qualification",
    # LV-29: the DGAC vigencias, joining the "Expirations" lane, each gated by
    # the view permission of its own registry model.
    "operator_credential": "registry.view_operator",
    "aircraft_insurance": "registry.view_aircraft",
    # LV-78 step 1: "task" removed. The Kanban board was decommissioned on
    # 2026-08-12 and its calendar lane linked to a screen that is off the menu,
    # so an event there led nowhere anyone was meant to go. Nothing is deleted --
    # the board simply stops having surfaces.
}


def allowed_calendar_types(user):
    """Calendar event types this user is allowed to see."""
    return {
        event_type
        for event_type, permission in CALENDAR_EVENT_PERMISSIONS.items()
        if user.has_perm(permission)
    }


class CalendarAccessMixin(LoginRequiredMixin):
    """Deny the calendar to a user who cannot view a single event source.

    Per-source filtering still happens inside each view; this only stops a user
    with no permissions at all from reaching the page, whose filter dropdowns
    would otherwise list every aircraft, operator and cost center on record.
    """

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not allowed_calendar_types(request.user):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class AlertCountPartial(LoginRequiredMixin, View):
    """Render the sidebar alert badge for periodic HTMX refreshes."""

    def get(self, request):
        from apps.compliance.models import Alert

        # Same read contract as the calendar (T2.3): an aggregate over alerts
        # is still alert data. Without the permission the badge renders empty
        # rather than 403ing, because it refreshes every 60s from the shell and
        # a red error would outshout the page the user is allowed to see.
        if not request.user.has_perm("compliance.view_alert"):
            return render(
                request, "core/_alert_badge.html", {"unresolved_alert_count": None}
            )
        # LV-372 (F-08): sólo las alertas de las empresas de quien pregunta (ver el procesador de
        # contexto `unresolved_alert_count`, que dibuja el mismo número en cada página).
        from apps.core.tenancy import scope_queryset_to_visible_tenants

        # LV-479: sólo las críticas.
        count = scope_queryset_to_visible_tenants(
            Alert.objects.filter(
                is_active=True, is_resolved=False, level=Alert.LEVEL_CRITICAL
            ),
            request.user,
            "alert_rule__tenant_id",
        ).count()
        return render(
            request, "core/_alert_badge.html", {"unresolved_alert_count": count}
        )


def _safe_next(request, fallback="/"):
    """El `next` del formulario, **sólo si apunta a esta app**.

    Sin esta comprobación, `next=https://otro-sitio/` convertiría "guardar una
    vista" en un redirector abierto: un enlace que sale de AeroControl y por eso
    parece de confianza, hacia una pantalla de acceso copiada. Django trae la
    comprobación hecha (`url_has_allowed_host_and_scheme`) y es la misma que usa
    su propio `LoginView`; escribirla a mano sería la ocasión de escribirla mal.
    """
    from django.utils.http import url_has_allowed_host_and_scheme

    candidate = request.POST.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return fallback


class ListColumnsSave(LoginRequiredMixin, View):
    """UX-09: guardar qué columnas esconde **esta persona** en esta lista.

    Sin permiso de modelo, y a propósito: no cambia ningún dato del negocio, sólo
    cómo alguien mira su propia pantalla. Pedir `change_alert` para esconder una
    columna de la lista de alertas convertiría una preferencia personal en un
    privilegio, y quien sólo puede ver es justamente quien más necesita acomodar
    la vista.

    `list_key` viene del formulario, y eso está acotado por el largo del campo:
    es una llave de agrupación, no una ruta que se resuelva ni una consulta que
    se arme. Lo peor que consigue una llave inventada es guardarle a esa persona
    una preferencia que ninguna pantalla lee.
    """

    def post(self, request):
        from apps.core.models import ListPreference

        key = (request.POST.get("list_key") or "").strip()[:100]
        if not key:
            return JsonResponse({"saved": False}, status=400)
        hidden = [
            value.strip()[:60]
            for value in request.POST.getlist("hidden")
            if value.strip()
        ]
        ListPreference.objects.update_or_create(
            user=request.user,
            list_key=key,
            name="",
            defaults={"hidden_columns": hidden, "is_active": True},
        )
        return JsonResponse({"saved": True, "hidden": hidden})


class ListViewSave(LoginRequiredMixin, View):
    """UX-12: guardar el filtro actual con un nombre.

    Guarda la query que la persona tiene puesta, y le saca `page` y `view`: una
    vista guardada que arrastra "página 3" devuelve la página 3 de un conjunto
    que ya cambió, y una que arrastra `view` se apuntaría a sí misma.

    Guardar de nuevo con el mismo nombre **actualiza**, no duplica. Dos vistas
    llamadas "Seguros vencidos" con filtros distintos es la forma más rápida de
    que nadie confíe en ninguna.
    """

    def post(self, request):
        from urllib.parse import parse_qsl, urlencode

        from apps.core.models import ListPreference

        key = (request.POST.get("list_key") or "").strip()[:100]
        name = (request.POST.get("name") or "").strip()[:80]
        if not key or not name:
            messages.error(request, _("A saved view needs a name."))
            return redirect(_safe_next(request))
        pairs = [
            (field, value)
            for field, value in parse_qsl((request.POST.get("query") or "").lstrip("?"))
            if field not in {"page", "view"}
        ]
        hidden = [
            value.strip()[:60]
            for value in request.POST.getlist("hidden")
            if value.strip()
        ]
        view, created = ListPreference.objects.update_or_create(
            user=request.user,
            list_key=key,
            name=name,
            defaults={
                "query": urlencode(pairs)[:500],
                "hidden_columns": hidden,
                "is_shared": request.POST.get("is_shared") == "on",
                "is_active": True,
            },
        )
        messages.success(
            request,
            _("View “%(name)s” saved.") % {"name": view.name}
            if created
            else _("View “%(name)s” updated.") % {"name": view.name},
        )
        return redirect(_safe_next(request))


class ListViewDelete(LoginRequiredMixin, View):
    """UX-12: borrar una vista guardada.

    **Sólo la propia.** Una vista compartida la borra quien la creó y nadie más:
    compartir es ofrecer, no ceder. El filtro por `user` está en la consulta y no
    en un `if` posterior, que es la diferencia entre no encontrarla y encontrarla
    y decidir no tocarla -- la segunda forma es la que alguien "simplifica"
    después.
    """

    def post(self, request, pk):
        from apps.core.models import ListPreference

        view = get_object_or_404(ListPreference, pk=pk, user=request.user)
        name = view.name
        view.delete()
        messages.success(request, _("View “%(name)s” deleted.") % {"name": name})
        return redirect(_safe_next(request))


class WorkTrayView(LoginRequiredMixin, TemplateView):
    """UX-13: la bandeja de trabajo — todo lo pendiente en una lista.

    `LoginRequiredMixin` a secas **y no un permiso de modelo**, que es la
    excepción a la regla de `AGENTS.md` y por eso se explica: la bandeja no tiene
    un modelo propio del cual pedir permiso, y cruza cuatro. El control está
    donde tiene que estar — **cada fuente se lee sólo si quien mira puede verla**
    (`tray.SOURCES`), así que alguien sin `view_alert` sencillamente no recibe
    alertas. Un permiso único acá habría sido más laxo o más estricto que la suma
    de los cuatro, y las dos formas están mal.

    ⚠️ **No resuelve nada.** El criterio de la fila: *"resolver desde la bandeja
    produce exactamente la misma evidencia ISO 10.2 que resolver desde la lista
    de alertas — es la misma vista, no un segundo camino"*. Cada fila enlaza a la
    acción que ya existe.
    """

    template_name = "core/tray.html"

    def get_context_data(self, **kwargs):
        from apps.core.tray import pending_for

        context = super().get_context_data(**kwargs)
        rows = pending_for(self.request.user)
        # "Mis pendientes" en la bandeja, con la misma llave que en la lista de
        # alertas (`?owner=me`): dos nombres para el mismo filtro es cómo alguien
        # copia un enlace y obtiene otra cosa.
        if self.request.GET.get("owner") == "me":
            rows = [row for row in rows if row["owner"] == self.request.user]
        elif self.request.GET.get("owner") == "unassigned":
            # Sólo entre lo que **puede** tener dueño: un permiso esperando a la
            # DGAC no está "sin asignar", es que no se asigna.
            rows = [
                row
                for row in rows
                if row["owner"] is None and row["source"] in {"alert", "nonconformity"}
            ]
        context["rows"] = rows
        context["selected_owner"] = self.request.GET.get("owner", "")
        return context


class HealthCheckView(View):
    """Small dependency health endpoint for local monitors and reverse proxies."""

    def get(self, request):
        checks = {}
        try:
            connection.ensure_connection()
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "error"
        documents = Path(settings.DOCUMENTS_ROOT)
        checks["documents"] = (
            "ok" if documents.exists() and documents.is_dir() else "error"
        )
        healthy = all(value == "ok" for value in checks.values())
        return JsonResponse(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=200 if healthy else 503,
        )


@method_decorator(csrf_exempt, name="dispatch")
class CspReportView(View):
    """Sink for browser CSP violation reports (the policy's report-uri).

    Public and CSRF-exempt because the browser posts it automatically with no
    token. It only logs; it never trusts the payload. The body is capped so a
    hostile client cannot flood the log with one request, and only the fields
    a real report carries are logged, never the raw blob.
    """

    MAX_BODY = 8192

    def post(self, request):
        raw = request.body[: self.MAX_BODY]
        try:
            report = json.loads(raw).get("csp-report", {})
        except (ValueError, AttributeError):
            report = {}
        # LV-370: `{"csp-report": []}` (o un texto, un número, `null`) pasaba el
        # `try` y reventaba más abajo en `report.get`: un 500 en un endpoint
        # público. Lo que no es un objeto se trata como un informe vacío.
        if not isinstance(report, dict):
            report = {}
        logging.getLogger("aerocontrol.csp").warning(
            "csp_violation",
            extra={
                "blocked_uri": str(report.get("blocked-uri", ""))[:500],
                "violated_directive": str(report.get("violated-directive", ""))[:200],
                "document_uri": str(report.get("document-uri", ""))[:500],
            },
        )
        return HttpResponse(status=204)


# LV-577: tinta del evento del calendario según su fondo (WCAG 4,5:1).
EVENT_INK_LIGHT = "#ffffff"
EVENT_INK_DARK = "#0b1220"


def contrast_ratio(first, second):
    """Contraste WCAG entre dos colores `#rrggbb`."""

    def luminance(color):
        channels = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
        linear = [
            c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
            for c in channels
        ]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    low, high = sorted((luminance(first), luminance(second)))
    return (high + 0.05) / (low + 0.05)


def readable_text(background):
    return max(
        (EVENT_INK_LIGHT, EVENT_INK_DARK),
        key=lambda ink: contrast_ratio(ink, background),
    )


class UnifiedCalendarEventsView(CalendarAccessMixin, View):
    """Return calendar events from the operational modules in one scoped feed."""

    EVENT_COLORS = {
        "permission": "#f59e0b",
        "flight": "#0ea5e9",
        "assignment": "#2563eb",
        "maintenance": "#7c3aed",
        "document": "#ef4444",
        "qualification": "#e11d48",
        # LV-29: same red "Expirations" family as document/qualification.
        "operator_credential": "#be123c",
        "aircraft_insurance": "#f43f5e",
        "task": "#0f9f95",
    }

    # Widest window the calendar UI can legitimately ask for (a quarter).
    # start/end come straight from the query string, and without a clamp
    # ?start=2020-01-01&end=2035-01-01 serialised seven whole tables into one
    # JSON response - an authenticated user could stall the worker at will.
    MAX_RANGE_DAYS = 92

    def get_date_range(self, request):
        today = timezone.localdate()
        start = parse_safe_date(request.GET.get("start")) or today.replace(day=1)
        end = parse_safe_date(request.GET.get("end")) or start + timedelta(days=42)
        if end < start:
            end = start
        end = min(end, start + timedelta(days=self.MAX_RANGE_DAYS))
        return start, end

    def get(self, request):
        from django.db.models import Q
        from django.contrib.contenttypes.models import ContentType
        from apps.compliance.models import Document
        from apps.maintenance.models import MaintenanceRecord
        from apps.operations.models import FlightPermission, FlightRecord
        from apps.registry.models import (
            Aircraft,
            Assignment,
            CostCenter,
            Operator,
            Qualification,
        )
        from apps.registry.selectors import without_departed

        start, end = self.get_date_range(request)
        selected_types = set(filter(None, request.GET.get("types", "").split(",")))
        if not selected_types:
            selected_types = set(CALENDAR_EVENT_PERMISSIONS)
        # Asking for a type is not the same as being allowed to see it: the
        # requested set is narrowed to what the user may view, so a crafted
        # ?types= cannot widen the feed.
        selected_types &= allowed_calendar_types(request.user)
        events = []
        cost_center_id = request.GET.get("cost_center") or None
        aircraft_id = request.GET.get("aircraft") or None
        operator_id = request.GET.get("operator") or None
        # A malformed id cannot match anything; filtering by it raises (a 500).
        for raw_id in (cost_center_id, aircraft_id, operator_id):
            if raw_id and not is_uuid(raw_id):
                return JsonResponse([], safe=False)

        # T3.2 Fase 1: single source of truth for read scoping (was an inline
        # membership query here and in the assignment list). None = all tenants
        # (superuser); otherwise the user's tenants, falling back to the default
        # tenant when they have no membership.
        from apps.core.tenancy import visible_tenant_ids

        tenant_ids = visible_tenant_ids(request.user)

        if "permission" in selected_types:
            # OPS-4: a permission now covers a validity range (not a single
            # flight_date) for a roster of operators/aircraft (not one of
            # each), so this is an overlap test against [start, end] and a
            # FullCalendar start/end range instead of a single "start" day.
            # select_related -> prefetch_related: M2M isn't selectable.
            permissions = FlightPermission.objects.filter(
                valid_from__lte=end, valid_until__gte=start, is_active=True
            ).prefetch_related("operators", "aircraft_fleet")
            if tenant_ids is not None:
                # T3.2 Fase 2: scope by the cost center's tenant, the single
                # canonical path, instead of an OR over operators/aircraft/CC
                # that matched a permission if *any* of its FKs was in the
                # tenant (F-08 leak across tenants on a mixed roster).
                permissions = permissions.filter(cost_center__tenant_id__in=tenant_ids)
            if cost_center_id:
                permissions = permissions.filter(cost_center_id=cost_center_id)
            if aircraft_id:
                permissions = permissions.filter(
                    aircraft_fleet__id=aircraft_id
                ).distinct()
            if operator_id:
                permissions = permissions.filter(operators__id=operator_id).distinct()

            def _permission_title(permission):
                names = [operator.full_name for operator in permission.operators.all()]
                # R1.2/R2.2/R2.3: used to be `permission_number or "Pending
                # DGAC folio"` -- permission_number is None until the DGAC
                # folio arrives (LV-39), and an f-string interpolates None
                # as the literal word "None", not an empty string, so a
                # permit without one rendered as "None · Amanda Marchant
                # Cortez +2" on this calendar. internal_folio is assigned at
                # creation and never blank, so the possibility is gone, not
                # just guarded.
                base = permission.internal_folio
                if names:
                    label = (
                        names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}"
                    )
                    base = f"{base} · {label}"
                # LV-31: a multi-day permit collapses to one marker at its start
                # with "→ hasta DD-MM", instead of a bar painted across every day.
                if permission.valid_until > permission.valid_from:
                    return f"{base} → {_('until')} {permission.valid_until:%d-%m}"
                return base

            def _permission_event(permission):
                # Single-day: a point. Multi-day: still a point (collapsed), so no
                # `end` -- the title carries the range instead of a spanning bar.
                event = {
                    "id": f"permission-{permission.pk}",
                    "type": "permission",
                    "title": _permission_title(permission),
                    # Keep the marker inside the requested window when the permit
                    # started earlier, so a still-valid long permit stays visible.
                    "start": max(permission.valid_from, start).isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["permission"],
                    "url": reverse("permission-detail", args=[permission.pk]),
                }
                return event

            events.extend(_permission_event(permission) for permission in permissions)

        if "flight" in selected_types:
            records = FlightRecord.objects.filter(
                actual_date__range=(start, end), is_active=True
            ).select_related("pilot", "aircraft", "permission")
            if tenant_ids is not None:
                records = records.filter(aircraft__tenant_id__in=tenant_ids)
            if cost_center_id:
                records = records.filter(aircraft__cost_center_id=cost_center_id)
            if aircraft_id:
                records = records.filter(aircraft_id=aircraft_id)
            if operator_id:
                records = records.filter(pilot_id=operator_id)
            events.extend(
                {
                    "id": f"flight-{record.pk}",
                    "type": "flight",
                    "title": f"{record.aircraft} · {record.pilot}",
                    "start": record.actual_date.isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["flight"],
                    "url": reverse("record-detail", args=[record.pk]),
                }
                for record in records
            )

        if "assignment" in selected_types:
            assignments = (
                Assignment.objects.filter(
                    start_date__lte=end,
                    is_active=True,
                )
                .filter(Q(end_date__isnull=True) | Q(end_date__gte=start))
                .select_related("operator", "aircraft", "cost_center")
            )
            if tenant_ids is not None:
                # T3.2 Fase 2: canonical scope by the cost center's tenant; the
                # legacy Assignment allows a null cost center, so fall back to
                # the operator's tenant only in that case. No more OR-any-FK leak.
                assignments = assignments.filter(
                    Q(cost_center__tenant_id__in=tenant_ids)
                    | Q(cost_center__isnull=True, operator__tenant_id__in=tenant_ids)
                )
            if cost_center_id:
                assignments = assignments.filter(cost_center_id=cost_center_id)
            if aircraft_id:
                assignments = assignments.filter(aircraft_id=aircraft_id)
            if operator_id:
                assignments = assignments.filter(operator_id=operator_id)
            events.extend(
                {
                    "id": f"assignment-{assignment.pk}",
                    "type": "assignment",
                    "title": f"{assignment.aircraft} · {assignment.operator}",
                    "start": assignment.start_date.isoformat(),
                    "end": (assignment.end_date + timedelta(days=1)).isoformat()
                    if assignment.end_date
                    else None,
                    "allDay": True,
                    "color": self.EVENT_COLORS["assignment"],
                    "url": reverse("assignment-detail", args=[assignment.pk]),
                }
                for assignment in assignments
            )

        if "maintenance" in selected_types:
            maintenance = MaintenanceRecord.objects.filter(
                scheduled_date__range=(start, end), is_active=True
            ).select_related("aircraft")
            if tenant_ids is not None:
                maintenance = maintenance.filter(aircraft__tenant_id__in=tenant_ids)
            if cost_center_id:
                maintenance = maintenance.filter(
                    aircraft__cost_center_id=cost_center_id
                )
            if aircraft_id:
                maintenance = maintenance.filter(aircraft_id=aircraft_id)
            events.extend(
                {
                    "id": f"maintenance-{record.pk}",
                    "type": "maintenance",
                    "title": f"{record.aircraft} · {record.get_maintenance_type_display()}",
                    "start": record.scheduled_date.isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["maintenance"],
                    "url": reverse("maintenance-detail", args=[record.pk]),
                }
                for record in maintenance
            )

        if "qualification" in selected_types:
            # LV-369: sin habilitaciones de quien salió de la empresa.
            qualifications = without_departed(
                Qualification.objects.filter(
                    expiry_date__range=(start, end), is_active=True
                )
            ).select_related("operator", "qualification_type")
            if tenant_ids is not None:
                qualifications = qualifications.filter(
                    operator__tenant_id__in=tenant_ids
                )
            if cost_center_id:
                qualifications = qualifications.filter(
                    operator__cost_center_id=cost_center_id
                )
            if operator_id:
                qualifications = qualifications.filter(operator_id=operator_id)
            events.extend(
                {
                    "id": f"qualification-{qualification.pk}",
                    "type": "qualification",
                    "title": f"{qualification.operator} · {qualification.qualification_type}",
                    "start": qualification.expiry_date.isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["qualification"],
                    "url": reverse("qualification-detail", args=[qualification.pk]),
                }
                for qualification in qualifications
            )

        if "operator_credential" in selected_types:
            # LV-29: DGAC credential validity per operator. Honours the cost
            # center and operator scope filters (not aircraft, which is not an
            # axis of an operator).
            operators = Operator.objects.filter(
                credential_expiry__range=(start, end), is_active=True
            )
            if tenant_ids is not None:
                operators = operators.filter(tenant_id__in=tenant_ids)
            if cost_center_id:
                operators = operators.filter(cost_center_id=cost_center_id)
            if operator_id:
                operators = operators.filter(id=operator_id)
            events.extend(
                {
                    "id": f"operator_credential-{operator.pk}",
                    "type": "operator_credential",
                    "title": f"{operator.full_name} · {_('DGAC credential')}",
                    "start": operator.credential_expiry.isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["operator_credential"],
                    "url": reverse("operator-detail", args=[operator.pk]),
                }
                for operator in operators
            )

        if "aircraft_insurance" in selected_types:
            # LV-29: JAC insurance validity per aircraft. Honours the cost
            # center and aircraft scope filters (not operator).
            insured = Aircraft.objects.filter(
                insurance_expiry__range=(start, end), is_active=True
            )
            if tenant_ids is not None:
                insured = insured.filter(tenant_id__in=tenant_ids)
            if cost_center_id:
                insured = insured.filter(cost_center_id=cost_center_id)
            if aircraft_id:
                insured = insured.filter(id=aircraft_id)
            events.extend(
                {
                    "id": f"aircraft_insurance-{aircraft.pk}",
                    "type": "aircraft_insurance",
                    "title": f"{aircraft.registration} · {_('JAC insurance')}",
                    "start": aircraft.insurance_expiry.isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["aircraft_insurance"],
                    "url": reverse("aircraft-detail", args=[aircraft.pk]),
                }
                for aircraft in insured
            )

        if "document" in selected_types:
            documents = without_departed(
                Document.objects.filter(
                    expiry_date__range=(start, end),
                    is_current_version=True,
                    is_active=True,
                )
            ).select_related("doc_type", "content_type")
            if tenant_ids is not None:
                # T3.2 Fase 2: Document now carries its own tenant (Fase 0b), so
                # scope on it directly instead of deriving through the subject's
                # ContentType (three subqueries) -- simpler and canonical.
                documents = documents.filter(tenant_id__in=tenant_ids)
            if aircraft_id:
                documents = documents.filter(
                    content_type=ContentType.objects.get_for_model(Aircraft),
                    object_id=aircraft_id,
                )
            elif operator_id:
                documents = documents.filter(
                    content_type=ContentType.objects.get_for_model(Operator),
                    object_id=operator_id,
                )
            elif cost_center_id:
                documents = documents.filter(
                    content_type=ContentType.objects.get_for_model(CostCenter),
                    object_id=cost_center_id,
                )
            events.extend(
                {
                    "id": f"document-{document.pk}",
                    "type": "document",
                    "title": f"{document.title} · {document.doc_type}",
                    "start": document.expiry_date.isoformat(),
                    "allDay": True,
                    "color": self.EVENT_COLORS["document"],
                    "url": reverse("document-detail", args=[document.pk]),
                }
                for document in documents
            )

        # LV-78 step 1: the Kanban lane was here. It was the last place the
        # retired board still surfaced, and its events linked to a screen that
        # is no longer in the menu. Removed rather than disabled -- a branch
        # nobody can reach is the same dead weight, only harder to notice.

        for event in events:
            event["textColor"] = readable_text(event["color"])
        return JsonResponse(events, safe=False)


class GlobalSearchView(LoginRequiredMixin, TemplateView):
    template_name = "core/search.html"

    # (app_label, model_name, list_url, detail_url_or_None, fields). A result
    # links to its object's detail page when there is one, so global search
    # lands the user on the record -- not a list they have to re-scan (U2/T5.3).
    # Sources without a per-object page (Kanban board/task, documents) fall back
    # to their list.
    SEARCH_SOURCES = (
        (
            "registry",
            "CostCenter",
            "costcenter-list",
            "costcenter-detail",
            ("code", "name"),
        ),
        (
            "registry",
            "Aircraft",
            "aircraft-list",
            "aircraft-detail",
            ("registration", "model", "type"),
        ),
        (
            "registry",
            "Operator",
            "operator-list",
            "operator-detail",
            ("employee_id", "full_name", "email"),
        ),
        # LV-78 step 1: the board and its tasks left the global search. Finding
        # a card here and landing on a screen that is off the menu is worse than
        # not finding it.
        # LV-483: documents have their own page (`document-detail`) and are also
        # found by document-type name/reference code and by their subject.
        (
            "compliance",
            "Document",
            "document-list",
            "document-detail",
            ("title", "doc_type__name", "doc_type__reference_code"),
        ),
    )

    # (app_label, model_name, fields) of the records a document can hang from.
    DOCUMENT_SUBJECT_SOURCES = (
        ("registry", "CostCenter", ("code", "name")),
        ("registry", "Aircraft", ("registration",)),
        ("registry", "Operator", ("employee_id", "full_name")),
    )

    def _document_subject_condition(self, query):
        """Q matching documents whose subject (cost center, aircraft, operator) matches.

        Aircraft and operator matches are lazy subqueries (no extra query). A matching
        cost center brings its own papers and those of its aircraft, permits, etc.,
        through `documents_for_cost_center` (at most five centers, one query).
        """
        from django.contrib.contenttypes.models import ContentType
        from django.db.models import Q

        from apps.compliance.models import Document
        from apps.compliance.reports import documents_for_cost_center
        from apps.core.tenancy import scope_queryset_to_visible_tenants
        from apps.registry.models import Aircraft, CostCenter, Operator

        user = self.request.user
        condition = Q(pk__in=[])
        for model, fields in (
            (Aircraft, ("registration",)),
            (Operator, ("employee_id", "full_name")),
        ):
            match = Q()
            for field in fields:
                match |= Q(**{f"{field}__icontains": query})
            subjects = scope_queryset_to_visible_tenants(
                model.objects.filter(match), user
            )
            condition |= Q(
                content_type=ContentType.objects.get_for_model(model),
                object_id__in=subjects.values("pk"),
            )
        centers = scope_queryset_to_visible_tenants(
            CostCenter.objects.filter(
                Q(code__icontains=query) | Q(name__icontains=query)
            ),
            user,
        ).order_by("code")[:5]
        for center in centers:
            condition |= Q(
                pk__in=documents_for_cost_center(center, Document.objects.all()).values(
                    "pk"
                )
            )
        return condition

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get("q", "").strip()
        results = []
        if query:
            from django.db.models import Q
            from apps.compliance.models import Document
            from apps.core.tenancy import scope_queryset_to_visible_tenants
            from apps.registry.models import Aircraft, CostCenter, Operator

            models = {
                "CostCenter": CostCenter,
                "Aircraft": Aircraft,
                "Operator": Operator,
                "Document": Document,
            }
            for (
                app_label,
                model_name,
                list_url,
                detail_url,
                fields,
            ) in self.SEARCH_SOURCES:
                model = models[model_name]
                if not self.request.user.has_perm(
                    f"{app_label}.view_{model._meta.model_name}"
                ):
                    continue
                condition = Q()
                for field in fields:
                    condition |= Q(**{f"{field}__icontains": query})
                queryset = model.objects.filter(is_active=True)
                if model is Document:
                    # LV-483: a document is also found by its type and by the
                    # record it hangs from. The subject sits behind a generic
                    # relation, so its ids are resolved per model (tenant-scoped,
                    # one query each) and matched on (content_type, object_id).
                    condition |= self._document_subject_condition(query)
                    queryset = queryset.select_related("doc_type")
                # LV-372 (F-08): la búsqueda global devolvía faenas, aeronaves, personas y
                # documentos de todas las empresas. Los cuatro modelos llevan `tenant` propio.
                objects = scope_queryset_to_visible_tenants(
                    queryset.filter(condition),
                    self.request.user,
                ).order_by("-updated_at")[:10]
                for obj in objects:
                    url = (
                        reverse(detail_url, args=[obj.pk])
                        if detail_url
                        else reverse(list_url)
                    )
                    label = str(obj)
                    if model is Document:
                        label = f"{obj.title} · {obj.doc_type.name}"
                    results.append(
                        {
                            "model": model._meta.verbose_name.title(),
                            "label": label,
                            "url": url,
                            "id": obj.pk,
                        }
                    )
        context.update({"query": query, "results": results[:50]})
        return context


class AdministrationCenterView(LoginRequiredMixin, TemplateView):
    """Operational configuration hub; technical Django Admin remains separate."""

    template_name = "core/administration.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from django.contrib.auth.models import User

        from apps.airspace.models import AirspaceSnapshot
        from apps.compliance.models import AlertRule, DocumentType
        from apps.core.models import (
            AuditEvent,
            BackupConfig,
            OperationalTenant,
            TenantMembership,
        )
        from apps.registry.models import QualificationType

        sections = [
            {
                "title": _("Organization"),
                "description": _("Define the operational scope and who can access it."),
                "items": [
                    self.item(
                        _("Operational tenants"),
                        _("Manage organizations and their data boundaries."),
                        "admin:core_operationaltenant_changelist",
                        OperationalTenant,
                        icon="organization",
                    ),
                    self.item(
                        _("Tenant memberships"),
                        _("Assign users to an operational tenant."),
                        "admin:core_tenantmembership_changelist",
                        TenantMembership,
                        icon="people",
                    ),
                    self.item(
                        _("Users and roles"),
                        _("Read-only view of who holds which role."),
                        "user-role-list",
                        User,
                        icon="people",
                        read_only=True,
                    ),
                ],
            },
            {
                "title": _("Compliance configuration"),
                "description": _(
                    "Prepare document and alert rules before loading records."
                ),
                "items": [
                    self.item(
                        _("Document types"),
                        _("Control expiry requirements and document categories."),
                        "documenttype-list",
                        DocumentType,
                        icon="document",
                    ),
                    self.item(
                        _("Alert rules"),
                        _("Define when AeroControl should generate an alert."),
                        "alertrule-list",
                        AlertRule,
                        icon="bell",
                    ),
                    self.item(
                        _("Qualification types"),
                        _("Operator ratings and the aircraft models they cover."),
                        "qualificationtype-list",
                        QualificationType,
                        icon="tag",
                    ),
                ],
            },
            {
                # LV-361 (phase 4): the human review of the zones read from the AIP.
                "title": _("Airspace"),
                "description": _(
                    "Review the AIP zones before they replace the reference map."
                ),
                "items": [
                    self.item(
                        _("AIP airspace review"),
                        _(
                            "Approve, correct or reject the zones of an imported AIP amendment."
                        ),
                        "airspace-review-list",
                        AirspaceSnapshot,
                        icon="document",
                        permission="airspace.review_airspacesnapshot",
                    ),
                ],
            },
            # LV-78 step 1: the "Workboard configuration" section (boards,
            # stages, labels) is gone from the administration centre. It was the
            # last way in: the board left the menu in LV-69, but this page still
            # offered to configure it, which reads as a module still in use.
            {
                # Was "System", which repeated the page's own eyebrow and said
                # nothing about what is inside.
                "title": _("Backups and audit"),
                "description": _(
                    "Review backups and trace changes without editing audit records."
                ),
                "items": [
                    self.item(
                        _("Backup configuration"),
                        _("Review the local backup destination and schedule."),
                        "admin:core_backupconfig_changelist",
                        BackupConfig,
                        icon="backup",
                    ),
                    self.item(
                        _("Audit log"),
                        _("Filterable, read-only audit trail inside the app."),
                        "audit-log",
                        AuditEvent,
                        icon="history",
                        read_only=True,
                    ),
                    self.item(
                        _("Audit events (technical)"),
                        _("Read-only history of authenticated changes."),
                        "admin:core_auditevent_changelist",
                        AuditEvent,
                        icon="history",
                        read_only=True,
                    ),
                ],
            },
        ]
        context["sections"] = []
        for section in sections:
            items = [item for item in section["items"] if item]
            if items:
                context["sections"].append({**section, "items": items})
        context["technical_admin_url"] = "/admin/" if self.request.user.is_staff else ""
        context["situation"] = self._build_situation(self.request.user)
        return context

    # ── BLOQUE 5: situation panel (read-only) ────────────────────────────────
    # Each block is gated by its own view_* permission, like the config rows and
    # the calendar tabs: no permission simply hides that block, never 403s.
    # LV-114: qué se vigila y con qué antigüedad vive ahora en `core.jobs`,
    # junto al resto de la contabilidad de trabajos, porque el vigilante que
    # avisa por correo necesita exactamente lo mismo. Una segunda copia acá se
    # habría desincronizado en silencio, que es cómo un trabajo deja de estar
    # vigilado sin que nadie lo note.

    def _build_situation(self, user):
        metrics = self._situation_metrics(user)
        jobs = self._situation_jobs(user)
        can_view_backup = user.has_perm("core.view_backupconfig")
        backup = self._latest_backup() if can_view_backup else None
        health = self._situation_health() if jobs is not None else None
        return {
            "metrics": metrics,
            "jobs": jobs,
            "backup": backup,
            "can_view_backup": can_view_backup,
            "health": health,
            "has_any": bool(metrics or jobs is not None or can_view_backup),
        }

    def _situation_metrics(self, user):
        from datetime import timedelta

        from apps.core.tenancy import scope_queryset_to_visible_tenants

        def scoped(queryset, path=None):
            return scope_queryset_to_visible_tenants(queryset, user, path)

        metrics = []
        today = timezone.localdate()
        if user.has_perm("compliance.view_alert"):
            from apps.compliance.models import Alert

            # LV-372 (F-08): estas tres cifras del centro de administración contaban todas las
            # empresas; ahora sólo las de quien mira.
            # LV-479: sólo las críticas, que son las que abre `alert-list` por defecto.
            count = scoped(
                Alert.objects.filter(
                    is_active=True, is_resolved=False, level=Alert.LEVEL_CRITICAL
                ),
                "alert_rule__tenant_id",
            ).count()
            metrics.append(
                {
                    "label": _("Critical alerts"),
                    "value": count,
                    "tone": "warn" if count else "ok",
                    "url": reverse("alert-list"),
                }
            )
        if user.has_perm("compliance.view_document"):
            from apps.compliance.models import Document

            count = scoped(
                Document.objects.filter(
                    is_active=True,
                    is_current_version=True,
                    expiry_date__isnull=False,
                    expiry_date__lte=today + timedelta(days=30),
                )
            ).count()
            metrics.append(
                {
                    "label": _("Documents expiring in 30 days"),
                    "value": count,
                    "tone": "warn" if count else "ok",
                    "url": reverse("document-list"),
                }
            )
        if user.has_perm("compliance.view_alertrule"):
            from apps.compliance.models import AlertRule

            count = scoped(
                AlertRule.objects.filter(is_active=True, enabled=True)
            ).count()
            metrics.append(
                {"label": _("Active alert rules"), "value": count, "tone": "muted"}
            )
        if user.has_perm("auth.view_user"):
            from django.contrib.auth import get_user_model

            count = (
                get_user_model()
                .objects.filter(is_active=True, groups__isnull=True)
                .count()
            )
            metrics.append(
                {
                    "label": _("Users without a role"),
                    "value": count,
                    "tone": "warn" if count else "ok",
                }
            )
        return metrics

    def _situation_jobs(self, user):
        if not user.has_perm("core.view_jobrun"):
            return None
        from apps.core.jobs import job_health

        return job_health()

    @staticmethod
    def _situation_health():
        checks = {}
        try:
            connection.ensure_connection()
            checks["database"] = True
        except Exception:
            checks["database"] = False
        documents = Path(settings.DOCUMENTS_ROOT)
        checks["documents"] = documents.exists() and documents.is_dir()
        # T1.4: la auditoría que no se pudo escribir. Hasta ahora sólo dejaba una
        # línea de log; acá se ve donde ya se mira.
        from apps.core.audit_health import last_failure

        failure = last_failure()
        checks["audit"] = failure is None
        checks["audit_failure"] = failure
        return checks

    @staticmethod
    def _latest_backup():
        # LV-115: la búsqueda del último respaldo se movió a `core.backups`, que
        # es donde vive también su verificación -- segundo lector, que es cuando
        # este repo extrae. La vista sigue mostrando lo mismo.
        from apps.core.backups import latest_backup

        backup = latest_backup()
        if backup is None:
            return None
        manifest = backup["manifest"]
        return {
            "name": backup["name"],
            "created_at": manifest.get("created_at", ""),
            "sha256": manifest.get("sha256", ""),
            "size": manifest.get("size"),
        }

    def item(
        self,
        title,
        description,
        url_name,
        model,
        icon,
        read_only=False,
        permission=None,
    ):
        """One row of the administration list.

        `icon` names a symbol in the sprite at the top of the template. Every
        row used to draw the same cog, which meant the icons carried no
        information and only added noise to nine near-identical rows.

        `permission` replaces the model's `view_*` when the destination asks for
        another one (LV-361: reviewing AIP zones is `review_airspacesnapshot`).
        """
        permission = (
            permission or f"{model._meta.app_label}.view_{model._meta.model_name}"
        )
        if (
            not self.request.user.has_perm(permission)
            and not self.request.user.is_superuser
        ):
            return None
        return {
            "title": title,
            "description": description,
            "url": reverse(url_name),
            "icon": icon,
            "read_only": read_only,
        }


class AuditEventListView(
    CsvExportMixin, LoginRequiredMixin, PermissionRequiredMixin, ListView
):
    """B5.4: read-only audit trail, filterable by actor / model / date range.

    Gated on ``core.view_auditevent`` (withheld from the Viewer role). The model
    itself is append-only, so there is nothing to edit here — this is a window
    onto the trail, not an editor.
    """

    permission_required = "core.view_auditevent"
    raise_exception = True
    template_name = "core/audit_log.html"
    context_object_name = "events"
    paginate_by = 50
    csv_filename = "audit_log.csv"

    @property
    def csv_fields(self):
        from .models import AuditEvent

        return [
            AuditEvent._meta.get_field(name)
            for name in (
                "created_at",
                "actor",
                "action",
                "model_label",
                "object_id",
                "method",
                "status_code",
                "path",
                "request_id",
            )
        ]

    def get_queryset(self):
        from .models import AuditEvent

        queryset = AuditEvent.objects.select_related("actor")  # ordered -sequence
        actor = self.request.GET.get("actor", "").strip()
        if actor:
            queryset = queryset.filter(actor__username__icontains=actor)
        model_label = self.request.GET.get("model", "").strip()
        if model_label:
            queryset = queryset.filter(model_label__icontains=model_label)
        since = parse_safe_date(self.request.GET.get("since", "").strip())
        if since:
            queryset = queryset.filter(created_at__date__gte=since)
        until = parse_safe_date(self.request.GET.get("until", "").strip())
        if until:
            queryset = queryset.filter(created_at__date__lte=until)
        return queryset

    def get_context_data(self, **kwargs):
        from .models import AuditEvent

        context = super().get_context_data(**kwargs)
        context["model_labels"] = (
            AuditEvent.objects.exclude(model_label="")
            .values_list("model_label", flat=True)
            .distinct()
            .order_by("model_label")
        )
        context["filters"] = {
            "actor": self.request.GET.get("actor", ""),
            "model": self.request.GET.get("model", ""),
            "since": self.request.GET.get("since", ""),
            "until": self.request.GET.get("until", ""),
        }
        return context


class UserRoleListView(
    CsvExportMixin, LoginRequiredMixin, PermissionRequiredMixin, ListView
):
    """B5.5: read-only panel of users and the roles (groups) they hold.

    Answers "who can do what" at a glance without opening the technical Django
    admin. Gated on ``auth.view_user`` (the Viewer role does not have it). Edits
    still happen in /admin/ -- this is a window, with a link there.
    """

    permission_required = "auth.view_user"
    raise_exception = True
    template_name = "core/users_roles.html"
    context_object_name = "users"
    paginate_by = 50
    csv_filename = "users_and_roles.csv"

    @property
    def csv_fields(self):
        # Explicit allowlist, not the generic model._meta.fields default:
        # django.contrib.auth.User carries `password` (hashed, but still not
        # something a CSV export should ever emit) plus staff/session fields
        # that are irrelevant here.
        from django.contrib.auth.models import User

        return [
            User._meta.get_field(name)
            for name in (
                "username",
                "first_name",
                "last_name",
                "email",
                "is_active",
                "is_superuser",
                "groups",
            )
        ]

    def get_queryset(self):
        from django.contrib.auth.models import User

        return User.objects.prefetch_related("groups").order_by("username")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["technical_admin_url"] = (
            "/admin/auth/user/" if self.request.user.is_staff else ""
        )
        return context


class StatusTransitionView(ModelPermissionRequiredMixin, View):
    model = None
    permission_action = "change"
    target_status = None
    valid_from_statuses = []
    # LV-81: which field advances. Defaults to `status`, so the permit, the geo
    # plan and the maintenance record are unchanged; the insurance filing sets
    # this to `insurance_status`, because on an aircraft `status` means the
    # airframe's condition and moving it would ground the aircraft instead of
    # recording that its policy came through.
    status_field = "status"
    # LV-372 (F-08): ruta ORM del modelo a su tenant (p. ej. "cost_center__tenant_id"). Con
    # valor, la fila de otra empresa es 404; `None` (lo de siempre) no acota. Es opt-in a
    # propósito: acotar por defecto cambiaría de golpe las transiciones de otras apps, que se
    # auditan por separado (ver `MASTER_PLAN.md`, LV-372).
    tenant_scope = None
    # Subclasses must set this with a *marked* literal (gettext_lazy):
    # `_(self.success_message)` on a variable is invisible to makemessages, so
    # every transition message rendered in English inside a Spanish UI.
    success_message = gettext_lazy("Status updated.")

    def get_queryset(self):
        queryset = self.model._default_manager.all()
        if self.tenant_scope:
            from apps.core.tenancy import scope_queryset_to_visible_tenants

            queryset = scope_queryset_to_visible_tenants(
                queryset, self.request.user, self.tenant_scope
            )
        return queryset

    def get_object(self, pk):
        """La fila a transicionar, acotada por empresa: la de otra es 404.

        Los *mixins* de compuerta (`RequireDgac...`, `CrossCheck...`) la piden **antes** de
        `post`; si buscaran por su cuenta sin acotar, una fila ajena respondería 302 con el
        aviso de la compuerta en vez de 404 (LV-372)."""
        return get_object_or_404(self.get_queryset(), pk=pk, is_active=True)

    def post(self, request, pk):
        obj = self.get_object(pk)
        field = self.status_field
        from_status = getattr(obj, field)
        if from_status not in self.valid_from_statuses:
            set_audit_context(
                request,
                obj,
                action="status_transition_rejected",
                metadata={"from_status": from_status, "to_status": self.target_status},
            )
            messages.error(
                request,
                _("Cannot transition from %(status)s")
                % {"status": getattr(obj, f"get_{field}_display")()},
            )
            return redirect(obj)

        with transaction.atomic():
            setattr(obj, field, self.target_status)
            obj._changed_by = request.user.get_username()
            obj._changed_by_user = request.user
            obj._transition_notes = request.POST.get("notes", "")
            obj.save(update_fields=[field, "updated_at"])
        set_audit_context(
            request,
            obj,
            action="status_changed",
            metadata={"from_status": from_status, "to_status": self.target_status},
        )
        messages.success(request, self.success_message)
        return redirect(obj)


def csrf_failure(request, reason=""):
    """LV-215: la pantalla del fallo de CSRF, en vez del 403 crudo de Django.

    Pedido del usuario después de encontrárselo en producción: dejó la página de
    login abierta de un día para otro, la envió con el token de ayer y recibió
    *"Prohibido (403) · La verificación CSRF ha fallado. Solicitud abortada."*
    sobre fondo amarillo. El mensaje es correcto y **no dice qué hacer** — en la
    pantalla de entrada, y sobre un caso perfectamente normal: una pestaña que
    pasó la noche abierta.

    **No se afloja ninguna comprobación.** Sigue siendo un 403 y el POST sigue
    rechazado; lo que cambia es que la respuesta explica que la página caducó y
    ofrece volver a cargarla. Es el mismo criterio de `LV-120`: el mecanismo
    estaba bien, faltaba que se pudiera leer.

    `reason` lo pasa Django y **no se muestra**: dice cosas como "CSRF token from
    POST incorrect", que es exacto para el log y ruido para quien mira la
    pantalla. Se registra y no se imprime.

    Sin `base.html` a propósito: esta página tiene que dibujarse cuando la sesión
    ya no vale, y la plantilla base cuenta con el menú, los permisos y el
    contador de alertas — todo lo que depende de un usuario que acá puede no
    haber. Una página de error que falla al renderizarse deja un 500 encima del
    403.

    **Y se renderiza sin `request` por la misma razón, que no era obvia.** No
    alcanza con no extender `base.html`: `render(request, ...)` corre los
    *context processors* del proyecto, y el de `compliance` pide
    `request.user.has_perm(...)` para el contador de alertas. O sea que la página
    seguía dependiendo del usuario y de una consulta a la base **por una vía
    lateral**, con la plantilla ya limpia. Lo destapó el test que la llama con un
    `RequestFactory` (`AttributeError: 'WSGIRequest' object has no attribute
    'user'`); en el servidor no estallaba porque `AuthenticationMiddleware` deja
    un `AnonymousUser` antes de que se rechace el token, pero apoyar la última
    página que le queda a alguien en ese detalle del orden de los middleware es
    exactamente lo que esta vista quería no hacer.

    `render_to_string` sin `request` no ejecuta ningún context processor. La
    plantilla no pierde nada: `{% static %}` no necesita `request`, y
    `LANGUAGE_CODE` ya traía su `default:'es'` para este caso.
    """
    # `getLogger` en el sitio, como el aviso de CSP unas líneas arriba: este
    # módulo no tiene un logger de módulo y crear uno sólo para esto sería una
    # convención nueva para un solo llamador.
    logging.getLogger("aerocontrol.csrf").warning(
        "csrf_failure %s: %s", request.path, reason
    )
    return HttpResponse(
        render_to_string(
            "core/csrf_failure.html",
            {"login_url": settings.LOGIN_URL, "path": request.path},
        ),
        status=403,
    )


class StartView(LoginRequiredMixin, TemplateView):
    """`LV-398`: «Cómo funciona», la página que explica AeroControl.

    `LoginRequiredMixin` a secas **y no un permiso `view_*`**, que es la excepción
    al contrato de lectura de `AGENTS.md` y por eso se explica: la página no lee
    ningún modelo. Es el resumen de la guía `JEJ-GRI-SS-INS-096` (qué se busca,
    qué se requiere, el proceso, el semáforo y los roles), igual para todos.

    Lo único que cambia según quién mira son los enlaces a pantallas reales, y
    cada uno se ofrece sólo a quien tiene **todos** los permisos de su vista
    (`apps/core/start_guide.py`): sin permiso, el enlace no se dibuja.
    """

    template_name = "core/start.html"

    def get_context_data(self, **kwargs):
        from apps.core.start_guide import requirement_links_for, shortcuts_for

        context = super().get_context_data(**kwargs)
        context["shortcuts"] = shortcuts_for(self.request.user)
        context["requirement_links"] = requirement_links_for(self.request.user)
        return context
