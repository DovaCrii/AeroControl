import calendar
import logging
import uuid
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import quote

from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.db.models import Exists, OuterRef, Prefetch
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.views import View
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import capfirst, slugify

from apps.compliance.alerts import (
    close_alerts_of_archived,
    reopen_alerts_archived_with,
    resolve_expiry_alerts_for,
    sync_permit_alerts,
)
from apps.core.list_summary import DATE, list_summary
from apps.core.audit import add_audit_sibling, set_audit_context
from apps.core.dates import parse_safe_date, parse_safe_month
from apps.core.tenancy import (
    scope_queryset_to_tenant,
    scope_queryset_to_visible_tenants,
)
from apps.core.views import (
    CALENDAR_EVENT_PERMISSIONS,
    CalendarAccessMixin,
    CsvExportMixin,
    HtmxFormMixin,
    ModelPermissionRequiredMixin,
    modal_template,
    ModelViewPermissionRequiredMixin,
    SaveAndAddAnotherMixin,
    SearchMixin,
    StatusTransitionView,
    TenantScopedQuerysetMixin,
    allowed_calendar_types,
    apply_cost_center_filter,
    lookup_by_pk,
)
from apps.core.views import filter_options as core_filter_options
from apps.geo.models import GeoPlan
from .forms import (
    FlightPermissionForm,
    FlightPermissionUpdateForm,
    FlightRecordForm,
    FlightRequestForm,
    FlightRequestNoteForm,
    FlightRequestWorkItemForm,
    NotamReviewForm,
    StatusCorrectionForm,
)
from .dossier import operational_dossier
from .plan_preview import plan_reading
from .permit_attention import (
    attention_items,
    open_sections,
    validity_line,
    waiting_label,
)
from .flight_requests import (
    create_requests_from_plan,
    kmz_contents,
    link_to_permission,
    plan_sections,
    section_kmz,
    sigo_sheet,
)
from .models import (
    FlightPermission,
    FlightLogAnalysis,
    FlightRecord,
    FlightRequest,
    FlightRequestWorkItem,
    NotamReview,
    PreflightAnswer,
    PreflightCheck,
    PreflightChecklist,
)
from .selectors import DAILY_FLIGHT_LIMIT, duty_time_for, format_duration
from apps.registry.models import Aircraft, CostCenter, Operator
from apps.registry.selectors import (
    operating_cost_centers,
    operator_aircraft_compatibility_gaps,
)

logger = logging.getLogger(__name__)

# LV-372 (F-08): un permiso es de la empresa de su faena; un vuelo, de la de su permiso; una
# solicitud SIGO, de la de su faena. Un solo lugar para que lista, detalle y acciones coincidan.
PERMISSION_TENANT_PATH = "cost_center__tenant_id"
RECORD_TENANT_PATH = "permission__cost_center__tenant_id"
REQUEST_TENANT_PATH = "cost_center__tenant_id"
# Un chequeo prevuelo cuelga de una aeronave (sea con vuelo o sin él): la empresa es la suya.
CHECK_TENANT_PATH = "aircraft__tenant_id"


class OList(CsvExportMixin, SearchMixin, ModelViewPermissionRequiredMixin, ListView):
    template_name = "generic/list.html"
    context_object_name = "objects"
    paginate_by = 25

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = capfirst(self.model._meta.verbose_name_plural)
        return context


class OCreate(HtmxFormMixin, ModelPermissionRequiredMixin, CreateView):
    permission_action = "add"
    template_name = "generic/form.html"
    # This app's list URLs are named "permission-list"/"record-list", not the
    # "<model_name>-list" this base class assumed (a pre-existing bug: a
    # successful create crashed with NoReverseMatch, caught by OPS-4's first
    # test that POSTs all the way through FlightPermissionCreate).
    success_url_name = None

    def get_success_url(self):
        return reverse(self.success_url_name or f"{self.model._meta.model_name}-list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("New %(record)s") % {
            "record": self.model._meta.verbose_name
        }
        return context


class FlightPermissionList(
    CsvExportMixin, SearchMixin, ModelViewPermissionRequiredMixin, ListView
):
    model = FlightPermission
    template_name = "operations/permission_list.html"
    # LV-53: own partial (Operators/Aircraft/Validity/Status columns), not the
    # generic created_at/is_active one -- same reason as OperatorList's
    # override (T5.6\F-13): a live-search HTMX response must carry this
    # list's own columns, or the search result collapses to the generic ones.
    htmx_template_name = "operations/_permission_rows.html"
    context_object_name = "objects"
    paginate_by = 25
    # LV-280: sólo las columnas que tienen un valor propio que ordenar. Operadores
    # y Aeronaves son relaciones M2M (no hay un valor que ordene la fila), así que
    # quedan como encabezado simple. «Vigencia» ordena por la fecha de término.
    tenant_scope = PERMISSION_TENANT_PATH
    sortable_columns = {
        "number": "internal_folio",
        "cost_center": "cost_center__code",
        "validity": "valid_until",
        "status": "status",
    }
    # R2.2/R2.3: internal_folio is the identifier every screen actually
    # shows now; permission_number (the DGAC folio) stays searchable too,
    # it just is not always present. R2.7: the placeholder ("Search number,
    # purpose, location...") promised purpose/location matches that
    # search_fields never actually had -- purpose_detail (not the now-closed
    # `purpose` code) is the free text a search box should match.
    search_fields = [
        "internal_folio",
        "permission_number",
        "purpose_detail",
        "location",
    ]
    # Explicit override: the default (self.model._meta.fields) silently drops
    # ManyToManyFields (operators/aircraft_fleet live in _meta.many_to_many,
    # not _meta.fields), so without this the CSV export would quietly lose
    # its two most useful columns instead of erroring.
    csv_fields = [
        FlightPermission._meta.get_field(name)
        for name in (
            "internal_folio",
            "permission_number",
            "operators",
            "aircraft_fleet",
            "cost_center",
            "purpose",
            "valid_from",
            "valid_until",
            "location",
            "region",
            "commune",
            "area_name",
            "latitude",
            "longitude",
            "radius_km",
            # LV-221: la exportación lleva **metros**, la unidad en que se opera y
            # en que ahora se guarda. `max_altitude_ft` queda fuera a propósito:
            # es el valor histórico tal como se escribió, y exportar las dos
            # columnas invitaría a leer la vieja como si siguiera vigente.
            "max_altitude_m",
            "status",
        )
    ]

    def get_queryset(self):
        queryset = (
            super()
            .get_queryset()
            # LV-512: `Operator` no tiene orden propio y la fila muestra «el primero +N»;
            # sin esto, cuál sale primero cambiaba de una carga a otra.
            .prefetch_related(
                Prefetch("operators", queryset=Operator.objects.order_by("full_name")),
                "aircraft_fleet",
            )
            # LV-325: ¿tiene ya una renovación viva? Una sola subconsulta en la
            # misma consulta de la lista, para ofrecer «Renovar» sin una por fila.
            .annotate(
                has_active_renewal=Exists(
                    FlightPermission.objects.filter(
                        renews=OuterRef("pk"), is_active=True
                    )
                )
            )
            # LV-192: la columna de faena lee `cost_center.code`, que sin esto
            # cuesta una consulta por fila — 25 por página, en el listado que se
            # abre para elegir qué permiso mirar.
            .select_related("cost_center")
        )
        status = self.request.GET.get("status", "")
        if status in dict(FlightPermission.STATUS_CHOICES):
            queryset = queryset.filter(status=status)
        # OPS-4: a permission now covers a range, so "on or after date_from" /
        # "on or before date_to" become an overlap test against that range,
        # not an equality test against a single flight_date.
        date_from = parse_safe_date(self.request.GET.get("date_from"))
        if date_from:
            queryset = queryset.filter(valid_until__gte=date_from)
        date_to = parse_safe_date(self.request.GET.get("date_to"))
        if date_to:
            queryset = queryset.filter(valid_from__lte=date_to)
        # LV-135: **el defecto es lo vigente.** `SearchMixin` sin el parámetro no
        # filtra nada, y desde que un permiso se puede archivar eso mostraría lo
        # archivado mezclado con lo activo -- justo lo que archivar viene a
        # evitar. Se ve archivado sólo al pedirlo, y desde ahí se restaura.
        if self.request.GET.get("is_active") not in {"active", "archived"}:
            queryset = queryset.filter(is_active=True)
        # LV-288: «Estado» se ordena por **lo que la columna muestra**. La celda dice
        # «Caducado» para un aprobado con la vigencia vencida (`has_lapsed`), pero el
        # mixin ordena por el código guardado, y entonces los caducados quedaban
        # repartidos entre los aprobados: una columna que no parecía ordenada. El
        # orden es el del ciclo —solicitado, aprobado, completado, caducado,
        # rechazado— y no el alfabético de la etiqueta, que cambia con el idioma.
        column, direction = self._requested_sort()
        if column == "status":
            queryset = self._order_by_shown_status(queryset, direction)
        elif not column:
            # LV-301, pedido del usuario (2026-10-13): *«al ingresar a los permisos,
            # que siempre me muestre primero los últimos generados»*. Sin un orden
            # elegido la lista salía por número ascendente, así que el permiso recién
            # creado quedaba al final, en la última página. El folio desempata a los
            # creados en el mismo instante (una importación) y `pk` cierra la secuencia
            # para que la paginación no repita ni pierda filas.
            queryset = queryset.order_by("-created_at", "-internal_folio", "pk")
        return queryset

    @staticmethod
    def _order_by_shown_status(queryset, direction):
        from django.db.models import Case, IntegerField, Q, Value, When

        today = timezone.localdate()
        lapsed = Q(status=FlightPermission.STATUS_EXPIRED) | Q(
            status=FlightPermission.STATUS_APPROVED, valid_until__lt=today
        )
        # `lapsed` va **antes** que `approved`: un `When` ya resuelto no se revisa.
        rank = Case(
            When(status=FlightPermission.STATUS_REQUESTED, then=Value(0)),
            When(lapsed, then=Value(3)),
            When(status=FlightPermission.STATUS_APPROVED, then=Value(1)),
            When(status=FlightPermission.STATUS_COMPLETED, then=Value(2)),
            When(status=FlightPermission.STATUS_DENIED, then=Value(4)),
            default=Value(5),
            output_field=IntegerField(),
        )
        prefix = "-" if direction == "desc" else ""
        return queryset.annotate(status_rank=rank).order_by(
            f"{prefix}status_rank", "internal_folio", "pk"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            title=_("Permissions"),
            status_choices=FlightPermission.STATUS_CHOICES,
            current_status=self.request.GET.get("status", ""),
            current_is_active=self.request.GET.get("is_active", ""),
        )
        # LV-53: SearchMixin's is_filtered only knows about q/is_active, not
        # this list's own status/date_from/date_to -- widen it so "cleared
        # filters" offers correctly when only those are set.
        context["is_filtered"] = context["is_filtered"] or bool(
            self.request.GET.get("status")
            or self.request.GET.get("date_from")
            or self.request.GET.get("date_to")
        )
        # LV-325: «Renovar» en la fila, con las mismas condiciones que en la ficha
        # (`can_be_renewed` + los dos permisos que renovar necesita), pero sin
        # preguntar fila por fila: la anotación de `get_queryset` ya lo sabe.
        can_renew_perms = self.request.user.has_perm(
            "operations.add_flightpermission"
        ) and self.request.user.has_perm("geo.add_geoplan")
        for row in context["objects"]:
            row.can_renew_row = (
                can_renew_perms
                and row.is_active
                and row.status in FlightPermission.RENEWABLE_STATUSES
                and not row.has_active_renewal
            )
        # LV-198: los rótulos del índice de borradores, **traducidos acá y no con
        # `{% translate %}` en la plantilla**, y no por gusto: ese tag **no traduce
        # un literal que contiene `%(count)s`** — devuelve el inglés mientras
        # `gettext` con la misma cadena devuelve el español, comprobado en
        # aislamiento con `Template(...).render()` contra `gettext()` lado a lado.
        # El JS necesita la cadena **con** su marcador para poder poner el número,
        # así que el marcador no se puede evitar; lo que se evita es el tag.
        #
        # Las dos formas del plural van sueltas y no por `ngettext` porque quien
        # elige es el JS: no sabe cuántos hay hasta leer `localStorage`.
        context["draft_index_labels"] = {
            "one": _("You have %(count)s unfinished draft in this browser."),
            "many": _("You have %(count)s unfinished drafts in this browser."),
        }
        # LV-512: el encabezado de una línea (total, pendientes y filtros activos).
        context["pending_count"] = scope_queryset_to_tenant(
            FlightPermission.objects.filter(
                is_active=True, status=FlightPermission.STATUS_REQUESTED
            ),
            self.request.user,
            PERMISSION_TENANT_PATH,
        ).count()
        count = context["page_obj"].paginator.count
        list_summary(
            context,
            self.request.GET,
            (
                ("q", _("Search"), None),
                ("status", _("Status"), FlightPermission.STATUS_CHOICES),
                ("date_from", _("From date"), DATE),
                ("date_to", _("To date"), DATE),
                (
                    "is_active",
                    _("Show"),
                    (("archived", _("Archived")), ("active", _("Not archived"))),
                ),
            ),
            more=("date_from", "date_to"),
            total=ngettext("%(counter)s permit", "%(counter)s permits", count)
            % {"counter": count},
        )
        return context


class FlightPermissionCreate(OCreate):
    model = FlightPermission
    form_class = FlightPermissionForm
    success_url_name = "permission-list"
    # LV-151: plantilla propia, agrupada por tramos. `generic/form.html` dibuja
    # diecisiete campos en una columna y no deja poner la barra de búsqueda
    # arriba de los dos rosters (crispy dibuja el checkbox múltiple con su propia
    # plantilla del paquete). Mismo camino que LV-36 tomó con el centro de costo.
    template_name = "operations/permission_form.html"

    def get_form_kwargs(self):
        # LV-153: el formulario recorta los planes que ofrece a los que esta
        # persona puede vincular (`geo.change_geoplan`).
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        # LV-197: el alta deja de pedir las casillas que el plan provee, así que
        # necesita **la misma puerta de escape** que la edición tiene desde
        # `LV-166`. Sin esto, el escape existiría en una de las dos pantallas y no
        # en la otra: exactamente la mitad que falta y que este día ya corrigió
        # tres veces (`R10.2` al vincular, `LV-199` al desvincular, `LV-203` al
        # archivar). El caso es el mismo que motivó el escape: una resolución de
        # la DGAC que trae otra coordenada.
        kwargs["manual_location"] = self.request.GET.get("ubicacion") == "manual"
        renewed = getattr(self, "renewed", None)
        if renewed is not None:
            # LV-320: la ubicación copiada tiene que verse para revisarse, y el
            # `renews` tiene que estar en la instancia **antes** de validar: es lo
            # que `FlightPermission.clean()` lee para comparar la faena.
            kwargs["manual_location"] = True
            kwargs["instance"] = FlightPermission(renews=renewed)
        return kwargs

    # LV-320: lo que se copia al borrador de la renovación. **No** están: número
    # DGAC, estado (nace «solicitado»), vigencia ni su motivo, documentos,
    # historial, `max_altitude_ft` (valor histórico) ni solicitudes SIGO.
    RENEWAL_COPIED_FIELDS = (
        "cost_center",
        "purpose",
        "purpose_detail",
        "location",
        "region",
        "commune",
        "area_name",
        "latitude",
        "longitude",
        "radius_km",
        "max_altitude_m",
        "area_type",
    )

    def _renewal_guard(self):
        """LV-320: resuelve `?renueva=<pk>`. Devuelve una respuesta si no procede.

        Pide además `geo.add_geoplan`, porque renovar crea un plan (la copia). Se
        comprueba **explícitamente** y no sólo por el mixin, que mira un permiso.
        El anterior se busca dentro del tenant: de otro tenant es 404.
        """
        self.renewed = None
        raw = self.request.GET.get("renueva")
        if not raw:
            return None
        user = self.request.user
        if not user.has_perm("geo.add_geoplan"):
            raise PermissionDenied
        queryset = scope_queryset_to_tenant(
            FlightPermission.objects.filter(is_active=True),
            user,
            "cost_center__tenant_id",
        )
        previous = lookup_by_pk(queryset, raw)
        if previous is None:
            raise Http404
        if not previous.can_be_renewed:
            messages.error(
                self.request,
                _(
                    "%(folio)s cannot be renewed: it is not approved, completed or "
                    "expired, or it has already been renewed."
                )
                % {"folio": previous.internal_folio},
            )
            return redirect(previous)
        self.renewed = previous
        return None

    def get(self, request, *args, **kwargs):
        return self._renewal_guard() or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self._renewal_guard() or super().post(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()
        renewed = getattr(self, "renewed", None)
        if renewed is not None:
            for name in self.RENEWAL_COPIED_FIELDS:
                initial[name] = getattr(renewed, name)
            initial["cost_center"] = renewed.cost_center_id
            initial["operators"] = list(renewed.operators.values_list("pk", flat=True))
            initial["aircraft_fleet"] = list(
                renewed.aircraft_fleet.values_list("pk", flat=True)
            )
        elif self.request.method == "GET":
            # LV-376 (fase 1a): «Nuevo permiso» desde la fila de una faena de Cumplimiento
            # (`?cost_center=<pk>`). Sólo se precarga lo que el formulario OFRECE (su propio
            # queryset, activo y dentro de los tenants de la persona): una faena de otra
            # empresa, archivada, inexistente o un valor que no es un UUID se ignora sin
            # error y el formulario sale en blanco, como siempre.
            centre = self._preselected_cost_center()
            if centre is not None:
                initial["cost_center"] = centre.pk
        return initial

    def _preselected_cost_center(self):
        raw = self.request.GET.get("cost_center")
        if not raw:
            return None
        offered = self.form_class.base_fields["cost_center"].queryset.filter(
            is_active=True
        )
        return lookup_by_pk(
            scope_queryset_to_tenant(offered, self.request.user, "tenant_id"), raw
        )

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if getattr(self, "renewed", None) is not None:
            # La geografía viene del permiso anterior y su plan se copia solo.
            form.fields.pop("source_plan", None)
        return form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        renewed = getattr(self, "renewed", None)
        context["renewed"] = renewed
        if renewed is not None:
            context["title"] = _("Renew %(folio)s") % {"folio": renewed.internal_folio}
        return context

    def _save_renewal(self, form):
        """LV-320: guarda el permiso, copia el plan y deja la auditoría, todo junto."""
        previous = self.renewed
        # Lo que el formulario no dibuja pero la renovación hereda: el aeródromo
        # (con su distancia) y la procedencia de región y comuna.
        for name in ("amc", "amc_distance_km", "region_source", "commune_source"):
            setattr(form.instance, name, getattr(previous, name))
        try:
            with transaction.atomic():
                response = super().form_valid(form)
                new_plan = None
                original = (
                    previous.geo_plans.filter(is_active=True)
                    .order_by("-created_at")
                    .first()
                )
                if original is not None:
                    new_plan = original.copy_for_renewal(self.object, self.request.user)
                    fill_permission_from_plan(new_plan, self.object)
                # LV-325: los avisos de 45 y 30 días del permiso anterior ya
                # cumplieron su trabajo (pedir la carta y renovar): se cierran con
                # el folio de la renovación como motivo, en la misma transacción.
                resolve_expiry_alerts_for(
                    previous,
                    reason=_("Renewal started: %(folio)s")
                    % {"folio": self.object.internal_folio},
                    source=self.object,
                )
                set_audit_context(
                    self.request,
                    self.object,
                    action="permission_renewed",
                    metadata={
                        "previous": previous.internal_folio,
                        "new": self.object.internal_folio,
                        "plan_copied": new_plan.folio if new_plan else None,
                    },
                )
        except IntegrityError:
            messages.error(
                self.request,
                _("%(folio)s has already been renewed.")
                % {"folio": previous.internal_folio},
            )
            self.object = None
            return redirect(previous)
        messages.success(
            self.request,
            _("%(new)s renews %(previous)s.")
            % {"new": self.object.internal_folio, "previous": previous.internal_folio},
        )
        if new_plan is not None:
            messages.info(
                self.request,
                _("The plan %(old)s was copied as %(new)s, with the same KMZ.")
                % {"old": original.folio, "new": new_plan.folio},
            )
        return response

    def form_valid(self, form):
        """B4.4: warn (do not block) when an assigned operator has no current
        qualification matching an assigned aircraft's model.

        The M2M rosters (operators, aircraft_fleet) only exist on self.object
        once form.save_m2m() has run, which happens inside
        super().form_valid() -- so the check has to come after it, not before.
        """
        if getattr(self, "renewed", None) is not None:
            response = self._save_renewal(form)
            if self.object is None:
                return response
        else:
            response = super().form_valid(form)
        # LV-153: el plan elegido en el alta rellena los huecos de ubicación,
        # **después** de que el permiso existe: no se puede vincular un plan a
        # una fila que todavía no tiene pk. Misma función que usa la puerta de la
        # ficha, así que las dos escriben la misma bitácora.
        plan = form.cleaned_data.get("source_plan")
        if plan is not None:
            # LV-368 (fase 5): la misma función que la ficha y la edición; ver su docstring.
            link_plan_with_record(
                self.request,
                plan,
                self.object,
                primary=False,
                level=messages.info,
                nothing_filled=linked_nothing_filled(),
            )
        gaps = operator_aircraft_compatibility_gaps(
            self.object.operators.all(), self.object.aircraft_fleet.all()
        )
        aircraft_by_operator = {}
        for operator, aircraft in gaps:
            aircraft_by_operator.setdefault(operator, []).append(aircraft)
        for operator, aircraft_list in aircraft_by_operator.items():
            messages.warning(
                self.request,
                _(
                    "%(operator)s has no current qualification matching: "
                    "%(aircraft)s. The permission was saved; review the "
                    "operator's qualifications."
                )
                % {
                    "operator": operator,
                    "aircraft": ", ".join(str(a) for a in aircraft_list),
                },
            )
        return response


class FlightPermissionUpdate(
    TenantScopedQuerysetMixin, HtmxFormMixin, ModelPermissionRequiredMixin, UpdateView
):
    """R2.1: the only way to correct a permission used to be /admin/ -- there
    was no FlightPermissionUpdate/permission-update at all. Same pattern as
    RegistryUpdate; local rather than shared because this app's success URL
    ("permission-list", not "flightpermission-list") already needed its own
    override, same reason OCreate does."""

    model = FlightPermission
    # LV-101: not FlightPermissionForm -- the update variant drops `status`,
    # which turned this screen into a back door around every transition guard.
    form_class = FlightPermissionUpdateForm
    # LV-151: la misma plantilla que el alta -- el tramo del roster es donde más
    # se trabaja al corregir un permiso, y dos formas distintas de la misma
    # pantalla es cómo una de las dos se queda atrás.
    template_name = "operations/permission_form.html"
    permission_action = "change"
    tenant_path = "cost_center__tenant_id"

    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)

    def get_success_url(self):
        return reverse("permission-list")

    def get_form_kwargs(self):
        # LV-166: `?ubicacion=manual` devuelve las casillas de ubicación que el
        # plan provee. Es la puerta para el papel de la DGAC, que es de más
        # autoridad que lo que se preparó antes de presentar -- la misma razón
        # por la que `fill_location_gaps` rellena sin pisar.
        kwargs = super().get_form_kwargs()
        kwargs["manual_location"] = self.request.GET.get("ubicacion") == "manual"
        # LV-368 (fase 5): la edición ofrece el plan, así que el formulario necesita saber
        # quién mira: acota el selector por empresa y por `change_geoplan`, como el alta.
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        """Guarda el permiso y, si se eligió un plan, lo vincula **por la misma puerta que la ficha**.

        LV-368 (fase 5). «Cambiar» el plan es desvincular el que había y vincular el nuevo, los dos por
        `unlink_plan_with_record`/`link_plan_with_record` (auditoría y bitácora incluidas): no hay una
        segunda escritura que pueda divergir de la de la ficha. Se hace **después** de guardar, así que
        el relleno (`fill_location_gaps`, que sólo llena huecos) parte de lo que la persona acaba de
        escribir y nunca lo pisa. Todo en una transacción: o queda el plan nuevo, o queda el anterior.
        """
        plan = form.cleaned_data.get("source_plan")
        if plan is None:
            return super().form_valid(form)
        with transaction.atomic():
            response = super().form_valid(form)
            replaced = list(
                self.object.geo_plans.filter(is_active=True).exclude(pk=plan.pk)
            )
            for old in replaced:
                unlink_plan_with_record(self.request, old, self.object, primary=False)
            link_plan_with_record(
                self.request,
                plan,
                self.object,
                primary=False,
                level=messages.info,
                nothing_filled=linked_nothing_filled(),
            )
            for old in replaced:
                messages.info(
                    self.request,
                    _("Plan %(old)s was unlinked: %(new)s replaces it.")
                    % {"old": old.folio, "new": plan.folio},
                )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("Edit %(record)s") % {
            "record": self.model._meta.verbose_name
        }
        return context


class FlightPermissionDetail(
    TenantScopedQuerysetMixin, ModelViewPermissionRequiredMixin, DetailView
):
    model = FlightPermission
    template_name = "operations/permission_detail.html"
    context_object_name = "permission"
    tenant_path = "cost_center__tenant_id"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(is_active=True)
            .prefetch_related("operators", "aircraft_fleet")
        )

    @staticmethod
    def _derived_location(permission):
        """`LV-220` (b): la comuna y la región deducidas de las coordenadas.

        **Sólo cuando la ficha no las tiene declaradas.** Un permiso con región
        en el papel no necesita que se la deduzcan, y sobreponerle una inferencia
        sería reemplazar el dato bueno por uno aproximado.

        **Se calcula al dibujar y no se guarda**, que es la mitad de por qué la
        (a) dejó esto sin hacer: `FlightPermission.region` no tiene ningún campo
        de procedencia, así que una región escrita ahí es indistinguible de una
        copiada del papel DGAC. Mientras el modelo no sepa distinguirlas, lo
        derivado vive en el contexto de la vista y la plantilla lo rotula.

        `locate` devuelve `None` fuera de cobertura, y ese `None` se propaga: la
        ficha vuelve a decir "Sin informar", que es la respuesta honesta.
        """
        if permission.region or permission.commune:
            return None
        if permission.latitude is None or permission.longitude is None:
            return None
        from apps.geo.administrative import locate

        return locate(float(permission.latitude), float(permission.longitude))

    @staticmethod
    def _suggested_folio(permission):
        """LV-231: el número que la autorización DGAC trae escrito.

        **Sólo cuando la casilla está vacía.** Un permiso que ya tiene folio no
        necesita que se lo sugieran, y sobreponerle una lectura del PDF sería
        reemplazar un dato que alguien verificó por una heurística -- el mismo
        criterio que `LV-220` fija para la región.

        **Se calcula al dibujar y no se guarda**, y esa es la decisión de la
        fila: extraer de un PDF es heurística, así que el número se **propone**
        para confirmar, con su origen a la vista, y el camino de teclearlo sigue
        intacto si la extracción falla. Un folio equivocado escrito solo es peor
        que un folio en blanco, porque el equivocado nadie lo revisa.
        """
        if (permission.permission_number or "").strip():
            return None
        return read_dgac_folio(permission)

    @staticmethod
    def _insurance_limit(permission):
        """LV-287: hasta cuándo puede llegar esta solicitud por el seguro de sus
        aeronaves, o None. Sólo para permisos solicitados (ver `permit_rules`)."""
        from .permit_rules import insurance_cutoff

        if permission.status != FlightPermission.STATUS_REQUESTED:
            return None
        cutoff = insurance_cutoff(list(permission.aircraft_fleet.all()))
        if cutoff is None:
            return None
        limit, aircraft = cutoff
        return {
            "limit": limit.isoformat(),
            "aircraft": aircraft.registration,
            "expiry": aircraft.insurance_expiry.isoformat(),
            "exceeded": bool(permission.valid_until and permission.valid_until > limit),
        }

    def get_context_data(self, **kwargs):
        from apps.compliance.attachments import attached_documents_context

        context = super().get_context_data(**kwargs)
        context["suggested_folio"] = self._suggested_folio(self.object)
        # LV-107: "¿esta operación está completa y documentada?" respondida acá,
        # en vez de abriendo cinco pantallas y acordándose de todas. Composición
        # pura de lo que ya existe -- ver apps/operations/dossier.py.
        # LV-130: con el usuario, para que cada renglón traiga sólo el atajo que
        # esta persona puede ejecutar.
        context["dossier"] = operational_dossier(self.object, self.request.user)
        context["insurance_limit"] = self._insurance_limit(self.object)
        # LV-238: los chequeos prevuelo de este permiso (con o sin vuelo todavía) y si
        # quien mira puede empezar uno: sólo en un permiso aprobado —el que autoriza
        # volar— y con el permiso de registrar un vuelo, el mismo de `UX-29`.
        context["preflight_checks"] = list(
            self.object.preflight_checks.filter(is_active=True)
            .select_related("aircraft", "flight_record")
            .order_by("-planned_date", "-created_at")[:15]
        )
        context["can_start_preflight"] = (
            self.object.status == FlightPermission.STATUS_APPROVED
            and self.object.aircraft_fleet.exists()
            and self.request.user.has_perm("operations.add_flightrecord")
        )
        context["derived_location"] = self._derived_location(self.object)
        # LV-320: la cadena de renovaciones y el botón. Renovar crea un permiso y
        # un plan, así que sólo se ofrece a quien tiene **los dos** permisos.
        context["active_renewal"] = self.object.active_renewal
        context["can_renew"] = (
            context["active_renewal"] is None
            and self.object.can_be_renewed
            and self.request.user.has_perm("operations.add_flightpermission")
            and self.request.user.has_perm("geo.add_geoplan")
        )
        # R10.2: los planes que se pueden cruzar con este permiso -- los de su
        # mismo centro de costo que todavía no están vinculados a ninguno.
        # Excluir los ya vinculados a **otro** permiso es deliberado: reasignar
        # un plan de un permiso a otro es un movimiento distinto, y ofrecerlo
        # entre iguales invitaría a hacerlo sin querer.
        context["linkable_plans"] = GeoPlan.objects.filter(
            cost_center=self.object.cost_center,
            flight_permission__isnull=True,
            is_active=True,
        ).order_by("-created_at")
        # LV-368 (fase 5): la sección «Ubicación y área» lee el plan vinculado con **la misma lectura**
        # que la vista previa del formulario (`plan_reading`: tabla, modalidad, AMC, comuna y región, y
        # el mini-mapa). Sólo con `view_geoplan`: es el permiso de leer un plan, y la lectura es suya.
        context["linked_plan_reading"] = None
        if self.request.user.has_perm("geo.view_geoplan"):
            linked = next(
                (plan for plan in self.object.geo_plans.all() if plan.is_active), None
            )
            if linked is not None:
                context["linked_plan_reading"] = plan_reading(linked)
        # LV-72: the SIGO trace shows *who, with what role, when*. The role is
        # the user's groups, prefetched here rather than resolved per row --
        # `{{ h.changed_by_user.groups.all }}` in the template would be one
        # query per history entry (the shape V.18/V.19 already cost this
        # project twice).
        # Oldest first, unlike the model's default: SIGO numbers the trace 1..N
        # in the order things happened, and "in what order" is half of what the
        # screen is for.
        context["history"] = (
            self.object.history.select_related("changed_by_user")
            .prefetch_related("changed_by_user__groups")
            .order_by("sequence")
        )
        context["flight_records"] = self.object.records.filter(is_active=True)
        # OPS-5: attachments (additional letters/correspondence) through the
        # existing generic Document pipeline -- FlightPermission is already in
        # DOCUMENTABLE_MODELS (apps/compliance/forms.py), this just surfaces
        # them here and links to the existing upload form, pre-filled.
        #
        # R10.6: era una copia propia de esta consulta, escrita antes de que
        # existiera `attached_documents_context`. Sobrevivió a LV-92 y LV-104,
        # así que el permiso -- la ficha donde más papeles se acumulan -- era la
        # única sin agrupación por categoría, sin "Subir varios" y sin el modal
        # de "Ver". Una sección, una implementación.
        context.update(attached_documents_context(self.request.user, self.object))
        # R2.5: a single dropdown instead of one button per transition -- most
        # visits do not change the status at all, and the previous row of
        # colour-coded buttons was more chrome than the decision warranted.
        # Full URLs (not the bare "approve"/"deny" slug the old template
        # built into "{{ action }}/") so the JS that swaps the form's action
        # before submit does not have to know the URL structure.
        if self.object.status == "requested" and self.request.user.has_perm(
            "operations.change_flightpermission"
        ):
            actions = [
                (_("Approve"), reverse("permission-approve", args=[self.object.pk])),
                (_("Deny"), reverse("permission-deny", args=[self.object.pk])),
            ]
        # LV-155: acá se ofrecía "Completar" a un permiso aprobado. Retirado a
        # pedido del usuario, textual: *"completado no debe salir luego de
        # aprobado; es caducado y final se archiva, o se deja en el filtro con
        # vuelos ya terminado el período y listo, esa es la línea"*. Un permiso
        # aprobado ya no tiene siguiente paso que apretar: caduca solo cuando se
        # cierra su vigencia (`expire_permissions`, LV-83) y de ahí se archiva.
        #
        # Paso 1 del retiro, como `LV-78` y `LV-103`: **nada se borra**. La vista
        # `FlightPermissionComplete`, su URL y su compuerta del PDF siguen
        # enteras, y el valor sigue en `STATUS_CHOICES` para que el filtro del
        # listado encuentre las filas que ya lo tienen. Revertir es descomentar.
        else:
            actions = []
        context["status_actions"] = actions
        # LV-368 (fase 1): la jerarquía de la ficha, decidida **acá** y con lo que ya
        # se calculó arriba -- ni una consulta nueva ni una regla en la plantilla.
        context["waiting_label"] = waiting_label(self.object)
        context["attention_items"] = attention_items(
            self.object,
            suggested_folio=context["suggested_folio"],
            insurance_limit=context["insurance_limit"],
            dossier=context["dossier"],
            derived_location=context["derived_location"],
        )
        context["open_sections"] = open_sections(
            self.object,
            dossier=context["dossier"],
            derived_location=context["derived_location"],
            preflight_checks=context["preflight_checks"],
        )
        context["validity_line"] = validity_line(self.object)
        return context


def has_dgac_authorization(permission):
    """Whether the signed DGAC operation authorization is on file (LV-51/LV-64).

    Extracted from the mixin below when LV-101 added the correction route: the
    guard is about a fact in the world, so both routes have to ask the same
    question. A second copy is how one of them quietly stops asking it.

    Deliberately **not** "dgac-flight-permit" -- that is the letter that goes
    *to* the DGAC as part of the request, and it can exist long before any
    approval.
    """
    from apps.compliance.models import Document

    return Document.objects.filter(
        content_type=ContentType.objects.get_for_model(type(permission)),
        object_id=permission.pk,
        doc_type__code="dgac-rpa-operation-authorization",
        is_current_version=True,
        is_active=True,
    ).exists()


def read_dgac_folio(permission):
    """LV-231: el folio que declara la autorización DGAC adjunta a este permiso.

    Vive al lado de `has_dgac_authorization` y busca **el mismo documento**, por
    la misma razón que aquélla se extrajo del mixin: es un hecho del mundo, y una
    segunda forma de preguntar por el mismo papel es cómo una de las dos deja de
    encontrarlo.

    Devuelve `None` ante cualquier duda -- sin PDF, con el archivo ilegible, o
    cuando el patrón encuentra dos números distintos.
    """
    from apps.compliance.models import Document
    from apps.compliance.storage import get_document_storage

    from .dgac_pdf import folio_from_pdf

    document = (
        Document.objects.filter(
            content_type=ContentType.objects.get_for_model(type(permission)),
            object_id=permission.pk,
            doc_type__code="dgac-rpa-operation-authorization",
            is_current_version=True,
            is_active=True,
        )
        .exclude(file_path="")
        .order_by("-created_at")
        .first()
    )
    if document is None:
        return None
    try:
        with get_document_storage().open(document.file_path) as stream:
            return folio_from_pdf(stream)
    except Exception:  # noqa: BLE001 - un archivo ausente es "sin sugerencia"
        logger.info("dgac_folio_file_unavailable", exc_info=True)
        return None


def read_dgac_window(permission):
    """LV-295: la vigencia `(desde, hasta)` que declara la autorización DGAC adjunta.

    Busca **el mismo documento** que `read_dgac_folio` y devuelve `None` ante cualquier
    duda (sin PDF, ilegible, o dos rangos distintos): la compuerta de aprobación sólo
    cruza cuando hay una lectura inequívoca.
    """
    from apps.compliance.models import Document
    from apps.compliance.storage import get_document_storage

    from .dgac_pdf import window_from_pdf

    document = (
        Document.objects.filter(
            content_type=ContentType.objects.get_for_model(type(permission)),
            object_id=permission.pk,
            doc_type__code="dgac-rpa-operation-authorization",
            is_current_version=True,
            is_active=True,
        )
        .exclude(file_path="")
        .order_by("-created_at")
        .first()
    )
    if document is None:
        return None
    try:
        with get_document_storage().open(document.file_path) as stream:
            return window_from_pdf(stream)
    except Exception:  # noqa: BLE001 - un archivo ausente es "sin lectura"
        logger.info("dgac_window_file_unavailable", exc_info=True)
        return None


class PermissionFolioFromPdf(ModelPermissionRequiredMixin, View):
    """LV-231: escribir el folio que el PDF de la DGAC trae, al confirmarlo.

    ⚠️ **Vuelve a leer el PDF y no acepta ningún número del formulario.** Ese es
    el punto de seguridad de esta vista: si el botón llevara el valor sugerido en
    un campo oculto, "confirmar la sugerencia" sería un camino para escribir
    cualquier folio -- y encima uno que la ficha presentaría después como leído
    del papel. El cliente manda la intención; el número lo pone el servidor.

    **No pisa un folio ya escrito**, por la misma razón por la que la sugerencia
    no se dibuja cuando la casilla tiene algo: lo tecleado con el papel en
    pantalla vale más que una heurística.
    """

    model = FlightPermission
    permission_action = "change"

    def post(self, request, pk):
        permission = get_object_or_404(
            scope_queryset_to_tenant(
                self.model.objects.all(), request.user, PERMISSION_TENANT_PATH
            ),
            pk=pk,
            is_active=True,
        )
        if (permission.permission_number or "").strip():
            messages.info(
                request,
                _("This permit already has a DGAC folio; it was left untouched."),
            )
            return redirect(permission)
        folio = read_dgac_folio(permission)
        if not folio:
            messages.error(
                request,
                _("The DGAC authorization does not state a number that can be read."),
            )
            return redirect(permission)
        permission.permission_number = folio
        permission.save(update_fields=["permission_number", "updated_at"])
        messages.success(
            request,
            _("DGAC folio %(folio)s taken from the authorization PDF.")
            % {"folio": folio},
        )
        return redirect(permission)


class PermissionPlanPreview(ModelViewPermissionRequiredMixin, View):
    """LV-368 (fase 4): «lo que trae el plan», el fragmento que el formulario del permiso pide al elegir uno.

    **Sólo lectura y sin efectos**: no vincula ni rellena nada (el relleno ocurre al guardar, LV-153), así
    que basta `geo.view_geoplan` --el permiso de leer un plan--, no el de modificarlo. Se acota por tenant
    **y** por centro de costo: un plan o una faena de otra empresa responde 404 (no «vacío»: un vacío
    confirmaría que existe), y un plan de otra faena de la misma empresa responde con un aviso, porque ese
    caso es una equivocación al elegir y no una brecha.

    Sin `plan` devuelve el estado vacío con su ayuda: el formulario lo pide al cargar y al cambiar la faena.
    """

    model = GeoPlan
    template_name = "operations/_plan_preview.html"

    def get(self, request):
        user = request.user
        cost_center = None
        raw_cost_center = request.GET.get("cost_center", "")
        if raw_cost_center:
            cost_center = lookup_by_pk(
                scope_queryset_to_tenant(
                    CostCenter.objects.filter(is_active=True), user
                ),
                raw_cost_center,
            )
            if cost_center is None:
                raise Http404
        raw_plan = request.GET.get("plan", "")
        if not raw_plan:
            return render(request, self.template_name, {})
        plan = lookup_by_pk(
            scope_queryset_to_tenant(
                GeoPlan.objects.filter(is_active=True).select_related("cost_center"),
                user,
                "cost_center__tenant_id",
            ),
            raw_plan,
        )
        if plan is None:
            raise Http404
        if cost_center is not None and plan.cost_center_id != cost_center.pk:
            return render(request, self.template_name, {"mismatch": plan.cost_center})
        return render(request, self.template_name, {"reading": plan_reading(plan)})


class NotamReviewCreate(ModelPermissionRequiredMixin, View):
    """LV-218(b): dejar en el expediente que alguien revisó los NOTAM.

    **Es la mitad de `LV-218` que no depende de la DGAC.** El paso (a) puso el
    enlace al IFIS; el cruce automático espera saber si hay una fuente
    estructurada. Mientras tanto, esto cierra el renglón con **una afirmación
    humana**, que es exactamente lo que la norma pide y lo contrario de una
    máquina que puede leer "no hay avisos" cuando no pudo leer nada.

    Lleva formulario, al revés que `WeatherReviewCreate`: ahí los números los
    trae el proveedor, y acá lo que se registra es **lo que la persona leyó**.
    Por eso `GET` dibuja y `POST` guarda, en vez de ser sólo `POST`.

    El día se **propone** desde la vigencia del permiso —que es el día que se
    vuela— y queda editable: se puede revisar el lunes lo que se vuela el jueves.
    """

    model = NotamReview
    permission_action = "add"

    def _permission(self, pk):
        return get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.all(),
                self.request.user,
                PERMISSION_TENANT_PATH,
            ),
            pk=pk,
            is_active=True,
        )

    def get(self, request, pk):
        permission = self._permission(pk)
        form = NotamReviewForm(
            initial={
                "target_date": permission.valid_from or timezone.localdate(),
            }
        )
        return render(
            request,
            "operations/notam_review_form.html",
            {"permission": permission, "form": form},
        )

    def post(self, request, pk):
        permission = self._permission(pk)
        form = NotamReviewForm(request.POST)
        if not form.is_valid():
            return render(
                request,
                "operations/notam_review_form.html",
                {"permission": permission, "form": form},
            )
        review = form.save(commit=False)
        review.permission = permission
        review.reviewed_by = request.user
        # La consulta tal como estaba al revisar. Si el aeródromo declarado del
        # permiso cambia después, el expediente tiene que seguir diciendo qué se
        # consultó de verdad y no lo que se consultaría hoy.
        review.consulted_url = (permission.notam_url or "")[:500]
        set_audit_context(request, review)
        review.save()
        messages.success(request, _("NOTAM review recorded."))
        return redirect(permission)


class RequireDgacPermitPdfMixin:
    """LV-51/LV-64/R2.4: the signed DGAC authorization ("Autorización de
    Operación RPA", the folio'd PDF that comes back once the DGAC actually
    approves the operation) must be on file before a permit can move to
    this status -- otherwise AeroControl's status can outrun the real DGAC
    paperwork. This is deliberately NOT "dgac-flight-permit" (the letter
    that goes *to* the DGAC as part of the request) -- that one can exist
    long before an approval and does not itself certify one. Originally
    only guarded Approve (LV-64); R2.4 extended it to Complete because a
    permit reaching approved and then completed without ever attaching the
    signed PDF was still possible. Checked before the base transition, same
    guard shape as MaintenanceComplete's pre-check."""

    missing_pdf_message = None

    def post(self, request, pk):
        permission = self.get_object(pk)
        if not has_dgac_authorization(permission):
            messages.error(request, self.missing_pdf_message)
            return redirect(permission)
        return super().post(request, pk)


class CrossCheckDgacWindowMixin:
    """LV-295: aprobar cruza la vigencia del permiso con la que dice el PDF de la DGAC.

    Pedido del usuario (2026-10-08, con la autorización a la vista): *"la vigencia del
    permiso te la entrega el PDF […] debe ser ahí cruzado para aprobar"*. Antes se
    pedía teclearla (`RequireValidityWindowMixin`), que es transcribir a mano un dato
    que va a la autoridad.

    - **El PDF se lee y trae un rango inequívoco:**
      - el permiso **sin** fechas las recibe del PDF (sólo las que faltan);
      - el permiso **con** fechas distintas **no se aprueba**: el mensaje dice las dos
        y manda a corregir el permiso. Una discrepancia entre el papel y la app es
        justo lo que esta compuerta existe para impedir.
    - **El PDF no se puede leer** (no hay, está cifrado, dos rangos): no hace nada y
      quedan las compuertas de siempre, que piden las fechas a mano.

    Va **antes** de `RequireValidityWindowMixin`: si completa las fechas, esa compuerta
    ya no tiene nada que reclamar.
    """

    window_mismatch_message = None

    def post(self, request, pk):
        permission = self.get_object(pk)
        window = read_dgac_window(permission)
        if window is not None:
            start, end = window
            if permission.valid_from and permission.valid_until:
                if (permission.valid_from, permission.valid_until) != (start, end):
                    messages.error(
                        request,
                        self.window_mismatch_message
                        % {
                            "pdf_from": start.strftime("%d/%m/%Y"),
                            "pdf_until": end.strftime("%d/%m/%Y"),
                            "permit_from": permission.valid_from.strftime("%d/%m/%Y"),
                            "permit_until": permission.valid_until.strftime("%d/%m/%Y"),
                        },
                    )
                    return redirect(permission)
            else:
                updated = []
                if permission.valid_from is None:
                    permission.valid_from = start
                    updated.append("valid_from")
                if permission.valid_until is None:
                    permission.valid_until = end
                    updated.append("valid_until")
                set_audit_context(request, permission, action="validity_taken_from_pdf")
                permission.save(update_fields=[*updated, "updated_at"])
        return super().post(request, pk)


class RequireDgacFolioMixin:
    """LV-156: un permiso aprobado sin número de la DGAC es un permiso que la
    lista muestra como "En proceso" cuando ya está autorizado.

    La regla *"un permiso aprobado necesita su número"* existía desde `LV-39`
    pero **sólo en `FlightPermissionForm.clean`**, y el camino por el que un
    permiso se aprueba de verdad es este botón, que no la comprobaba. Una regla
    forms-only es una regla evadible: la misma clase de defecto que `LV-142`
    cerró en el padrón.

    El número **no se lee del PDF**: `Document` no tiene campo de folio (sólo
    título), así que sacarlo del archivo exigiría parsear el PDF —dependencia
    nueva que la política del repo no admite— o adivinar del nombre. Se pide en
    su casilla, que es un teclazo con el papel ya en pantalla, y esta compuerta
    es la que garantiza que nadie se saltee ese teclazo.
    """

    missing_folio_message = None

    def post(self, request, pk):
        permission = self.get_object(pk)
        if not (permission.permission_number or "").strip():
            messages.error(request, self.missing_folio_message)
            return redirect(permission)
        return super().post(request, pk)


class RequireValidityWindowMixin:
    """LV-219: aprobar exige la vigencia, porque acá es donde ya se conoce.

    La vigencia dejó de ser obligatoria en el alta: la fija la DGAC al responder,
    y antes de eso el solicitante no la sabe (`REQUIRE_VALIDITY_STATUSES` en el
    modelo tiene el razonamiento). Pero **aflojar el alta sin cerrar la
    aprobación** dejaría permisos aprobados sin plazo: `expire_permissions` no
    tendría de dónde agarrarse para cerrarlos, y en el panel no contarían ni como
    vigentes ni como vencidos — quedarían invisibles justo cuando pasan a ser
    reales.

    Es la misma compuerta y el mismo lugar que `RequireDgacFolioMixin`, y por la
    misma razón: éste es el camino por el que un permiso se aprueba de verdad. La
    regla también está en `clean()`, pero una regla que sólo vive en el
    formulario es evadible — es literalmente el defecto que `LV-156` encontró en
    la regla del folio, que existía desde `LV-39` y este botón no comprobaba.

    El mensaje manda a editar el permiso, que es donde están las dos casillas: la
    vigencia viene en la misma autorización firmada que el mixin de al lado acaba
    de exigir, así que quien aprueba tiene el papel en pantalla.
    """

    missing_validity_message = None

    def post(self, request, pk):
        permission = self.get_object(pk)
        if permission.valid_from is None or permission.valid_until is None:
            messages.error(request, self.missing_validity_message)
            return redirect(permission)
        return super().post(request, pk)


class SyncPermitAlertsMixin:
    """LV-678: tras una transición efectiva, los avisos se ponen al día."""

    def post(self, request, pk):
        with transaction.atomic():
            before = self.get_object(pk).status
            response = super().post(request, pk)
            permit = self.get_object(pk)
            if permit.status != before:
                sync_permit_alerts(permit)
        return response


class FlightPermissionApprove(
    SyncPermitAlertsMixin,
    RequireDgacPermitPdfMixin,
    CrossCheckDgacWindowMixin,
    RequireDgacFolioMixin,
    RequireValidityWindowMixin,
    StatusTransitionView,
):
    model = FlightPermission
    tenant_scope = PERMISSION_TENANT_PATH
    target_status = "approved"
    valid_from_statuses = ["requested"]
    missing_validity_message = gettext_lazy(
        "Enter the permit's validity window before approving. The DGAC sets it "
        "on the authorization you just uploaded: edit the permit and type the "
        "two dates in."
    )
    success_message = gettext_lazy("Permission approved.")
    window_mismatch_message = gettext_lazy(
        "The DGAC authorization says %(pdf_from)s to %(pdf_until)s, but the permit "
        "says %(permit_from)s to %(permit_until)s. Correct the permit so both agree "
        "before approving."
    )
    missing_pdf_message = gettext_lazy(
        "Upload the DGAC operation authorization (the signed SIGO PDF) "
        "before approving this permit."
    )
    missing_folio_message = gettext_lazy(
        "Enter the DGAC permit number before approving. It is on the "
        "authorization you just uploaded: edit the permit and type it in."
    )


class FlightPermissionDeny(SyncPermitAlertsMixin, StatusTransitionView):
    model = FlightPermission
    tenant_scope = PERMISSION_TENANT_PATH
    target_status = "denied"
    valid_from_statuses = ["requested"]
    success_message = gettext_lazy("Permission denied.")


class FlightPermissionComplete(
    SyncPermitAlertsMixin, RequireDgacPermitPdfMixin, StatusTransitionView
):
    model = FlightPermission
    tenant_scope = PERMISSION_TENANT_PATH
    target_status = "completed"
    valid_from_statuses = ["approved"]
    success_message = gettext_lazy("Permission completed.")
    missing_pdf_message = gettext_lazy(
        "Upload the DGAC operation authorization (the signed SIGO PDF) "
        "before completing this permit."
    )


class FlightPermissionArchive(ModelPermissionRequiredMixin, View):
    """LV-135: retirar un permiso de la lista, sin borrarlo y sin callarlo.

    **Archiva, no borra** (`is_active=False`): la fila sale de los listados y
    vuelve con el filtro "Archivados". En una app de cumplimiento lo que no se
    puede deshacer no se ofrece con un botón.

    **Siempre confirma**, aunque no cuelgue nada. A diferencia del plan —donde un
    borrador sin versiones no tiene nada que mirar—, un permiso es el espejo de un
    trámite ante la DGAC desde el momento en que se crea, y la pantalla de
    confirmación es la que muestra qué se va a llevar consigo: vuelos
    registrados, planes vinculados, documentos, solicitudes SIGO.

    **Y si está aprobado o completado, cuesta un motivo escrito.** Decisión del
    usuario, tomada sobre las tres alternativas: un permiso que la DGAC aprobó no
    desaparece de la lista sin explicación. Es el mismo trato que `LV-101` hizo
    para corregir un estado mal registrado, y por la misma razón: la diferencia
    entre una auditoría que se explica sola y una que dice "archivado" y nada más.
    Nada se archiva en cascada: los vuelos y las solicitudes son registros de lo
    que pasó y de lo que se pidió.
    """

    model = FlightPermission
    permission_action = "delete"
    # Los estados donde el permiso ya es evidencia frente a la autoridad.
    REASON_REQUIRED_STATUSES = ("approved", "completed")

    def _permission(self, pk):
        return get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.all(),
                self.request.user,
                "cost_center__tenant_id",
            ),
            pk=pk,
            is_active=True,
        )

    def _dependents(self, permission):
        from django.contrib.contenttypes.models import ContentType

        from apps.compliance.models import Document

        return {
            "flights": permission.records.filter(is_active=True).count(),
            "plans": permission.geo_plans.filter(is_active=True).count(),
            "documents": Document.objects.filter(
                content_type=ContentType.objects.get_for_model(FlightPermission),
                object_id=permission.pk,
                is_current_version=True,
                is_active=True,
            ).count(),
            "requests": permission.flight_requests.filter(is_active=True).count(),
        }

    def post(self, request, pk):
        permission = self._permission(pk)
        needs_reason = permission.status in self.REASON_REQUIRED_STATUSES
        reason = (request.POST.get("reason") or "").strip()
        confirmed = request.POST.get("confirm") == "1"
        if not confirmed or (needs_reason and not reason):
            return render(
                request,
                "operations/permission_archive_confirm.html",
                {
                    "object": permission,
                    "permission": permission,
                    "dependents": self._dependents(permission),
                    "needs_reason": needs_reason,
                    # Sólo se marca el error cuando ya lo intentó: pedir el
                    # motivo en rojo antes de que nadie escriba nada regaña sin
                    # motivo.
                    "reason_missing": confirmed and needs_reason and not reason,
                },
            )
        permission.is_active = False
        # LV-233: la fecha del archivo, para que el informe pueda reconstruir su
        # población a un corte pasado. Sin esto, un permiso vivo en agosto y
        # archivado en septiembre desaparecía del informe de agosto -- una
        # omisión, peor que un estado equivocado porque no se ve.
        permission.archived_at = timezone.now()
        permission.save(update_fields=["is_active", "archived_at", "updated_at"])
        close_alerts_of_archived(permission)
        sync_permit_alerts(permission)
        set_audit_context(
            request,
            permission,
            action="archived",
            metadata={"reason": reason} if reason else None,
        )
        messages.success(
            request,
            _("Permit archived. Use the Archived filter to find or restore it."),
        )
        return redirect("permission-list")


class FlightPermissionRestore(ModelPermissionRequiredMixin, View):
    """Traer de vuelta un permiso archivado: basta el permiso de cambio, porque
    reactivar no crea nada (molde de `RegistryRestore`)."""

    model = FlightPermission
    permission_action = "change"

    def post(self, request, pk):
        permission = get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.all(),
                request.user,
                "cost_center__tenant_id",
            ),
            pk=pk,
            is_active=False,
        )
        permission.is_active = True
        # Se limpia al restaurar: un permiso vivo con fecha de archivo diría que
        # sigue archivado, y el informe lo dejaría fuera de todo corte posterior
        # a esa fecha -- justo el defecto al revés.
        permission.archived_at = None
        permission.save(update_fields=["is_active", "archived_at", "updated_at"])
        reopen_alerts_archived_with(permission)
        sync_permit_alerts(permission, revived=True)
        set_audit_context(request, permission, action="restored")
        messages.success(request, _("Permit restored."))
        return redirect("permission-detail", pk=permission.pk)


class FlightPermissionCorrectStatus(ModelPermissionRequiredMixin, View):
    """LV-101: the front door for fixing a status that is wrong.

    The guarded transitions answer "what happens next". This answers "what was
    recorded is not what happened" -- a different act, and one that has to exist:
    the back door it replaces was found precisely because somebody used it to
    undo a mistaken "completed".

    Three things it does that the edit screen did not: it **demands a written
    reason**, it records **who** (so the history stops saying `system`), and it
    keeps the DGAC paperwork guard. That last one is deliberate: LV-51/LV-64 are
    about a fact in the world -- whether the signed authorization exists -- not
    about which screen the change came from. A correction that could reach
    "approved" with no PDF on file would be the same hole with one more click.
    """

    model = FlightPermission
    permission_action = "change"
    title = gettext_lazy("Correct the status")
    # The statuses whose paperwork guard applies, whatever route reaches them.
    GUARDED_STATUSES = ("approved", "completed")

    def _permission(self, pk):
        return get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.all(),
                self.request.user,
                "cost_center__tenant_id",
            ),
            pk=pk,
            is_active=True,
        )

    def _render(self, request, form, status=200):
        return render(
            request,
            modal_template(request),
            {"form": form, "title": self.title},
            status=status,
        )

    def get(self, request, pk):
        permission = self._permission(pk)
        return self._render(
            request, StatusCorrectionForm(current_status=permission.status)
        )

    def post(self, request, pk):
        permission = self._permission(pk)
        form = StatusCorrectionForm(request.POST, current_status=permission.status)
        if not form.is_valid():
            return self._render(request, form, status=422)

        target = form.cleaned_data["status"]
        if target in self.GUARDED_STATUSES and not has_dgac_authorization(permission):
            form.add_error(
                "status",
                _(
                    "Upload the DGAC operation authorization (the signed SIGO "
                    "PDF) before correcting this permit to that status."
                ),
            )
            set_audit_context(
                request,
                permission,
                action="status_correction_rejected",
                metadata={"from_status": permission.status, "to_status": target},
            )
            return self._render(request, form, status=422)

        previous = permission.status
        reason = form.cleaned_data["reason"]
        with transaction.atomic():
            permission.status = target
            permission._changed_by = request.user.get_username()
            permission._changed_by_user = request.user
            # Prefixed so the history row reads as a correction and not as a
            # transition that happened: the two mean different things to whoever
            # audits this, and the notes column is where they are told apart.
            permission._transition_notes = _("Correction: %(reason)s") % {
                "reason": reason
            }
            permission.save(update_fields=["status", "updated_at"])
            sync_permit_alerts(permission, revived=True)
        set_audit_context(
            request,
            permission,
            action="status_corrected",
            metadata={"from_status": previous, "to_status": target, "reason": reason},
        )
        if request.headers.get("HX-Request") == "true":
            return HttpResponse(
                status=204, headers={"HX-Trigger": "modal-form-success"}
            )
        messages.success(request, _("Status corrected."))
        return redirect(permission)


class FlightRecordList(OList):
    """LV-59: was the generic created_at/is_active columns (this was the
    only list in the area without its own), which is also how a Vuelos
    screenshot ended up showing "Nombre" as a column header. Real columns
    (LV-57 pattern) plus the flight duration, which was stored but never
    computed anywhere."""

    model = FlightRecord
    template_name = "operations/record_list.html"
    htmx_template_name = "operations/_record_rows.html"
    tenant_scope = RECORD_TENANT_PATH
    # LV-280. «Duración» se calcula de dos horas y no es una columna: sin orden.
    sortable_columns = {
        "date": "actual_date",
        "permission": "permission__internal_folio",
        "pilot": "pilot__full_name",
        "aircraft": "aircraft__registration",
    }
    search_fields = [
        "permission__permission_number",
        "pilot__full_name",
        "aircraft__registration",
    ]

    def get_queryset(self):
        return super().get_queryset().select_related("permission", "pilot", "aircraft")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # LV-292: los permisos vigentes, para entrar al registro de operaciones de uno.
        # Mismo alcance de tenant que el resto de las lecturas de permisos.
        today = timezone.localdate()
        permits = scope_queryset_to_tenant(
            FlightPermission.objects.filter(
                is_active=True,
                status__in=[
                    FlightPermission.STATUS_APPROVED,
                    FlightPermission.STATUS_REQUESTED,
                ],
                valid_until__gte=today,
            ),
            self.request.user,
            "cost_center__tenant_id",
        )
        context["register_permits"] = permits.select_related("cost_center").order_by(
            "cost_center__code", "valid_from"
        )
        list_summary(
            context,
            self.request.GET,
            (
                ("q", _("Search"), None),
                (
                    "is_active",
                    _("Status"),
                    (("active", _("Active")), ("archived", _("Archived"))),
                ),
            ),
        )
        return context


def warn_if_over_duty_limit(request, record):
    """R7.5: avisa si el piloto de `record` pasó el límite diario de vuelo.

    Función y no método del mixin porque lo usan dos pantallas —el alta de vuelo de
    siempre y el «Registro de operaciones» de `LV-290`— y dos copias de un aviso de
    fatiga son dos maneras de que una deje de avisar.
    """
    if not (record.pilot_id and record.actual_date):
        return
    total = duty_time_for(record.pilot, record.actual_date)
    if total > DAILY_FLIGHT_LIMIT:
        messages.warning(
            request,
            _(
                "%(pilot)s now has %(total)s logged on %(date)s, over the "
                "%(limit)s daily flight limit."
            )
            % {
                "pilot": record.pilot,
                "total": format_duration(total),
                "date": record.actual_date.isoformat(),
                "limit": format_duration(DAILY_FLIGHT_LIMIT),
            },
        )


class DutyLimitWarningMixin:
    """R7.5: warn when a pilot's logged flight time for a day passes the limit.

    A warning, not a rejection. The limit is a fatigue control (ISO 45001
    6.1.2), and the record is written *after* the flight: refusing to save it
    would not un-fly the day, it would only leave the excess unrecorded --
    losing the very evidence the clause exists to produce. So the flight is
    always saved and the excess is said out loud, here and in the daily job.
    """

    def form_valid(self, response_or_form):
        response = super().form_valid(response_or_form)
        warn_if_over_duty_limit(self.request, self.object)
        return response


class FlightRecordCreate(SaveAndAddAnotherMixin, DutyLimitWarningMixin, OCreate):
    """`UX-22`: la bitácora es el alta repetitiva por excelencia.

    Una jornada de faena son seis u ocho vuelos del mismo permiso, con la misma
    aeronave y el mismo piloto, y hasta acá cada uno costaba volver al listado y
    buscar "Nuevo" otra vez. El botón vuelve a esta misma URL **con su query**,
    así que el `?permission=` que trajo el primero sigue puesto en el siguiente.
    """

    model = FlightRecord
    form_class = FlightRecordForm
    template_name = "operations/flightrecord_form.html"
    success_url_name = "record-list"

    def form_valid(self, form):
        response = super().form_valid(form)
        # LV-238: si antes de volar se hizo el chequeo prevuelo de este permiso, esta
        # aeronave y este día, el vuelo recién cargado lo adopta. Es un no-op cuando no
        # hay ninguno, que es el caso de siempre.
        if getattr(self, "object", None) is not None and self.object.pk:
            PreflightCheck.adopt_for(self.object)
        return response

    def get_initial(self):
        initial = super().get_initial()
        for field in ("permission", "pilot", "aircraft"):
            value = self.request.GET.get(field)
            if value:
                initial[field] = value
        return initial


def portal_operation_labels(form):
    """LV-298: las casillas de «Registro de operaciones» con los rótulos del portal.

    El portal de la DGAC dice «Fecha, Hora Inicio, Hora Fin, Operador, Aeronave (N° de
    Serie)»; el formulario de vuelo de siempre dice «Fecha de vuelo / Hora de salida /
    Piloto / Aeronaves». Es el mismo modelo con dos pantallas, así que los rótulos se
    ajustan acá y no en `FlightRecordForm`, que sigue siendo el de la otra pantalla.
    """
    form.fields["actual_date"].label = _("Date")
    form.fields["departure_time"].label = _("Start time")
    form.fields["arrival_time"].label = _("End time")
    form.fields["pilot"].label = _("Operator")
    form.fields["aircraft"].label = _("Aircraft (serial no.)")
    form.fields["aircraft"].label_from_instance = lambda aircraft: (
        f"{aircraft.serial_number} · {aircraft.registration}"
        if aircraft.serial_number
        else aircraft.selector_label
    )
    return form


class PermissionOperations(
    TenantScopedQuerysetMixin, ModelViewPermissionRequiredMixin, DetailView
):
    """LV-290 · «Registro de operaciones»: la pantalla de la DGAC, en AeroControl.

    Pedido del usuario (2026-10-07, con la captura del portal): *«así se registran los
    vuelos ahora en la DGAC… sería importante sumar el mismo formato igual a
    AeroControl»*. El portal muestra, por solicitud: quién y para cuándo (solicitud,
    período autorizado, empresa), un formulario de una línea —fecha, hora de inicio y
    de fin, operador y aeronave por **número de serie**—, la tabla de lo registrado y
    el adjunto del registro de vuelo `.TXT`. Es lo que se copia al portal, así que la
    pantalla propia tiene la misma forma: se registra acá y se transcribe, o se
    contrasta, allá.

    **No hay modelo nuevo.** Una operación del portal es un `FlightRecord`: la misma
    fecha, las mismas horas, el mismo operador y la misma aeronave. El alta usa
    `FlightRecordForm`, o sea **las mismas reglas** que el alta de vuelo de siempre
    —operador y aeronave del padrón del permiso, fecha dentro de la vigencia, llegada
    posterior a la salida—, el mismo aviso de jornada y la misma adopción del chequeo
    prevuelo. Dos pantallas para el mismo hecho con reglas distintas es como una de las
    dos deja de validar.

    Leer exige poder ver permisos; **registrar** exige además `add_flightrecord`.
    """

    model = FlightPermission
    template_name = "operations/permission_operations.html"
    context_object_name = "permission"
    tenant_path = "cost_center__tenant_id"
    FLIGHT_LOG_TYPE = "flight-log-txt"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(is_active=True)
            .prefetch_related("operators", "aircraft_fleet")
        )

    def get_context_data(self, **kwargs):
        from apps.core.branding import LEGAL_NAME

        from .dossier import _upload_action

        context = super().get_context_data(**kwargs)
        permission = self.object
        # El formulario se construye sobre el permiso para que sus selectores ya
        # ofrezcan sólo su padrón (`FlightRecordForm.__init__`).
        context.setdefault(
            "form",
            portal_operation_labels(
                FlightRecordForm(initial={"permission": permission.pk})
            ),
        )
        records = (
            permission.records.filter(is_active=True)
            .select_related("pilot", "aircraft")
            .order_by("actual_date", "departure_time", "created_at")
        )
        upload_label, upload_url = _upload_action(
            permission, self.FLIGHT_LOG_TYPE, self.request.user
        )
        context.update(
            {
                "company": LEGAL_NAME,
                # LV-292: el permiso da el equipo: quién responde por la faena y con
                # qué operadores y aeronaves se puede volar bajo él.
                "responsible": permission.cost_center.day_to_day_contact
                or permission.cost_center.responsible,
                "team_operators": list(permission.operators.filter(is_active=True)),
                "team_aircraft": list(permission.aircraft_fleet.filter(is_active=True)),
                "rows": list(enumerate(records, start=1)),
                "flight_logs": self._flight_logs(permission),
                "upload_url": upload_url,
                "can_add": self.request.user.has_perm("operations.add_flightrecord"),
                "can_archive": self.request.user.has_perm(
                    "operations.delete_flightrecord"
                ),
            }
        )
        return context

    def _flight_logs(self, permission):
        """Los `.TXT` adjuntos a este permiso, con su tamaño (la tabla del portal)."""
        from django.contrib.contenttypes.models import ContentType

        from apps.compliance.models import Document
        from apps.compliance.storage import get_document_storage

        documents = Document.objects.filter(
            content_type=ContentType.objects.get_for_model(FlightPermission),
            object_id=permission.pk,
            doc_type__code=self.FLIGHT_LOG_TYPE,
            is_active=True,
            is_current_version=True,
        ).order_by("-created_at")
        storage = get_document_storage()
        # LV-427: el análisis automático de cada log (si existe) para enlazar su pantalla.
        analyses = {
            a.document_id: a
            for a in FlightLogAnalysis.objects.filter(
                permission=permission, is_active=True
            )
        }
        rows = []
        for document in documents:
            try:
                size = storage.size(document.file_path)
            except Exception:  # noqa: BLE001 - un archivo ausente se muestra sin tamaño
                size = None
            rows.append(
                {
                    "document": document,
                    "size": size,
                    "analysis": analyses.get(document.pk),
                }
            )
        return rows

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not request.user.has_perm("operations.add_flightrecord"):
            raise PermissionDenied
        # El permiso lo fija la URL y no el formulario: nadie puede registrar una
        # operación contra otro permiso editando un campo.
        data = request.POST.copy()
        data["permission"] = str(self.object.pk)
        form = portal_operation_labels(FlightRecordForm(data))
        if not form.is_valid():
            return self.render_to_response(self.get_context_data(form=form))
        record = form.save()
        set_audit_context(request, record, action="created")
        # Igual que el alta de siempre (`FlightRecordCreate`): el vuelo adopta el
        # chequeo prevuelo que se hizo antes (LV-238) y avisa si el piloto pasó el
        # límite de jornada (R7.5).
        PreflightCheck.adopt_for(record)
        warn_if_over_duty_limit(request, record)
        messages.success(request, _("Operation registered."))
        return redirect("permission-operations", pk=self.object.pk)


class PermissionOperationsPick(ModelViewPermissionRequiredMixin, View):
    """LV-292: del selector de «Vuelos» a la pantalla de operaciones del permiso elegido.

    Un `<select>` HTML no navega solo sin JavaScript, así que el formulario hace GET acá
    y esta vista redirige. El permiso se busca **acotado por tenant**: un identificador
    ajeno da 404, igual que su URL directa.
    """

    model = FlightPermission

    def get(self, request, *args, **kwargs):
        raw = request.GET.get("permission", "")
        try:
            pk = uuid.UUID(raw)
        except ValueError:
            return redirect("record-list")
        permission = get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.filter(is_active=True),
                request.user,
                "cost_center__tenant_id",
            ),
            pk=pk,
        )
        return redirect("permission-operations", pk=permission.pk)


class FlightRecordDetail(
    TenantScopedQuerysetMixin, ModelViewPermissionRequiredMixin, DetailView
):
    model = FlightRecord
    template_name = "operations/flightrecord_detail.html"
    context_object_name = "record"
    tenant_path = RECORD_TENANT_PATH

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(is_active=True)
            .select_related("permission", "pilot", "aircraft")
        )


class FlightRecordDelete(
    TenantScopedQuerysetMixin, ModelPermissionRequiredMixin, DetailView
):
    # Archiving only: a GET fell through to the detail template, which does not
    # exist for this action (500).
    http_method_names = ["post"]
    model = FlightRecord
    permission_action = "delete"
    context_object_name = "object"
    tenant_path = RECORD_TENANT_PATH

    def post(self, request, *args, **kwargs):
        record = self.get_object()
        record.is_active = False
        record.save(update_fields=["is_active", "updated_at"])
        set_audit_context(request, record, action="archived")
        messages.success(request, _("Flight record archived."))
        # LV-290: la pantalla de operaciones de un permiso archiva desde su tabla y
        # vuelve a ella. Sólo se acepta un destino del propio sitio.
        target = request.POST.get("next", "")
        if target and url_has_allowed_host_and_scheme(
            target, allowed_hosts={request.get_host()}
        ):
            return redirect(target)
        return redirect("record-list")


class CalendarView(CalendarAccessMixin, ListView):
    template_name = "core/calendar.html"
    context_object_name = "events_by_date"

    def get_queryset(self):
        return []

    def filter_options(self, model, permission, order_field):
        """Active rows for a filter dropdown, empty without the permission.

        LV-146: la implementación se movió a `apps.core.views.filter_options`
        cuando la bandeja de alertas la necesitó. Este método queda delegando
        para no tocar las cuatro llamadas de esta vista ni sus tests.
        """
        return core_filter_options(self.request.user, model, permission, order_field)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        selected = parse_safe_month(self.request.GET.get("month")) or today.replace(
            day=1
        )
        year, month = selected.year, selected.month
        # __range instead of __year/__month: SQLite cannot use an index for the
        # extracted-part lookups, so each one was a full table scan.
        month_start = selected
        month_end = date(
            year + (month == 12), 1 if month == 12 else month + 1, 1
        ) - timedelta(days=1)

        from apps.maintenance.models import MaintenanceRecord
        from apps.workboard.selectors import visible_tasks_for_user

        allowed_types = allowed_calendar_types(self.request.user)
        # LV-611: the no-JavaScript table is only built when asked for
        # (`?table=1`). FullCalendar reads `calendar-events`, and sending the
        # table to everyone cost close to 2 MB per visit.
        show_table = self.request.GET.get("table") == "1"
        listed = allowed_types if show_table else ()
        events = {}
        if "permission" in listed:
            # OPS-4: a permission spans a validity range, not a single day, so
            # an overlap test (not equality) selects it, and it is placed on
            # every day of the month it actually covers -- not just its
            # start. select_related -> prefetch_related: operators/aircraft
            # are now M2M, and select_related only ever worked on FK/O2O.
            # LV-372 (F-08): el calendario dibujaba los permisos y las mantenciones de todas las
            # empresas (el de eventos `calendar-events` ya acotaba; esta página, no).
            for permission in scope_queryset_to_visible_tenants(
                FlightPermission.objects.filter(
                    valid_from__lte=month_end,
                    valid_until__gte=month_start,
                    is_active=True,
                ),
                self.request.user,
                PERMISSION_TENANT_PATH,
            ).prefetch_related("operators", "aircraft_fleet"):
                first_day = max(permission.valid_from, month_start)
                last_day = min(permission.valid_until, month_end)
                day = first_day
                while day <= last_day:
                    events.setdefault(day, []).append(("permission", permission))
                    day += timedelta(days=1)
        if "maintenance" in listed:
            for record in scope_queryset_to_visible_tenants(
                MaintenanceRecord.objects.filter(
                    scheduled_date__range=(month_start, month_end), is_active=True
                ),
                self.request.user,
                "aircraft__tenant_id",
            ).select_related("aircraft"):
                events.setdefault(record.scheduled_date, []).append(
                    ("maintenance", record)
                )
        if "task" in listed:
            for task in (
                visible_tasks_for_user(self.request.user)
                .filter(due_date__range=(month_start, month_end))
                .select_related("board", "stage")
            ):
                events.setdefault(task.due_date, []).append(("task", task))

        previous = selected.replace(day=1)
        if month == 1:
            previous = previous.replace(year=year - 1, month=12)
        else:
            previous = previous.replace(month=month - 1)
        if month == 12:
            following = selected.replace(year=year + 1, month=1)
        else:
            following = selected.replace(month=month + 1)

        context.update(
            month_name=selected,
            month_days=calendar.Calendar(firstweekday=0).monthdayscalendar(year, month),
            events=events,
            show_table=show_table,
            month_value=selected.strftime("%Y-%m"),
            prev_month=previous.strftime("%Y-%m"),
            next_month=following.strftime("%Y-%m"),
            selected_calendar_types=self.request.GET.get("types", "all"),
            # R1.1: "all" used to be a literal list hardcoded in calendar.js
            # that drifted from the 9 real event types (it was missing the two
            # DGAC/JAC vigencia lanes) -- derive it from the same source of
            # truth CalendarAccessMixin already uses, so a new event type
            # can't silently go missing from "All events" again.
            calendar_all_types=",".join(
                event_type
                for event_type in CALENDAR_EVENT_PERMISSIONS
                if event_type in allowed_types
            ),
            selected_calendar_board=self.request.GET.get("board", ""),
            selected_calendar_cost_center=self.request.GET.get("cost_center", ""),
            selected_calendar_aircraft=self.request.GET.get("aircraft", ""),
            selected_calendar_operator=self.request.GET.get("operator", ""),
            # The filter dropdowns are a listing of the registry in their own
            # right, so each one needs the view permission of its model. Without
            # it they used to expose every cost center, registration and
            # operator to any authenticated user.
            calendar_cost_centers=self.filter_options(
                CostCenter, "registry.view_costcenter", "code"
            ),
            calendar_aircraft=self.filter_options(
                Aircraft, "registry.view_aircraft", "registration"
            ),
            calendar_operators=self.filter_options(
                Operator, "registry.view_operator", "full_name"
            ),
            current_language=getattr(self.request, "LANGUAGE_CODE", "es"),
            today=today,
            cal_year=year,
            cal_month=month,
        )
        return context


# ---------------------------------------------------------------------------
# R9.5: solicitudes de vuelo SIGO
# ---------------------------------------------------------------------------

# Los avisos del motor de secciones, redactados. El motor devuelve códigos a
# propósito (`apps.geo.sections`): la frase se traduce y vive acá, no allá.
SECTION_WARNINGS = {
    "no_circle": gettext_lazy(
        "No circle: this point has no circumference, so SIGO has nothing to draw."
    ),
    "no_center_point": gettext_lazy(
        "No centre point: this circle has no point of its own."
    ),
    "not_a_circle": gettext_lazy(
        "Not a circle: the polygon is not circular, and SIGO expects one."
    ),
    "duplicate_center": gettext_lazy(
        "Duplicate centre: another section has these same coordinates. "
        "Check the source table before filing."
    ),
    "corridor_simplified": gettext_lazy(
        "Corridor simplified: SIGO takes only a start and an end point, so the "
        "points in between are not declared."
    ),
}


class FlightRequestList(
    CsvExportMixin, SearchMixin, ModelViewPermissionRequiredMixin, ListView
):
    model = FlightRequest
    template_name = "operations/flight_request_list.html"
    htmx_template_name = "operations/_flight_request_rows.html"
    context_object_name = "objects"
    paginate_by = 25
    # LV-280. «Permiso» es un enlace que puede faltar: sin orden.
    sortable_columns = {
        "title": "title",
        "cost_center": "cost_center__code",
        "radius": "radius_m",
        "amc": "amc__code",
        "status": "status",
    }
    search_fields = ["title", "commune", "area_name"]
    tenant_scope = REQUEST_TENANT_PATH

    def get_queryset(self):
        queryset = (
            super()
            .get_queryset()
            .select_related("cost_center", "amc", "flight_permission")
        )
        status = self.request.GET.get("status", "")
        if status in dict(FlightRequest.STATUS_CHOICES):
            queryset = queryset.filter(status=status)
        # LV-150: `?plan=<uuid>` es el destino del enlace contextual que la ficha
        # del plan gana al salir esta lista del menú -- llegar acá y ver las
        # solicitudes de *otros* planes sería un enlace que no cumple lo que
        # ofrece.
        #
        # Un plan que no existe (URL vieja, valor malformado) devuelve **vacío** y
        # no "sin filtro": el listado ya dice "ninguna solicitud coincide con este
        # filtro" y ofrece limpiarlo, mientras mostrar todas afirmaría que ésas son
        # las del plan pedido. `lookup_by_pk` es lo que evita el 500 sobre un valor
        # que no es UUID.
        raw_plan = self.request.GET.get("plan")
        if raw_plan:
            plan = lookup_by_pk(GeoPlan.objects.all(), raw_plan)
            queryset = queryset.filter(source_plan=plan) if plan else queryset.none()
        # LV-351: destino del chip «Solicitudes en SIGO» con una faena elegida.
        queryset, self.cost_center_filter = apply_cost_center_filter(
            self.request, queryset, "cost_center"
        )
        return queryset

    cost_center_filter = None

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            # Del `verbose_name_plural` del modelo, no de un literal propio:
            # "Flight requests" chocaría en mayúsculas con la entrada que ese
            # verbose_name ya puso en el catálogo.
            title=capfirst(FlightRequest._meta.verbose_name_plural),
            status_choices=FlightRequest.STATUS_CHOICES,
            current_status=self.request.GET.get("status", ""),
            cost_center_filter=self.cost_center_filter,
        )
        context["is_filtered"] = context["is_filtered"] or bool(
            self.request.GET.get("status")
            or self.request.GET.get("plan")
            or self.cost_center_filter
        )
        return context


class FlightRequestDetail(
    TenantScopedQuerysetMixin, ModelViewPermissionRequiredMixin, DetailView
):
    model = FlightRequest
    template_name = "operations/flight_request_detail.html"
    context_object_name = "request_obj"
    tenant_path = REQUEST_TENANT_PATH

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("cost_center", "amc", "flight_permission", "source_plan")
        )

    def get_context_data(self, **kwargs):
        from apps.compliance.attachments import attached_documents_context

        context = super().get_context_data(**kwargs)
        request_obj = self.object
        # R10.5: la constancia de lo presentado en SIGO cuelga de la solicitud,
        # que es el registro que existe en ese momento -- el permiso llega
        # después, si llega.
        context.update(attached_documents_context(self.request.user, request_obj))
        context["sheet"] = sigo_sheet(request_obj)
        context["note_form"] = FlightRequestNoteForm()
        context["work_item_form"] = FlightRequestWorkItemForm()
        context["notes"] = request_obj.change_notes.select_related("author")
        context["history"] = request_obj.history.select_related("changed_by_user")
        context["work_items"] = request_obj.work_items.select_related(
            "work_area", "objective"
        )
        # Sólo los permisos del mismo centro de costo y todavía abiertos: ofrecer
        # uno cerrado o de otra faena sería ofrecer un error.
        context["linkable_permissions"] = FlightPermission.objects.filter(
            cost_center=request_obj.cost_center, is_active=True
        ).exclude(status__in=FlightPermission.TERMINAL_STATUSES)
        return context


class FlightRequestUpdate(
    HtmxFormMixin, TenantScopedQuerysetMixin, ModelPermissionRequiredMixin, UpdateView
):
    model = FlightRequest
    form_class = FlightRequestForm
    template_name = "generic/form.html"
    permission_action = "change"
    tenant_path = REQUEST_TENANT_PATH

    def get(self, request, *args, **kwargs):
        return self._locked() or super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self._locked() or super().post(request, *args, **kwargs)

    def _locked(self):
        request_obj = self.get_object()
        if request_obj.is_editable:
            return None
        messages.error(
            self.request,
            _("A request that was already filed or closed cannot be edited."),
        )
        return redirect(request_obj)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("Edit flight request")
        return context


def scoped_request_or_404(request, pk, **filters):
    """La solicitud SIGO `pk` **si es de una empresa de la persona**; la de otra es 404 (LV-372).

    Las acciones sobre una solicitud (nota, par, vínculo, KMZ) la buscaban por `pk` a secas:
    con el identificador de otra empresa respondían como si fuera propia."""
    filters.setdefault("is_active", True)
    return get_object_or_404(
        scope_queryset_to_visible_tenants(
            FlightRequest.objects.all(), request.user, REQUEST_TENANT_PATH
        ),
        pk=pk,
        **filters,
    )


class FlightRequestKmz(ModelViewPermissionRequiredMixin, View):
    """Descargar el KMZ de la sección: lo que se adjunta en SIGO."""

    model = FlightRequest

    def get(self, request, pk):
        obj = scoped_request_or_404(request, pk)
        if not obj.section_content:
            messages.error(request, _("This request has no geometry to export."))
            return redirect(obj)
        response = HttpResponse(
            section_kmz(obj), content_type="application/vnd.google-earth.kmz"
        )
        # `filename*` además del simple: el nombre lleva tildes ("Quebrada")
        # y sin la forma RFC 5987 algunos navegadores lo mutilan.
        name = slugify(obj.title) or "seccion"
        response["Content-Disposition"] = (
            f"attachment; filename=\"{name}.kmz\"; filename*=UTF-8''{quote(name)}.kmz"
        )
        return response


class FlightRequestAddNote(ModelPermissionRequiredMixin, View):
    model = FlightRequest
    permission_action = "change"

    def post(self, request, pk):
        obj = scoped_request_or_404(request, pk)
        form = FlightRequestNoteForm(request.POST)
        if form.is_valid():
            note = form.save(commit=False)
            note.request = obj
            note.author = request.user
            note.save()
            messages.success(request, _("Note added."))
        else:
            messages.error(request, _("Write the note before saving."))
        return redirect(obj)


class FlightRequestAddWorkItem(ModelPermissionRequiredMixin, View):
    """El botón "Agregar" del formulario de SIGO, de este lado."""

    model = FlightRequest
    permission_action = "change"

    def post(self, request, pk):
        obj = scoped_request_or_404(request, pk)
        form = FlightRequestWorkItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.request = obj
            # Consulta explícita y no `validate_unique()`: el formulario no
            # incluye `request` (lo pone la vista), así que la comprobación del
            # modelo no puede ver la tupla completa y el par repetido llegaba a
            # la base como un 500 contra la restricción. Repetirlo no es un
            # error del usuario, es un clic de más.
            if FlightRequestWorkItem.objects.filter(
                request=obj, work_area=item.work_area, objective=item.objective
            ).exists():
                messages.info(request, _("That pair is already on the list."))
                return redirect(obj)
            item.save()
            messages.success(request, _("Pair added."))
        else:
            messages.error(request, _("Choose a work area and an objective."))
        return redirect(obj)


class FlightRequestRemoveWorkItem(ModelPermissionRequiredMixin, View):
    model = FlightRequest
    permission_action = "change"

    def post(self, request, pk, item_pk):
        obj = scoped_request_or_404(request, pk)
        FlightRequestWorkItem.objects.filter(pk=item_pk, request=obj).delete()
        return redirect(obj)


class FlightRequestFile(StatusTransitionView):
    """Marcar la solicitud como presentada en SIGO."""

    model = FlightRequest
    tenant_scope = REQUEST_TENANT_PATH
    target_status = FlightRequest.STATUS_FILED
    valid_from_statuses = [FlightRequest.STATUS_PREPARED]
    success_message = gettext_lazy("Recorded as filed in SIGO.")

    def post(self, request, pk):
        response = super().post(request, pk)
        # La fecha de presentación es lo que hace medible la espera
        # (`days_waiting`). Se pone acá y no en el formulario porque el acto de
        # presentar y la fecha en que ocurrió son el mismo hecho.
        obj = get_object_or_404(self.get_queryset(), pk=pk)
        if obj.status == FlightRequest.STATUS_FILED and not obj.filed_on:
            obj.filed_on = timezone.localdate()
            obj.save(update_fields=["filed_on", "updated_at"])
        return response


class FlightRequestClose(StatusTransitionView):
    model = FlightRequest
    tenant_scope = REQUEST_TENANT_PATH
    target_status = FlightRequest.STATUS_CLOSED
    valid_from_statuses = [FlightRequest.STATUS_LINKED, FlightRequest.STATUS_FILED]
    success_message = gettext_lazy("Request closed.")


class FlightRequestLink(ModelPermissionRequiredMixin, View):
    """Vincular al permiso que la DGAC respondió."""

    model = FlightRequest
    permission_action = "change"

    def post(self, request, pk):
        obj = scoped_request_or_404(request, pk)
        permission = lookup_by_pk(
            FlightPermission.objects.filter(
                cost_center=obj.cost_center, is_active=True
            ),
            request.POST.get("permission"),
        )
        if permission is None:
            messages.error(request, _("Choose a permit from this cost center."))
            return redirect(obj)
        filled = link_to_permission(
            obj,
            permission,
            changed_by=request.user.get_username(),
            user=request.user,
        )
        set_audit_context(
            request,
            obj,
            action="flight_request_linked",
            metadata={"permission": permission.internal_folio, "filled": filled},
        )
        if filled:
            messages.success(
                request,
                _("Linked to %(folio)s; it filled in: %(fields)s.")
                % {"folio": permission.internal_folio, "fields": ", ".join(filled)},
            )
        else:
            # Decirlo importa: "no rellenó nada" no es un fallo, es que el
            # permiso ya traía todo -- y sin el mensaje parecería que no pasó.
            messages.success(
                request,
                _("Linked to %(folio)s. The permit already had its location.")
                % {"folio": permission.internal_folio},
            )
        return redirect(obj)


def link_plan_to_permission(plan, permission, user):
    """Vincular el plan al permiso y rellenar los huecos de ubicación.

    Devuelve la lista de campos que el plan aportó. Extraída de
    `GeoPlanLinkToPermission.post` cuando `LV-153` la necesitó como segundo
    usuario: el alta del permiso puede traer un plan, y el vínculo tiene que
    hacerse igual desde las dos puertas. Una segunda copia es cómo una de ellas
    deja de escribir la bitácora.
    """
    plan.flight_permission = permission
    # Sin esto la bitácora `GeoPlanPermissionLink` nace muda: su señal lee este
    # atributo y nadie lo seteaba, así que `changed_by_user` quedaba siempre
    # nulo -- el mismo defecto que `LV-101` encontró como "system".
    plan._changed_by_user = user
    plan.save(update_fields=["flight_permission", "updated_at"])
    return fill_permission_from_plan(plan, permission)


def linked_nothing_filled():
    """El aviso del alta y de la edición cuando el plan se vinculó y no rellenó nada."""
    return _(
        "Plan %(title)s linked. It filled nothing in: the permit "
        "already had its location, or the plan has more than one "
        "circle."
    )


def link_plan_with_record(
    request, plan, permission, *, primary=True, nothing_filled=None, level=None
):
    """LV-368 (fase 5): vincular un plan **con su auditoría y su aviso**: la única puerta de escritura.

    Antes había dos copias del mismo cuerpo —la vista de la ficha y el alta del permiso— y la edición
    iba a ser la tercera. Una tercera copia es cómo una de ellas deja de auditar, así que las tres
    llaman acá: `link_plan_to_permission` (el vínculo, la bitácora `GeoPlanPermissionLink` y el
    relleno de huecos) más la auditoría y el mensaje.

    `primary=True` es la vista que **sólo** vincula (la entrada de auditoría es la del plan). Con
    `primary=False` la vista ya tiene su propia mutación —crear o editar el permiso— y su entrada
    **se conserva**: el vínculo se suma como entrada hermana (`add_audit_sibling`), porque
    `set_audit_context` pisa la anterior y sólo sobreviviría la última.
    """
    filled = link_plan_to_permission(plan, permission, request.user)
    metadata = {"permission": permission.internal_folio, "filled": filled}
    if primary:
        set_audit_context(
            request, plan, action="geoplan_linked_to_permission", metadata=metadata
        )
    else:
        set_audit_context(
            request, permission, metadata={"plan": plan.folio, "filled": filled}
        )
        add_audit_sibling(request, plan, action="geoplan_linked_to_permission")
    if filled:
        messages.success(
            request,
            _("Plan %(title)s linked; it filled in: %(fields)s.")
            % {"title": plan.title, "fields": ", ".join(filled)},
        )
    else:
        level = level or messages.success
        level(
            request,
            (
                nothing_filled
                or _("Plan %(title)s linked. The permit already had its location.")
            )
            % {"title": plan.title},
        )
    return filled


def unlink_plan_with_record(request, plan, permission, *, primary=True):
    """LV-199 / LV-368 (fase 5): deshacer el vínculo, con su auditoría. Lo usan la ficha y la edición.

    No escribe la bitácora a mano: `GeoPlanPermissionLink` registra todo cambio de esa FK por sí sola,
    incluido el paso a nulo. `primary` significa lo mismo que en `link_plan_with_record`.
    """
    plan.flight_permission = None
    plan._changed_by_user = request.user
    plan.save(update_fields=["flight_permission", "updated_at"])
    if primary:
        set_audit_context(
            request,
            plan,
            action="geoplan_unlinked_from_permission",
            metadata={"permission": permission.internal_folio},
        )
    else:
        add_audit_sibling(request, plan, action="geoplan_unlinked_from_permission")


def fill_permission_from_plan(plan, permission):
    """Lo que el KMZ aporta, cuando aporta algo que no sea ambiguo.

    Con **una** circunferencia el centro y el radio del permiso son los de esa
    circunferencia, sin discusión. Con varias no: elegir una sería inventar cuál
    manda, y ahí el camino correcto es separarlas en solicitudes. Por eso un plan
    multi-círculo se vincula igual —el vínculo es válido— pero no rellena
    coordenadas.
    """
    rows = plan_sections(plan)
    if len(rows) != 1:
        return []
    row = rows[0]
    return permission.fill_location_gaps(
        latitude=Decimal(f"{row['lat']:.6f}"),
        longitude=Decimal(f"{row['lon']:.6f}"),
        radius_m=row["radius_m"],
        area_name=row["name"],
        # LV-141: la comuna y la región que el polígono administrativo resolvió
        # desde el punto que se declara.
        commune=row["comuna"],
        region=row["region"],
        # LV-137: el aeródromo más cercano y su distancia, que el plan ya calculó
        # y el permiso no tenía dónde guardar. Con `LV-132`, si el área no es
        # circular estos valores son los del círculo que la encierra -- o sea
        # justo los que hay que declarar, medidos desde el centro que se declara.
        amc=row["amc"],
        amc_distance_km=(
            Decimal(str(row["amc_distance_km"]))
            if row["amc_distance_km"] is not None
            else None
        ),
    )


class GeoPlanLinkToPermission(ModelPermissionRequiredMixin, View):
    """R10.2: vincular a un permiso un plan geoespacial **que ya está subido**.

    Faltaba la puerta. La ficha del permiso sólo ofrecía "+ Importar plan", o
    sea subir un KMZ nuevo, y `GeoPlan.flight_permission` no se podía reasignar
    después de creado el plan salvo por el admin de Django. El usuario lo pidió
    así: *"el permiso de vuelo con lo geoespacial debemos cruzarlo con el que ya
    se subió en la app"*.

    Al vincular, el plan **rellena la ubicación del permiso** con lo que dice su
    KMZ — centro, radio y, cuando el plan trae una sola circunferencia, también
    el nombre del área. Sólo los huecos: ver `fill_location_gaps`.

    `permission_action = "change"` sobre `GeoPlan` y no sobre el permiso: lo que
    esta acción modifica es el plan (su FK); que de paso complete campos vacíos
    del permiso es consecuencia, no el acto.
    """

    model = GeoPlan
    permission_action = "change"

    def post(self, request, pk):
        permission = get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.all(), request.user, "cost_center__tenant_id"
            ),
            pk=pk,
            is_active=True,
        )
        plan = lookup_by_pk(
            GeoPlan.objects.filter(cost_center=permission.cost_center, is_active=True),
            request.POST.get("plan"),
        )
        if plan is None:
            messages.error(request, _("Choose a plan from this cost center."))
            return redirect(permission)

        link_plan_with_record(request, plan, permission)
        return redirect(permission)


class GeoPlanUnlinkFromPermission(ModelPermissionRequiredMixin, View):
    """LV-199: deshacer el vínculo, porque vincular se puede equivocar.

    Pedido del usuario: *"agregar un botón o algo para desvincular cuando exista
    algún error o equivocación"*. La ficha ofrecía vincular e importar, y ninguna
    de las dos tenía inversa: una operación sin su recíproca, que es lo mismo que
    `R10.2` vino a corregir cuando sólo se podía importar.

    **Los datos que el vínculo escribió se quedan, y el mensaje lo dice.** Ésa es
    la decisión de la fila y no es obvia: al vincular, el plan rellena la
    ubicación del permiso (`fill_location_gaps`), así que desvincular plantea qué
    hacer con eso. Borrarla dejaría el permiso sin coordenadas —y un permiso
    aprobado sin ubicación es peor que uno con la ubicación de un plan que ya no
    está—; conservarla en silencio dejaría un dato sin fuente visible. Se
    conserva **y se avisa**, que es el mismo trato que `LV-166` le dio a la
    procedencia: el dato se muestra con de dónde vino, y si ya no hay de dónde,
    se dice. Corregir la ubicación a mano sigue estando en el formulario.

    No hace falta escribir la bitácora del desvínculo: `GeoPlanPermissionLink`
    (`OPS-7`) registra todo cambio de esa FK por sí solo, incluido el paso a
    nulo, así que un registro propio acá serían dos versiones del mismo hecho.

    `permission_action = "change"` sobre `GeoPlan`, igual que al vincular: lo que
    se modifica es el plan.
    """

    model = GeoPlan
    permission_action = "change"

    def post(self, request, pk):
        permission = get_object_or_404(
            scope_queryset_to_tenant(
                FlightPermission.objects.all(), request.user, "cost_center__tenant_id"
            ),
            pk=pk,
            is_active=True,
        )
        plan = lookup_by_pk(
            GeoPlan.objects.filter(flight_permission=permission, is_active=True),
            request.POST.get("plan"),
        )
        if plan is None:
            # Mismo criterio que al vincular: un plan que no es de este permiso
            # no es un error del sistema sino un formulario viejo o una URL
            # armada a mano, y se responde diciéndolo.
            messages.error(request, _("That plan is not linked to this permit."))
            return redirect(permission)

        unlink_plan_with_record(request, plan, permission)
        messages.success(
            request,
            _(
                "Plan %(title)s unlinked. The location it filled in stays on the "
                "permit: correct it by editing the permit if it is wrong."
            )
            % {"title": plan.title},
        )
        return redirect(permission)


class GeoPlanSplitIntoRequests(ModelPermissionRequiredMixin, View):
    """Separar un plan multi-círculo en solicitudes, una por circunferencia.

    GET muestra la vista previa —cuántas secciones, con qué avisos— y POST las
    crea. La vista previa no es un adorno: el KMZ real trajo seis secciones con
    problema de dato, y crear cuarenta y siete filas sin haberlas mirado sería
    enterrar ese hallazgo.
    """

    model = FlightRequest
    permission_action = "add"

    def get(self, request, pk):
        plan = self._plan(pk)
        # LV-278: la vista previa muestra **lo que se va a declarar** —la misma
        # fila de `plan_sections` que usan la hoja y la creación—, no la sección
        # cruda. Antes, sobre un área irregular, mostraba el punto dibujado y la
        # solicitud se creaba con otro centro.
        rows = []
        for row in plan_sections(plan):
            brings, missing = kmz_contents(row)
            rows.append(
                {
                    "section": row["section"],
                    "lat": row["lat_readable"],
                    "lon": row["lon_readable"],
                    "radius_m": row["radius_m"],
                    "modality": row["modality"],
                    "modality_label": row["modality_label"],
                    # LV-278: «qué traerá este KMZ», por área.
                    "brings": brings,
                    "missing": missing,
                    "warnings": [
                        SECTION_WARNINGS.get(code, code) for code in row["warnings"]
                    ],
                }
            )
        # «3 Punto Centro · 1 Triangular»: el resumen de arriba, en el orden en que
        # aparece cada modalidad por primera vez.
        summary = {}
        for row in rows:
            entry = summary.setdefault(
                row["modality"], {"label": row["modality_label"], "count": 0}
            )
            entry["count"] += 1
        return render(
            request,
            "operations/flight_request_split.html",
            {
                "plan": plan,
                "sections": rows,
                "summary": list(summary.values()),
                "existing": FlightRequest.objects.filter(
                    source_plan=plan, is_active=True
                ).count(),
            },
        )

    def post(self, request, pk):
        plan = self._plan(pk)
        requests, _sections = create_requests_from_plan(plan, created_by=request.user)
        set_audit_context(
            request,
            plan,
            action="geoplan_split_into_requests",
            metadata={"created": len(requests)},
        )
        messages.success(
            request,
            _("Created %(count)s flight requests from this plan.")
            % {"count": len(requests)},
        )
        return redirect("flight-request-list")

    def _plan(self, pk):
        # LV-368 (fase 5): la vista previa del formulario enlaza acá, así que se acota por empresa
        # como el resto de las puertas del plan (F-08): un plan ajeno es 404, no su vista previa.
        plan = get_object_or_404(
            scope_queryset_to_tenant(
                GeoPlan.objects.all(), self.request.user, "cost_center__tenant_id"
            ),
            pk=pk,
            is_active=True,
        )
        if plan.current_version is None:
            raise Http404("The plan has no content to split.")
        return plan


class PreflightCheckView(ModelPermissionRequiredMixin, View):
    """`UX-29` · El chequeo prevuelo de un vuelo: verlo, contestarlo, y nada más.

    **El permiso es el del vuelo** (`operations.change_flightrecord`) y no uno
    propio: el chequeo *es* parte del expediente del vuelo, y un permiso separado
    habría creado la situación de alguien que puede editar la bitácora pero no
    su chequeo — dos mitades del mismo hecho con dos llaves distintas.

    ⚠️ **La lista se materializa al abrir, no al crear el vuelo.** Un vuelo
    cargado antes de que existiera la lista tiene que poder recibir la suya, y
    una señal en `FlightRecord.save` habría dejado sin chequeo a todo lo cargado
    hasta hoy. El costo es que abrir esta pantalla escribe la primera vez; se
    paga a propósito, y por eso las respuestas nacen en «sin contestar» y no en
    «conforme»: lo que se crea es el formulario en blanco, no una declaración.
    """

    model = FlightRecord
    permission_action = "change"

    def _record(self, pk):
        return get_object_or_404(
            scope_queryset_to_visible_tenants(
                FlightRecord.objects.select_related("aircraft", "pilot", "permission"),
                self.request.user,
                RECORD_TENANT_PATH,
            ),
            pk=pk,
            is_active=True,
        )

    def get(self, request, pk):
        record = self._record(pk)
        check = self._ensure(record)
        return render(
            request,
            "operations/preflight_check.html",
            {
                "record": record,
                "check": check,
                # LV-238: el encabezado y la acción de firmar no se leen del vuelo
                # dentro de la plantilla, porque un chequeo puede no tener vuelo.
                "subject": {
                    "link_url": reverse("record-detail", args=[record.pk]),
                    "link_label": str(record),
                    "aircraft": record.aircraft,
                    "who": record.pilot,
                    "date": record.actual_date,
                },
                "sign_url": reverse("preflight-sign", args=[record.pk]),
                "answers": check.answers.all() if check else [],
                # ⚠️ «Sin contestar» **no se ofrece como opción**, y por eso se
                # filtra acá y no en la plantilla. No es una respuesta: es el
                # estado inicial. Ofrecerlo contradecía a `sign()`, que
                # justamente exige que no quede ninguno — y dejaba elegir
                # activamente "no lo miré" en la pantalla que existe para
                # registrar que sí se miró. Sin contestar = ningún radio marcado.
                "values": [
                    (value, label)
                    for value, label in PreflightAnswer.VALUE_CHOICES
                    if value != PreflightAnswer.PENDING
                ],
            },
        )

    def post(self, request, pk):
        record = self._record(pk)
        check = self._ensure(record)
        if check is None:
            raise Http404("There is no checklist for this aircraft.")
        if check.is_signed:
            # Firmado es firmado. El guard de verdad vive acá y no en la
            # plantilla: esconder el botón no impide un POST.
            messages.error(request, _("This preflight check is already signed."))
            return redirect("preflight-check", pk=record.pk)

        allowed = {value for value, _label in PreflightAnswer.VALUE_CHOICES}
        for answer in check.answers.all():
            value = request.POST.get(f"value-{answer.pk}")
            if value in allowed:
                answer.value = value
            answer.comment = request.POST.get(f"comment-{answer.pk}", "").strip()
            answer.save(update_fields=["value", "comment", "updated_at"])
        set_audit_context(request, check, action="preflight_answered")
        messages.success(request, _("Saved successfully."))
        return redirect("preflight-check", pk=record.pk)

    @staticmethod
    def _ensure(record):
        """El chequeo de este vuelo, creándolo desde la plantilla si hace falta.

        Devuelve `None` cuando **no hay ninguna lista configurada** que aplique.
        Es un caso real —una instalación recién puesta no tiene listas— y la
        pantalla lo dice en vez de inventar una lista vacía que alguien podría
        firmar creyendo que comprobó algo.
        """
        existing = getattr(record, "preflight_check", None)
        if existing is not None:
            return existing
        checklist = PreflightChecklist.for_aircraft(record.aircraft)
        if checklist is None:
            return None
        # LV-238: un solo camino para copiar los puntos (ver `open_from_checklist`).
        return PreflightCheck.open_from_checklist(checklist, flight_record=record)


def _values_without_pending():
    """Las opciones de respuesta, sin «sin contestar» (no es una respuesta)."""
    return [
        (value, label)
        for value, label in PreflightAnswer.VALUE_CHOICES
        if value != PreflightAnswer.PENDING
    ]


class PreflightStartView(ModelPermissionRequiredMixin, View):
    """LV-238 · Empezar un chequeo prevuelo **antes de que exista el vuelo**.

    Pedido del usuario (2026-10-07, al decidir `LV-238`): que se pueda crear y firmar
    antes de volar. Sale de la ficha del permiso: el chequeo nace ligado a **ese
    permiso, una aeronave de su flota y el día previsto**, y cuando el vuelo se
    registre lo adopta (`PreflightCheck.adopt_for`).

    El permiso exigido es el de **registrar un vuelo** (`add_flightrecord`), el
    mismo criterio de `UX-29`: quien carga la bitácora es quien hace el chequeo, y una
    llave propia habría dejado a alguien con una mitad del acto.
    """

    model = FlightRecord
    permission_action = "add"

    def post(self, request, pk):
        permission = get_object_or_404(
            scope_queryset_to_visible_tenants(
                FlightPermission.objects.all(), request.user, PERMISSION_TENANT_PATH
            ),
            pk=pk,
            is_active=True,
        )
        # La aeronave sale **de la flota del permiso**: un chequeo de una aeronave que
        # el permiso no cubre no serviría de evidencia de ese permiso.
        aircraft = lookup_by_pk(
            permission.aircraft_fleet.filter(is_active=True),
            request.POST.get("aircraft") or None,
        )
        if aircraft is None:
            raise Http404
        try:
            planned = date.fromisoformat(request.POST.get("planned_date") or "")
        except ValueError:
            planned = timezone.localdate()
        checklist = PreflightChecklist.for_aircraft(aircraft)
        if checklist is None:
            messages.error(
                request,
                _(
                    "No preflight checklist is configured for the model %(model)s. "
                    "Nothing can be recorded until one exists."
                )
                % {"model": aircraft.model},
            )
            return redirect("permission-detail", pk=permission.pk)
        check = PreflightCheck.open_from_checklist(
            checklist, permission=permission, aircraft=aircraft, planned_date=planned
        )
        set_audit_context(request, check, action="preflight_started")
        return redirect("preflight-standalone", pk=check.pk)


class StandalonePreflightView(ModelPermissionRequiredMixin, View):
    """LV-238 · El chequeo prevuelo que todavía no tiene vuelo: verlo y contestarlo.

    Misma pantalla y mismas reglas que `PreflightCheckView` —firmado es firmado, y
    «sin contestar» no se ofrece—; cambia sólo de dónde cuelga: el permiso y la
    aeronave en vez del vuelo. El permiso exigido sigue siendo el del vuelo.
    """

    model = FlightRecord
    permission_action = "change"

    def _check(self, pk):
        return get_object_or_404(
            scope_queryset_to_visible_tenants(
                PreflightCheck.objects.select_related(
                    "permission", "aircraft", "signed_by"
                ).filter(is_active=True),
                self.request.user,
                CHECK_TENANT_PATH,
            ),
            pk=pk,
        )

    def get(self, request, pk):
        check = self._check(pk)
        return render(
            request,
            "operations/preflight_check.html",
            {
                "record": check.flight_record,
                "check": check,
                "answers": check.answers.all(),
                "values": _values_without_pending(),
                "subject": _preflight_subject(check),
                "sign_url": reverse("preflight-standalone-sign", args=[check.pk]),
            },
        )

    def post(self, request, pk):
        check = self._check(pk)
        if check.is_signed:
            messages.error(request, _("This preflight check is already signed."))
            return redirect("preflight-standalone", pk=check.pk)
        allowed = {value for value, _label in PreflightAnswer.VALUE_CHOICES}
        for answer in check.answers.all():
            value = request.POST.get(f"value-{answer.pk}")
            if value in allowed:
                answer.value = value
            answer.comment = request.POST.get(f"comment-{answer.pk}", "").strip()
            answer.save(update_fields=["value", "comment", "updated_at"])
        set_audit_context(request, check, action="preflight_answered")
        messages.success(request, _("Saved successfully."))
        return redirect("preflight-standalone", pk=check.pk)


class StandalonePreflightSignView(ModelPermissionRequiredMixin, View):
    """LV-238 · Firmar el chequeo que aún no tiene vuelo (un POST propio, como `UX-29`)."""

    model = FlightRecord
    permission_action = "change"

    def post(self, request, pk):
        check = get_object_or_404(
            scope_queryset_to_visible_tenants(
                PreflightCheck.objects.all(), request.user, CHECK_TENANT_PATH
            ),
            pk=pk,
            is_active=True,
        )
        try:
            check.sign(request.user)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            set_audit_context(request, check, action="preflight_signed")
            messages.success(request, _("Preflight check signed."))
        return redirect("preflight-standalone", pk=check.pk)


def _preflight_subject(check):
    """De qué trata un chequeo sin vuelo, para el encabezado de su pantalla."""
    return {
        "link_url": reverse("permission-detail", args=[check.permission_id]),
        "link_label": str(check.permission),
        "aircraft": check.aircraft,
        "who": "",
        "date": check.planned_date,
    }


class PreflightSignView(ModelPermissionRequiredMixin, View):
    """Firmar cierra el chequeo. Por eso es un POST propio y no un campo más.

    Firmar es un acto, no un dato: mezclarlo con "guardar respuestas" habría
    hecho que quien contesta el último punto firmara sin querer.
    """

    model = FlightRecord
    permission_action = "change"

    def post(self, request, pk):
        record = get_object_or_404(
            scope_queryset_to_visible_tenants(
                FlightRecord.objects.all(), request.user, RECORD_TENANT_PATH
            ),
            pk=pk,
            is_active=True,
        )
        check = getattr(record, "preflight_check", None)
        if check is None:
            raise Http404("There is no preflight check on this flight.")
        try:
            check.sign(request.user)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            set_audit_context(request, check, action="preflight_signed")
            messages.success(request, _("Preflight check signed."))
        return redirect("preflight-check", pk=record.pk)


class CanIFlyView(LoginRequiredMixin, TemplateView):
    """`UX-27` · «¿Puedo volar?» — una respuesta, para una terna, hoy.

    `LoginRequiredMixin` a secas y **no** un permiso de modelo, que es la misma
    excepción que la bandeja de trabajo (`UX-13`) y por eso se explica igual:
    esta pantalla no tiene modelo propio del cual pedir permiso y cruza cuatro.
    El control está en los desplegables — cada uno se llena **sólo si quien mira
    puede ver ese padrón**, así que alguien sin `registry.view_operator` no puede
    ni elegir una persona, y sin terna no hay veredicto que filtre nada.

    Todo por `GET` y sin escribir una fila: la pantalla lee. Eso la vuelve
    enlazable —un supervisor puede mandar el enlace de la terna exacta— y deja
    fuera cualquier duda sobre si consultar «¿puedo volar?» deja rastro de haber
    autorizado algo. No autoriza: dice lo que los registros dicen.
    """

    template_name = "operations/can_i_fly.html"

    #: Qué permiso gatea cada desplegable. Declarado como tabla y no como tres
    #: `if` por el mismo motivo que `EXPIRATION_PERMISSIONS` del panel: un `if`
    #: olvidado no se ve, una fila que falta en la tabla salta a la vista.
    ROSTER_PERMISSIONS = {
        "aircraft": "registry.view_aircraft",
        "operator": "registry.view_operator",
        "cost_center": "registry.view_costcenter",
    }

    def get_context_data(self, **kwargs):
        from apps.registry.models import Aircraft, Operator

        from .readiness import can_fly, horizon

        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()

        rosters = {
            "aircraft": Aircraft.objects.filter(is_active=True)
            .exclude(status="retired")
            .order_by("registration"),
            "operator": Operator.objects.filter(is_active=True).order_by("full_name"),
            "cost_center": operating_cost_centers().order_by("code"),
        }
        chosen = {}
        for key, queryset in rosters.items():
            if not user.has_perm(self.ROSTER_PERMISSIONS[key]):
                # Sin permiso el desplegable llega vacío en vez de omitirse: la
                # pantalla tiene que poder decir *por qué* no se puede preguntar,
                # y un hueco silencioso se lee como pantalla rota (`LV-130`).
                rosters[key] = queryset.none()
                continue
            rosters[key] = scope_queryset_to_tenant(queryset, user)
            raw = self.request.GET.get(key)
            if raw:
                chosen[key] = lookup_by_pk(rosters[key], raw)

        context.update(
            {
                "rosters": rosters,
                "chosen": chosen,
                "today": today,
                "horizon": horizon(today),
            }
        )
        # Las tres o ninguna: media terna no tiene veredicto, y dar uno parcial
        # invitaría a leerlo como completo.
        if len(chosen) == 3 and all(chosen.values()):
            context["verdict"] = can_fly(
                chosen["aircraft"], chosen["operator"], chosen["cost_center"], today
            )
        return context
