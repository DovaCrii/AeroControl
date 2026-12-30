from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import transaction
from django.db.models import Case, CharField, Count, F, IntegerField, Prefetch, Q, When
from django.db.models.functions import Cast, Length, Substr
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import ListView, DetailView, CreateView, UpdateView, FormView
from django.utils.text import capfirst
import csv
from apps.core.list_summary import cost_center_choices, list_summary
from apps.core.exports import neutralize
from apps.core.views import (
    CsvExportMixin,
    HtmxFormMixin,
    ModelPermissionRequiredMixin,
    ModelViewPermissionRequiredMixin,
    SaveAndAddAnotherMixin,
    SearchMixin,
    StatusTransitionView,
    TenantScopedQuerysetMixin,
    _CsvEchoBuffer,
    lookup_by_pk,
)
from .models import (
    CostCenter,
    Aircraft,
    AircraftAssignment,
    Battery,
    KnowledgeAssessment,
    Operator,
    OperatorAssignment,
    Assignment,
    Qualification,
    QualificationType,
    ResourceMovementLog,
)
from apps.compliance.alerts import (
    close_alerts_of_archived,
    reopen_alerts_archived_with,
)
from apps.core.audit import set_audit_context
from apps.core.models import ImportBatch, JobRun
from apps.core.imports import CsvImportSpec
from .forms import (
    CostCenterForm,
    AircraftForm,
    OperatorForm,
    AssignmentForm,
    OperatorAssignmentForm,
    apply_location,
    OperatorBulkAssignForm,
    OperatorDepartureForm,
    AircraftAssignmentForm,
    AircraftBulkAssignForm,
    QualificationForm,
    QualificationTypeForm,
)
from .selectors import (
    authorization_items,
    closed_centre_permit_warning,
    filter_by_credential,
    filter_by_insurance,
    is_operating,
)
from .movement_views import WorkshopLinkMixin, report_moves
from .selectors import resource_situation, situation_filter
from .services import (
    bulk_assign_aircraft,
    bulk_assign_operators,
    create_initial_assignment,
)


# LV-372 (F-08): ruta al tenant de los modelos del padrón que **no** lo llevan directo. Los que sí
# (CostCenter, Aircraft, Operator, Battery) usan su propio `tenant_id`; un modelo que no figura acá ni
# tiene `tenant` es un catálogo global (tipos de habilitación, aeródromos) y no se acota.
REGISTRY_TENANT_PATHS = {
    "assignment": "cost_center__tenant_id",
    "operatorassignment": "cost_center__tenant_id",
    "aircraftassignment": "cost_center__tenant_id",
    "qualification": "operator__tenant_id",
    "knowledgeassessment": "operator__tenant_id",
}


def registry_tenant_path(model):
    """Camino ORM del modelo del padrón a su tenant, o `None` si es un catálogo global."""
    path = REGISTRY_TENANT_PATHS.get(model._meta.model_name)
    if path:
        return path
    if any(field.name == "tenant" for field in model._meta.fields):
        return "tenant_id"
    return None


class RegistryList(
    CsvExportMixin, SearchMixin, ModelViewPermissionRequiredMixin, ListView
):
    template_name = "generic/list.html"
    context_object_name = "objects"
    paginate_by = 25

    page_titles = {
        "costcenter": _("Cost centers"),
        "aircraft": _("Aircraft"),
        "operator": _("Operators"),
        "assignment": _("Resource planning"),
        "operatorassignment": _("Operator assignments"),
        "aircraftassignment": _("Aircraft assignments"),
        "qualification": _("Qualifications"),
        "battery": _("Batteries"),
    }

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = self.page_titles.get(
            self.model._meta.model_name,
            capfirst(self.model._meta.verbose_name_plural),
        )
        return context

    @property
    def tenant_scope(self):
        # LV-372: acotar por empresa **toda** lista del padrón (búsqueda, filtros, CSV y parciales
        # htmx incluidos) en `SearchMixin.get_queryset`, no sólo las que se acordaban de hacerlo.
        return registry_tenant_path(self.model)

    def scope_by_tenant(self, queryset, field="tenant_id"):
        """T3.2 Fase 2: restrict a list to the user's tenant(s).

        Only for models with a direct `tenant` FK (CostCenter/Operator/Aircraft);
        lists that scope through a relation (the assignment list, via the cost
        center) filter themselves. `None` (superuser) means no restriction.
        """
        from apps.core.tenancy import visible_tenant_ids

        tenant_ids = visible_tenant_ids(self.request.user)
        if tenant_ids is not None:
            queryset = queryset.filter(**{f"{field}__in": tenant_ids})
        return queryset


class RegistryDetail(
    TenantScopedQuerysetMixin, ModelViewPermissionRequiredMixin, DetailView
):
    template_name = "generic/detail.html"

    def get_context_data(self, **kwargs):
        """Give the detail page its actions.

        It used to offer only `javascript:history.back()`, which does nothing
        when the page is reached from a digest email or a bookmark (and dies
        under an enforcing CSP), and no way to edit or archive: retiring an
        operator or aircraft required the technical admin.
        """
        context = super().get_context_data(**kwargs)
        meta = self.model._meta
        user = self.request.user
        context["list_url"] = reverse(f"{meta.model_name}-list")
        context["update_url"] = reverse(
            f"{meta.model_name}-update", args=[self.object.pk]
        )
        context["archive_url"] = reverse(
            f"{meta.model_name}-archive", args=[self.object.pk]
        )
        context["restore_url"] = reverse(
            f"{meta.model_name}-restore", args=[self.object.pk]
        )
        context["can_change"] = user.has_perm(
            f"{meta.app_label}.change_{meta.model_name}"
        )
        context["can_archive"] = user.has_perm(
            f"{meta.app_label}.delete_{meta.model_name}"
        )
        # LV-413 / LV-423: «Volver a la lista» vuelve a la búsqueda, los filtros y la página
        # de donde se vino (fichas del operador y de la aeronave). `?back=` es sólo una
        # cadena de consulta: se re-arma con `QueryDict` sobre la ruta fija de la lista,
        # así que no puede apuntar a otro sitio (nada de redirección abierta).
        back = self.request.GET.get("back", "")
        if back:
            from django.http import QueryDict

            query = QueryDict(back, mutable=True)
            for drop in ("back", "export"):
                query.pop(drop, None)
            if query:
                context["list_url"] = f"{context['list_url']}?{query.urlencode()}"
        return context


class RegistryCreate(HtmxFormMixin, ModelPermissionRequiredMixin, CreateView):
    permission_action = "add"
    template_name = "generic/form.html"

    def get_success_url(self):
        model_name = self.model._meta.model_name
        return reverse(f"{model_name}-list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("New %(record)s") % {
            "record": self.model._meta.verbose_name
        }
        return context

    def form_valid(self, form):
        # R5.2: apps/registry/signals.py logs a ResourceMovementLog on every
        # AircraftAssignment/OperatorAssignment save and every Aircraft
        # location change, attributed to `instance._changed_by_user` when
        # set. Only bulk_assign_operators (services.py) was setting it --
        # every plain CRUD save through this base view left it blank, so a
        # movement created or edited from the ordinary form had no author.
        form.instance._changed_by_user = self.request.user
        center = None
        if self.model in (Aircraft, Operator):
            # LV-630: the cost center of a new record is its first assignment.
            center, form.instance.cost_center = form.instance.cost_center, None
        with transaction.atomic():
            response = super().form_valid(form)
            if center is not None:
                create_initial_assignment(self.object, center, self.request.user)
        return response


class RegistryUpdate(
    TenantScopedQuerysetMixin, HtmxFormMixin, ModelPermissionRequiredMixin, UpdateView
):
    permission_action = "change"
    template_name = "generic/form.html"

    def get_success_url(self):
        model_name = self.model._meta.model_name
        return reverse(f"{model_name}-list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("Edit %(record)s") % {
            "record": self.model._meta.verbose_name
        }
        return context

    def form_valid(self, form):
        # R5.2: see RegistryCreate.form_valid above -- same gap on update
        # (an edited AircraftAssignment/OperatorAssignment, or an Aircraft
        # whose current_location changed through the ordinary edit form).
        form.instance._changed_by_user = self.request.user
        return super().form_valid(form)


class RegistryArchive(ModelPermissionRequiredMixin, View):
    """Soft-archive an active record (V.30).

    Uses the delete permission because archiving is this project's delete:
    rows are never removed, only hidden (AGENTS.md). The record disappears
    from every active listing and can be restored from the archived filter.
    """

    permission_action = "delete"

    def post(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        obj = get_object_or_404(
            scope_queryset_to_tenant(
                self.model._default_manager.all(),
                request.user,
                registry_tenant_path(self.model),
            ),
            pk=pk,
            is_active=True,
        )
        # LV-205: lo que hay que cerrar y anotar **antes** de apagar la fila. Se
        # lee ahora porque después de archivar la procedencia ya no se distingue
        # de un dato viejo cualquiera.
        movement = self.before_archive(request, obj)
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        # LV-677: llamada explícita y no señal: una señal se adelantaría a la
        # salida de la empresa y `rejoin` no encontraría sus alertas.
        close_alerts_of_archived(obj)
        set_audit_context(request, obj, action="archived", metadata=movement or None)
        warning = self.archive_warning(obj)
        if warning:
            messages.warning(request, warning)
        messages.success(
            request,
            self.archived_message(obj, movement),
        )
        return redirect(self.success_url(obj))

    def archived_message(self, obj, movement):
        return _("%(name)s archived. It can be restored from the archived filter.") % {
            "name": self.model._meta.verbose_name.capitalize()
        }

    def archive_warning(self, obj):
        """What the archived record leaves pending, to say so out loud."""
        if not isinstance(obj, Aircraft):
            return None
        pending = obj.maintenance_records.filter(is_active=True).exclude(
            status="completed"
        )
        if not pending.exists():
            return None
        return _(
            "This aircraft still has open maintenance records. Close or archive them."
        )

    def before_archive(self, request, obj):
        """Gancho para lo que hay que cerrar **antes** de que la fila se apague.

        LV-205: existe porque archivar un operador no es sólo esconderlo, y
        meterlo dentro de `post` con un `if isinstance(...)` habría puesto la regla
        de un modelo en el archivador de todos. Vacío por defecto: para el resto
        de los registros archivar sigue siendo lo que era.
        """
        return None

    def success_url(self, obj):
        """A dónde volver después de archivar.

        LV-173: es un método y no un literal porque no todo lo archivable tiene
        listado propio — la prueba de conocimientos vive en la ficha de su
        persona, y `knowledgeassessment-list` no existe.
        """
        return reverse(f"{self.model._meta.model_name}-list")


class RegistryRestore(ModelPermissionRequiredMixin, View):
    """Bring an archived record back (V.30). The change permission suffices:
    restoring re-activates data that already existed."""

    permission_action = "change"

    def post(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        obj = get_object_or_404(
            scope_queryset_to_tenant(
                self.model._default_manager.all(),
                request.user,
                registry_tenant_path(self.model),
            ),
            pk=pk,
            is_active=False,
        )
        obj.is_active = True
        obj.save(update_fields=["is_active", "updated_at"])
        reopen_alerts_archived_with(obj)
        set_audit_context(request, obj, action="restored")
        messages.success(
            request,
            _("%(name)s restored.")
            % {"name": self.model._meta.verbose_name.capitalize()},
        )
        return redirect(self.success_url(obj))

    def success_url(self, obj):
        return reverse(f"{self.model._meta.model_name}-list")


class CostCenterArchive(RegistryArchive):
    """Archiving a cost center silently drops it from the digest and the
    report (V.31), so it never happens without seeing the dependents first."""

    model = CostCenter

    def post(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        obj = get_object_or_404(
            scope_queryset_to_tenant(CostCenter.objects.all(), request.user),
            pk=pk,
            is_active=True,
        )
        dependents = {
            "operators": obj.operators.filter(is_active=True).count(),
            "aircraft": obj.aircraft.filter(is_active=True).count(),
        }
        if any(dependents.values()) and request.POST.get("confirm") != "1":
            return render(
                request,
                "registry/costcenter_archive_confirm.html",
                {"object": obj, "dependents": dependents},
            )
        response = super().post(request, pk)
        # LV-378 fase 4: archivar una faena con permisos vivos no los cierra;
        # se dice cuáles son (sin bloquear: ya quedó archivada).
        obj.refresh_from_db()
        warning = closed_centre_permit_warning(obj, request.user)
        if warning:
            messages.warning(request, warning)
        return response


class KnowledgeAssessmentArchive(RegistryArchive):
    """LV-173: root puede retirar un intento de la prueba — **archivándolo**.

    Pedido del usuario. Lo que **no** se hace es borrarlo, y no es una
    formalidad: `AGENTS.md` prohíbe borrar filas operativas, y encima un intento
    aprobado **alimenta el motor de vencimientos**
    (`registry.knowledgeassessment` está en `watchables.WATCHABLE_MODELS`, y
    `generate_alerts` filtra `is_active=True`). O sea que retirar el último
    intento vigente **le apaga la alerta de vencimiento a esa persona**: su
    estado de cumplimiento cambia sin que quede rastro en ninguna pantalla.

    Por eso hay confirmación, con el mismo patrón que `CostCenterArchive`: si
    después de archivar la persona se queda **sin prueba vigente**, se dice antes
    de hacerlo, con el nombre de quién y qué deja de vigilarse. Un intento que no
    sostiene la vigencia —uno insuficiente, uno vencido, uno superado por otro
    posterior— se archiva directo, porque ahí no hay nada que advertir.

    Vuelve a la ficha de la persona: es donde vive el historial y desde donde se
    archiva, y `knowledgeassessment-list` no existe.
    """

    model = KnowledgeAssessment

    def post(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        obj = get_object_or_404(
            scope_queryset_to_tenant(
                KnowledgeAssessment.objects.select_related("operator"),
                request.user,
                registry_tenant_path(KnowledgeAssessment),
            ),
            pk=pk,
            is_active=True,
        )
        if request.POST.get("confirm") != "1" and self._is_the_valid_one(obj):
            return render(
                request,
                "registry/assessment_archive_confirm.html",
                {"object": obj, "operator": obj.operator},
            )
        return super().post(request, pk)

    def _is_the_valid_one(self, obj):
        """¿Archivar esto deja a la persona sin prueba vigente?

        Se pregunta por el **resultado**, no por la fila: no importa si este
        intento es "el último", importa si al sacarlo queda otro aprobado y sin
        vencer. Preguntarlo así cubre solo el caso de dos aprobados vigentes,
        donde archivar uno no cambia nada y advertir sería ruido.
        """
        if not obj.passed:
            return False
        today = timezone.localdate()
        if obj.expires_on and obj.expires_on < today:
            return False
        others = KnowledgeAssessment.objects.filter(
            operator=obj.operator, is_active=True, passed=True
        ).exclude(pk=obj.pk)
        if obj.kind in (
            KnowledgeAssessment.KIND_GENERAL,
            KnowledgeAssessment.KIND_LIMITATIONS,
        ):
            # LV-444: no vencen por calendario; lo que se pierde es el único
            # aprobado de ese tipo (y de ese modelo, en limitaciones).
            return not others.filter(
                kind=obj.kind, aircraft_family=obj.aircraft_family
            ).exists()
        # Anual y previos: cuentan los dos como cuestionario anual vigente.
        return not others.filter(
            kind__in=(KnowledgeAssessment.KIND_ANNUAL, KnowledgeAssessment.KIND_LEGACY),
            expires_on__gte=today,
        ).exists()

    def success_url(self, obj):
        return reverse("operator-detail", args=[obj.operator_id])


class KnowledgeAssessmentRestore(RegistryRestore):
    """Devolver un intento archivado. Vuelve a contar para el vencimiento."""

    model = KnowledgeAssessment

    def success_url(self, obj):
        return reverse("operator-detail", args=[obj.operator_id])


# One archive/restore pair per registry model, same pattern as make_views.
# CostCenterArchive above is the hand-written exception (dependent check).
# LV-205: `Operator` **sale de este bucle** y tiene su clase propia más abajo.
# Archivar a una persona que se retira no es sólo esconder la fila: hay que cerrar
# su asignación y dejar anotado de qué faena venía. Se saca del bucle en vez de
# reasignar el `globals()` después, que habría dejado dos definiciones del mismo
# nombre y la de arriba muerta sin que se vea.
for _model, _name in (
    (Aircraft, "Aircraft"),
    (Assignment, "Assignment"),
    (OperatorAssignment, "OperatorAssignment"),
    (AircraftAssignment, "AircraftAssignment"),
    (Qualification, "Qualification"),
):
    globals()[f"{_name}Archive"] = type(
        f"{_name}Archive", (RegistryArchive,), {"model": _model}
    )
for _model, _name in (
    (CostCenter, "CostCenter"),
    (Aircraft, "Aircraft"),
    (Assignment, "Assignment"),
    (OperatorAssignment, "OperatorAssignment"),
    (AircraftAssignment, "AircraftAssignment"),
    (Qualification, "Qualification"),
):
    globals()[f"{_name}Restore"] = type(
        f"{_name}Restore", (RegistryRestore,), {"model": _model}
    )


class OperatorArchive(RegistryArchive):
    """LV-205: archivar a alguien que se retira deja **de dónde venía**.

    Pedido del usuario: *"tenemos operadores que ahora se están retirando; debemos
    dejar la trazabilidad […] al sacarlo del contrato o de la empresa dejar anotado
    el movimiento y qué centro de costo estuvo ligado, así dejamos un registro de
    dónde provenía"*.

    Tres de las cuatro piezas ya existían — archivar, el historial de
    `OperatorAssignment`, y que un archivado no afecte al manual (el import del
    Capítulo 1 cruza por `employee_id` **sin** filtrar `is_active`, así que lo salta
    en vez de recrearlo). Lo que faltaba es esto: **cerrar el movimiento**.

    Sin cerrarlo, un operador retirado se queda con una asignación **abierta** a
    una faena, o sea contando como dotación de un contrato en el que ya no está —
    y ése es justo el registro que el usuario quiere poder leer al revés.

    **La faena se anota en el movimiento y no se deduce de la ficha**, y eso es lo
    que hace que el registro sirva dentro de un año: `Operator.cost_center` puede
    cambiar después (o quedar nulo), y entonces "de dónde venía" contestaría con el
    dato de hoy en vez del de la salida. Va en la metadata de la auditoría, que es
    donde el resto de la app deja los hechos fechados.

    Se cierran las asignaciones **abiertas** (`planned` y `active`, la misma
    definición de "tiene faena" que `ACTIVE_STATUSES` ya usa) y se suma la faena de
    la ficha si no estaba entre ellas: hay operadores con `cost_center` cargado y
    sin asignación formal, y perder esa procedencia por no tener fila sería perder
    justo el caso más común del padrón viejo.
    """

    model = Operator

    def before_archive(self, request, obj):
        # LV-369: el cierre de asignaciones se mudó a `Operator.close_open_assignments`
        # (lo comparte «registrar la salida»); acá sigue siendo «hoy».
        return obj.close_open_assignments(timezone.localdate())

    def archived_message(self, obj, movement):
        if not movement:
            return super().archived_message(obj, movement)
        # Nombra la faena en el aviso, no sólo en la auditoría: quien archiva es
        # quien puede corregir en el momento si se equivocó de persona, y "venía
        # de CC738" es lo que se lo dice. Mismo criterio que `duplicates.py`.
        return _(
            "%(name)s archived. Came from %(centers)s; the assignment was closed "
            "today and it is on record."
        ) % {"name": obj.full_name, "centers": ", ".join(movement["cost_centers"])}


class OperatorRestore(RegistryRestore):
    """Devolver una ficha archivada; si la persona había salido, **reincorporarla**.

    LV-369: restaurar a alguien con `left_company_on` sin limpiarlo dejaría una
    ficha activa que dice que salió (y que `clean()` rechaza). Quien salió se
    reincorpora con `Operator.rejoin`, que conserva el rastro en la auditoría y
    reabre las alertas que la salida había resuelto.
    """

    model = Operator

    def post(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        obj = get_object_or_404(
            scope_queryset_to_tenant(Operator.objects.all(), request.user),
            pk=pk,
            is_active=False,
        )
        if not obj.has_left_company:
            return super().post(request, pk)
        metadata = obj.rejoin(user=request.user)
        # LV-677: quien se archivó antes de registrar la salida.
        reopen_alerts_archived_with(obj)
        set_audit_context(request, obj, action="operator_rejoined", metadata=metadata)
        messages.success(
            request,
            _("%(name)s rejoined the company. Their history is kept.")
            % {"name": obj.full_name},
        )
        return redirect(reverse("operator-detail", args=[obj.pk]))


class OperatorDeparture(ModelPermissionRequiredMixin, View):
    """LV-369: «Registrar salida de la empresa» (formulario de confirmación, POST).

    **Permisos: `delete_operator` y `change_operator`, los dos.** Archivar es el
    «borrar» de este proyecto (AGENTS.md) y esta acción apaga la ficha igual que
    archivar, así que no puede ser más fácil que archivar; y además escribe un
    dato sensible de la persona, que es de quien puede editar operadores. Sin los
    dos, 403. No existe `DELETE`: nada se borra.

    El objeto se busca acotado al tenant (404 cross-tenant). Vale también sobre
    una ficha ya archivada, para quien se retiró antes de que existiera esto.
    """

    model = Operator
    template_name = "registry/operator_departure.html"

    def get_permission_required(self):
        return ("registry.delete_operator", "registry.change_operator")

    def _operator(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        return get_object_or_404(
            scope_queryset_to_tenant(
                Operator.objects.select_related("cost_center"), request.user
            ),
            pk=pk,
        )

    def get(self, request, pk):
        operator = self._operator(request, pk)
        if operator.has_left_company:
            return redirect(reverse("operator-detail", args=[operator.pk]))
        return self._render(request, operator, OperatorDepartureForm())

    def post(self, request, pk):
        operator = self._operator(request, pk)
        if operator.has_left_company:
            return redirect(reverse("operator-detail", args=[operator.pk]))
        form = OperatorDepartureForm(request.POST)
        if form.is_valid():
            try:
                metadata = operator.register_departure(
                    left_on=form.cleaned_data["left_company_on"],
                    reason=form.cleaned_data["departure_reason"],
                    note=form.cleaned_data["departure_note"],
                    user=request.user,
                )
            except ValidationError as exc:
                for field, messages_ in exc.message_dict.items():
                    for message in messages_:
                        form.add_error(field if field in form.fields else None, message)
            else:
                set_audit_context(
                    request, operator, action="operator_left_company", metadata=metadata
                )
                messages.success(
                    request,
                    _(
                        "%(name)s is recorded as having left the company on "
                        "%(date)s. The record is kept."
                    )
                    % {
                        "name": operator.full_name,
                        "date": operator.left_company_on.strftime("%d-%m-%Y"),
                    },
                )
                return redirect(reverse("operator-detail", args=[operator.pk]))
        return self._render(request, operator, form, status=422)

    def _render(self, request, operator, form, status=200):
        open_assignments = operator.cc_assignments.filter(
            is_active=True, status__in=OperatorAssignment.ACTIVE_STATUSES
        ).count()
        return render(
            request,
            self.template_name,
            {
                "object": operator,
                "form": form,
                "title": _("Register departure from the company"),
                "open_assignments": open_assignments,
                "detail_url": reverse("operator-detail", args=[operator.pk]),
            },
            status=status,
        )


def make_views(model, form, prefix):
    return (
        type(f"{prefix}List", (RegistryList,), {"model": model}),
        type(f"{prefix}Detail", (RegistryDetail,), {"model": model}),
        type(
            f"{prefix}Create", (RegistryCreate,), {"model": model, "form_class": form}
        ),
        type(
            f"{prefix}Update", (RegistryUpdate,), {"model": model, "form_class": form}
        ),
    )


(
    _CostCenterAutoList,
    _CostCenterAutoDetail,
    CostCenterCreate,
    _CostCenterAutoUpdate,
) = make_views(CostCenter, CostCenterForm, "CostCenter")


class CostCenterUpdate(_CostCenterAutoUpdate):
    """LV-378 fase 4: al sacar una faena de operación (contrato cerrado o sin
    vuelo) se avisa de los permisos vivos que deja, con folio y enlace. No
    bloquea el guardado y no cambia el estado de ningún permiso."""

    def form_valid(self, form):
        before = CostCenter.objects.get(pk=self.object.pk)
        was_operating = is_operating(before)
        response = super().form_valid(form)
        if was_operating and not is_operating(self.object):
            warning = closed_centre_permit_warning(self.object, self.request.user)
            if warning:
                messages.warning(self.request, warning)
        return response


# LV-36: the cost-center form is grouped into labelled sections (Identification
# / Responsible / Notes) instead of one flat list. Both entry points are
# covered: full page (Edit from the detail) and HTMX modal (Edit from the list).
for _cc_view in (CostCenterCreate, CostCenterUpdate):
    _cc_view.template_name = "registry/costcenter_form.html"
    _cc_view.htmx_template_name = "registry/_costcenter_form_content.html"


def _cost_center_roster(assignment_model, resource_model, cost_center, today, label):
    """LV-667: the cost center's current and upcoming assignments, plus the LV-33
    backup: resources linked by `cost_center` directly (imports that never ran the
    backfill) as unsaved rows. The backup is per resource: it skips whoever holds a
    current assignment anywhere, and never revives one that ended in this center.
    """
    field = assignment_model.resource_field
    assignments = assignment_model.objects.filter(is_active=True)
    rows = list(
        assignments.filter(
            situation_filter("current", today) | situation_filter("future", today),
            cost_center=cost_center,
        ).select_related(field)
    )
    current = assignments.filter(situation_filter("current", today))
    ended_here = assignments.filter(
        situation_filter("ended", today), cost_center=cost_center
    )
    backup = (
        resource_model.objects.filter(cost_center=cost_center, is_active=True)
        .exclude(pk__in=[getattr(row, f"{field}_id") for row in rows])
        .exclude(pk__in=current.values(f"{field}_id"))
        .exclude(pk__in=ended_here.values(f"{field}_id"))
    )
    rows += [
        assignment_model(cost_center=cost_center, status="active", **{field: resource})
        for resource in backup
    ]
    return sorted(rows, key=lambda row: getattr(getattr(row, field), label))


class CostCenterDetail(RegistryDetail):
    """OPS-2: the contract's own page, with equipment/fleet/permits/documents/
    history as tabs instead of one mixed table (the SIGO screen this mirrors
    dumps every entity's history into a single list; here each stays separate,
    see docs/dev/ops-contract-tracking-plan.md).

    Overrides the make_views()-generated CostCenterDetail above (same name,
    later in module execution order, so the URL wiring in urls.py -- which does
    getattr(views, "CostCenterDetail") -- picks up this richer view).

    Each tab is gated by the permission that already governs its own data (the
    calendar's CALENDAR_EVENT_PERMISSIONS convention): a user missing that
    permission does not get a 403 for the whole page, the tab is simply absent,
    same as a source with no view permission never appearing on the calendar.
    """

    model = CostCenter
    template_name = "registry/costcenter_detail.html"

    def get_context_data(self, **kwargs):
        from apps.compliance.attachments import attached_documents_context
        from apps.operations.models import FlightPermission

        from .selectors import movements_for_cost_center, site_drones

        context = super().get_context_data(**kwargs)
        cost_center = self.object
        user = self.request.user
        today = timezone.localdate()

        if user.has_perm("registry.view_operatorassignment"):
            assignments = _cost_center_roster(
                OperatorAssignment, Operator, cost_center, today, "full_name"
            )
            operator_ids = [a.operator_id for a in assignments]
            # LV-667: the DGAC credential counts too, and archived ratings do not.
            expired_operator_ids = set(
                Qualification.objects.filter(
                    operator_id__in=operator_ids,
                    is_active=True,
                    expiry_date__lt=today,
                ).values_list("operator_id", flat=True)
            ) | {
                a.operator_id
                for a in assignments
                if a.operator.credential_expiry and a.operator.credential_expiry < today
            }
            context["operator_assignments"] = assignments
            context["expired_operator_ids"] = expired_operator_ids
        else:
            context["operator_assignments"] = None

        if user.has_perm("registry.view_aircraftassignment"):
            context["aircraft_assignments"] = _cost_center_roster(
                AircraftAssignment, Aircraft, cost_center, today, "registration"
            )
        else:
            context["aircraft_assignments"] = None

        if user.has_perm("operations.view_flightpermission"):
            context["flight_permissions"] = FlightPermission.objects.filter(
                cost_center=cost_center, is_active=True
            ).order_by("-valid_from")
        else:
            context["flight_permissions"] = None

        # LV-465: drones × permisos. Cruza dos datos con su propio permiso, así que
        # sólo se dibuja con los dos (la ficha ya exige el de la faena).
        if user.has_perm("operations.view_flightpermission") and user.has_perm(
            "registry.view_aircraftassignment"
        ):
            context["site_drones"] = site_drones(cost_center, today)
        else:
            context["site_drones"] = None

        context.update(attached_documents_context(user, cost_center))

        if user.has_perm("registry.view_resourcemovementlog"):
            context["movements"] = movements_for_cost_center(cost_center)
        else:
            context["movements"] = None

        return context


_AircraftAutoList, _AircraftAutoDetail, AircraftCreate, AircraftUpdate = make_views(
    Aircraft, AircraftForm, "Aircraft"
)
# LV-423: el formulario de la aeronave en secciones (como el de la faena, LV-36), tanto en
# página completa (Editar desde la ficha) como en el modal HTMX (Editar desde la lista).
AircraftUpdate = type("AircraftUpdate", (WorkshopLinkMixin, AircraftUpdate), {})
for _aircraft_view in (AircraftCreate, AircraftUpdate):
    _aircraft_view.template_name = "registry/aircraft_form.html"
    _aircraft_view.htmx_template_name = "registry/_aircraft_form_content.html"
(
    _OperatorAutoList,
    _OperatorAutoDetail,
    _OperatorAutoCreate,
    OperatorUpdate,
) = make_views(Operator, OperatorForm, "Operator")


class OperatorCreate(_OperatorAutoCreate):
    """LV-405: «Nuevo: operador», con la opción de cargar la credencial DGAC (PDF).

    Ver `operator_intake`: el PDF queda provisional con un token firmado, el alta sale
    prellenada con lo leído (una propuesta) y, al guardar, el operador y su documento
    de credencial se crean en la misma transacción. Sin token, es el alta de siempre.
    """

    template_name = "registry/operator_form.html"

    def _token(self):
        return self.request.POST.get("credential_token") or self.request.GET.get(
            "credential", ""
        )

    def _pending(self):
        from .operator_intake import pending_or_none

        user = self.request.user
        if not user.has_perm("compliance.add_document"):
            return None
        if not hasattr(self, "_pending_cache"):
            self._pending_cache = pending_or_none(self._token(), user)
        return self._pending_cache

    def get_initial(self):
        from .operator_intake import initial_from

        initial = super().get_initial()
        pending = self._pending()
        if pending is not None and self.request.method == "GET":
            initial.update(initial_from(pending.proposals))
        return initial

    def get(self, request, *args, **kwargs):
        if self._token() and self._pending() is None:
            messages.warning(
                request,
                _(
                    "The credential upload expired or is no longer valid. Upload it again."
                ),
            )
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        from .operator_intake import read_summary

        context = super().get_context_data(**kwargs)
        pending = self._pending()
        context["can_upload_credential"] = self.request.user.has_perm(
            "compliance.add_document"
        )
        context["credential_token"] = self._token() if pending else ""
        if pending is not None:
            read, doubtful = read_summary(pending.proposals)
            context["credential_unreadable"] = pending.proposals is None
            context["credential_read"] = read
            context["credential_doubtful"] = doubtful
        return context

    def form_valid(self, form):
        from apps.compliance.views import uploaded_file_cleanup

        from .operator_intake import attach_credential, delete_pending

        pending = self._pending()
        if pending is None:
            if self._token():
                messages.warning(
                    self.request,
                    _(
                        "The credential upload expired or is no longer valid, so no "
                        "file was attached. Upload it again from the operator's record."
                    ),
                )
            return super().form_valid(form)
        with uploaded_file_cleanup() as stored, transaction.atomic():
            response = super().form_valid(form)
            document, stored["path"] = attach_credential(
                self.object, pending, self.request.user
            )
        delete_pending(pending.path)
        if document is not None:
            set_audit_context(
                self.request,
                self.object,
                action="operator_created_with_credential",
                metadata={"document": str(document.pk)},
            )
            messages.success(
                self.request, _("The DGAC credential was saved with the operator.")
            )
        return response


class OperatorList(RegistryList):
    """LV-9: a useful operator list instead of Name/Created/Status.

    Shows RUT, DGAC credential, cost center and the qualifications as the DGAC
    states them (LV-152 replaced the derived current/expired badge, which read
    "current" for every undated qualification).
    """

    model = Operator
    template_name = "registry/operator_list.html"
    # T5.6/F-13: the live-search/pagination partial must carry this list's own
    # columns, or an HTMX search collapsed them to the generic Name/Created/Status.
    htmx_template_name = "registry/_operator_rows.html"
    # LV-280. «Archivo» y «Habilitaciones» salen de documentos y de una relación:
    # no hay un valor propio que ordene la fila.
    sortable_columns = {
        "name": "full_name",
        "credential": "dgac_credential",
        "expiry": "credential_expiry",
        "cost_center": "cost_center__code",
    }
    # LV-413: también por faena (código y nombre) y por lo que dice la habilitación.
    # El RUT sin puntos ni guion lo suma `search_filter`.
    search_fields = [
        "full_name",
        "employee_id",
        "rut",
        "dgac_credential",
        "cost_center__code",
        "cost_center__name",
        "authorizations",
    ]
    # LV-413: los filtros propios de esta lista (además de `q` y del estado). Son los
    # que varían los atajos, y los que cuentan como «hay un filtro puesto».
    FILTER_KEYS = ("credential", "pdf", "cost_center", "model")
    CREDENTIAL_CHOICES = (
        ("lapsed", gettext_lazy("Lapsed")),
        ("soon", gettext_lazy("Expires in 30 days or less")),
        ("warning", gettext_lazy("Expires in 31 to 60 days")),
        ("current", gettext_lazy("In force (more than 60 days)")),
        ("missing", gettext_lazy("No date on file")),
        ("attention", gettext_lazy("Needs attention (lapsed or no date)")),
    )

    def search_filter(self, query_text):
        """LV-413: un RUT se encuentra escrito con o sin puntos y guion.

        El RUT se guarda canónico (`12345678-9`, LV-143), pero quedan fichas viejas
        con puntos, y la gente lo tipea de las dos formas. Se compara sin separadores
        de los dos lados; sólo cuando lo buscado parece un RUT (dígitos y quizá una K),
        para no convertir cualquier búsqueda corta en una búsqueda de números.
        """
        import re

        from django.db.models import Value
        from django.db.models.functions import Replace
        from django.db.models.lookups import IContains

        query = super().search_filter(query_text)
        plain = re.sub(r"[.\-\s]", "", query_text)
        if len(plain) >= 3 and re.fullmatch(r"\d+[kK]?", plain):
            rut_plain = Replace(
                Replace("rut", Value("."), Value("")), Value("-"), Value("")
            )
            query |= Q(IContains(rut_plain, plain))
        return query

    def _filter_params(self):
        """Los filtros pedidos, ya limpios: lo desconocido se ignora (convención del repo)."""
        get = self.request.GET
        return {key: get.get(key, "").strip() for key in self.FILTER_KEYS}

    def apply_filters(self, queryset, params):
        """LV-413: credencial, PDF, faena y modelo habilitado, combinables (Y)."""
        from django.db.models import Exists, OuterRef

        queryset = filter_by_credential(
            queryset, params.get("credential"), timezone.localdate()
        )
        pdf = params.get("pdf")
        if pdf == "yes":
            queryset = queryset.filter(has_credential_pdf=True)
        elif pdf == "no":
            queryset = queryset.filter(has_credential_pdf=False)
        cost_center = params.get("cost_center")
        if cost_center == "none":
            queryset = queryset.filter(cost_center__isnull=True)
        elif cost_center:
            from apps.core.views import lookup_by_pk

            # Un pk malformado o de otra empresa no filtra por nada visible: lista vacía,
            # no un 500 ni una fuga (la lista ya viene acotada por empresa).
            chosen = lookup_by_pk(CostCenter.objects.all(), cost_center)
            queryset = (
                queryset.filter(cost_center=chosen) if chosen else queryset.none()
            )
        model = params.get("model")
        if model:
            # El texto de la DGAC manda (LV-152); el catálogo estructurado, si alguien lo
            # cargó, también cuenta.
            structured = Qualification.objects.filter(
                operator=OuterRef("pk"),
                is_active=True,
                qualification_type__name__icontains=model,
            )
            queryset = queryset.filter(
                Q(authorizations__icontains=model) | Q(Exists(structured))
            )
        return queryset

    def _quick_filters(self):
        """LV-413: los atajos con su conteo. El número es **el de filas que trae el clic**:
        se cuenta con todos los filtros puestos y el del atajo encima (LV-242: una cifra
        que no coincide con la lista deja de ser creíble). Un atajo activo se apaga con el
        mismo clic."""
        chips = (
            ("credential", "lapsed", _("Credential lapsed")),
            ("credential", "soon", _("About to expire")),
            ("pdf", "no", _("No PDF")),
            ("cost_center", "none", _("No cost center")),
        )
        current = self._filter_params()
        result = []
        for key, value, label in chips:
            params = dict(current, **{key: value})
            query = self.request.GET.copy()
            for drop in ("page", "export"):
                query.pop(drop, None)
            active = current.get(key) == value
            if active:
                query.pop(key, None)
            else:
                query[key] = value
            result.append(
                {
                    "label": label,
                    "count": self.apply_filters(self._base_queryset, params).count(),
                    "active": active,
                    "url": f"?{query.urlencode()}",
                }
            )
        return result

    def _cost_center_options(self):
        """Las faenas que aparecen en el padrón visible: código y nombre ya se ven en la
        columna, así que el selector no muestra nada que la lista no muestre."""
        return (
            self.scope_by_tenant(CostCenter.objects.all())
            .filter(operators__isnull=False)
            .distinct()
            .order_by(Length("code"), "code")
        )

    def _model_options(self):
        """Los modelos habilitados, sacados del texto de la DGAC de las personas visibles
        (sin repetir mayúsculas/minúsculas). Cada opción trae al menos una fila."""
        seen = {}
        texts = self.scope_by_tenant(Operator.objects.exclude(authorizations=""))
        for text in texts.values_list("authorizations", flat=True):
            for item in authorization_items(text):
                if len(item) <= 40:
                    seen.setdefault(item.casefold(), item)
        return sorted(seen.values(), key=str.casefold)

    @property
    def csv_fields(self):
        """LV-369: la exportación lleva la columna de salida **sólo con permiso**.

        Sin `csv_fields` el mixin exporta todos los campos del modelo, y el motivo
        y la nota de salida son datos sensibles: sólo con `change_operator`. La
        neutralización de fórmulas la hace el mixin, no se reimplementa.
        """
        hidden = {"id", "notes", "is_active", "created_at", "updated_at"}
        if not self.request.user.has_perm("registry.change_operator"):
            hidden |= {"left_company_on", "departure_reason", "departure_note"}
        return [f for f in Operator._meta.fields if f.name not in hidden]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["can_depart"] = user.has_perm("registry.delete_operator") and (
            user.has_perm("registry.change_operator")
        )
        # LV-413: filtros, atajos y el camino de vuelta desde la ficha.
        params = self._filter_params()
        context["filters"] = params
        context["credential_choices"] = self.CREDENTIAL_CHOICES
        context["cost_center_options"] = self._cost_center_options()
        context["model_options"] = self._model_options()
        context["quick_filters"] = self._quick_filters()
        context["is_filtered"] = context.get("is_filtered") or any(params.values())
        back = self.request.GET.copy()
        for drop in ("export", "back"):
            back.pop(drop, None)
        context["list_query"] = back.urlencode()
        context["search_placeholder"] = _(
            "Name, RUT, credential, cost center or model…"
        )
        list_summary(
            context,
            self.request.GET,
            (
                ("q", _("Search"), None),
                ("credential", _("Credential"), self.CREDENTIAL_CHOICES),
                (
                    "cost_center",
                    _("Cost center"),
                    cost_center_choices(context["cost_center_options"], True),
                ),
                (
                    "pdf",
                    _("Credential PDF"),
                    (("yes", _("PDF on file")), ("no", _("No PDF"))),
                ),
                (
                    "model",
                    _("Qualified for"),
                    [(item, item) for item in context["model_options"]],
                ),
                (
                    "is_active",
                    _("Status"),
                    (
                        ("active", _("Active")),
                        ("left", _("Former employees")),
                        ("archived", _("Archived")),
                    ),
                ),
            ),
            more=("pdf", "model", "is_active"),
        )
        # El atajo a «Cargar credencial» (LV-405/LV-368) exige lo mismo que el
        # formulario de la ficha: subir un documento y cambiar al operador.
        context["can_upload_credential"] = user.has_perm(
            "compliance.add_document"
        ) and user.has_perm("registry.change_operator")
        context["can_view_documents"] = user.has_perm("compliance.view_document")
        return context

    def get_queryset(self):
        from django.contrib.contenttypes.models import ContentType
        from django.db.models import Exists, OuterRef, Subquery

        from apps.compliance.models import Document

        # R4.7: credential_expiry is a date the user typed in from the DGAC
        # capture (LV-29) -- it says nothing about whether the licence PDF
        # itself was ever uploaded. Without this, a row with a vigencia badge
        # looked complete even with no supporting document on file.
        credential_pdf = Document.objects.filter(
            content_type=ContentType.objects.get_for_model(Operator),
            object_id=OuterRef("pk"),
            doc_type__code="dgac-credential",
            is_active=True,
            is_current_version=True,
        )
        queryset = self.scope_by_tenant(
            super()
            .get_queryset()
            .select_related("cost_center")
            # LV-152: se fueron las dos anotaciones de habilitaciones
            # (`current_quals`/`expired_quals`). Contaban como **vigente** una
            # habilitación con vencimiento `NULL`, que es como quedaron todas las
            # importadas, así que la columna pintaba verde a casi todo el padrón
            # — el error que `LV-29` nombró para las vigencias: un nulo es "nunca
            # se ingresó", no "está bien". La columna muestra ahora el texto de
            # `authorizations`, que ya viene en la fila y no cuesta consulta.
            .annotate(has_credential_pdf=Exists(credential_pdf))
            # LV-413: y cuál es, para que la celda enlace a la credencial.
            .annotate(
                credential_pdf_id=Subquery(
                    credential_pdf.order_by("-created_at").values("pk")[:1]
                )
            )
            # R3.2: no Meta.ordering fell back to created_at (SearchMixin's
            # fallback), i.e. insertion order -- alphabetical by full name.
            #
            # LV-177: y por nombre completo se ordena por el **nombre de pila**,
            # porque es un solo campo y lo primero que trae es el nombre. A
            # alguien se lo busca por el apellido, así que con 42 personas había
            # que barrer la lista entera. Ahora manda `surnames` cuando está
            # cargado; las fichas sin cortar caen por su nombre completo en vez
            # de agruparse al principio, que es lo que haría un `''` ordenando
            # como cadena vacía — y desaparecerían del lugar donde alguien las
            # busca. `full_name` queda de desempate: dos hermanos comparten
            # apellidos y la lista no puede quedar en orden arbitrario.
            .annotate(
                sort_name=Case(
                    When(surnames="", then=F("full_name")),
                    default=F("surnames"),
                    output_field=CharField(),
                )
            )
        )
        # LV-280: el orden por apellido es el de **omisión**. Escrito dentro de la
        # cadena pisaba el que dejó `SortableColumnsMixin`, y el clic en el
        # encabezado no habría hecho nada.
        if not self._requested_sort()[0]:
            queryset = queryset.order_by("sort_name", "full_name")
        # LV-369: «Archivados» pasa a ser lo archivado **sin salida registrada**
        # (error, duplicado); quien salió de la empresa tiene su propio valor,
        # `left`. Lo resuelve el filtro del estado, sobre lo que ya dejó la base.
        status = self.request.GET.get("is_active")
        if status == "left":
            queryset = queryset.filter(left_company_on__isnull=False)
        elif status == "archived":
            queryset = queryset.filter(left_company_on__isnull=True)
        # LV-242: ver `AircraftList`. La tarjeta "Credenciales al día" decía
        # *"1 vencido · 7 sin fecha cargada"* y llevaba al padrón entero: siete
        # personas que localizar a ojo entre cuarenta y cinco.
        # LV-413: la credencial es uno de cuatro filtros combinables (`apply_filters`).
        # Lo de antes —empresa, búsqueda y estado— queda guardado: es la base sobre la
        # que se cuentan los atajos.
        self._base_queryset = queryset
        return self.apply_filters(queryset, self._filter_params())


class CostCenterList(RegistryList):
    """LV-9: contract-oriented columns (administrator, assigned resources)
    instead of Name/Created/Status. Counts annotated in one query."""

    model = CostCenter
    template_name = "registry/costcenter_list.html"
    htmx_template_name = "registry/_costcenter_rows.html"
    # LV-280. Los conteos de operadores y aeronaves son anotaciones: sin orden.
    # «code» se reordena por la parte numérica (`code_number`) en `get_queryset`:
    # por texto, «CC110» quedaría antes que «CC2», lo que R3.2 ya evitaba.
    sortable_columns = {"code": "code", "responsible": "responsible"}
    search_fields = ["code", "name", "responsible"]

    def get_queryset(self):
        queryset = self.scope_by_tenant(
            super()
            .get_queryset()
            # LV-58: day_to_day_contact reads responsible_operator per row.
            .select_related("responsible_operator")
            .annotate(
                operator_count=Count(
                    "operators", filter=Q(operators__is_active=True), distinct=True
                ),
                aircraft_count=Count(
                    "aircraft", filter=Q(aircraft__is_active=True), distinct=True
                ),
            )
            # R3.2: `code` is a CharField, so plain alphabetical sorting puts
            # "CC110" before "CC2" -- ordering by length first groups codes
            # with the same digit count together, which sorts a same-prefix
            # numeric series (CC1, CC2, ..., CC99, CC100, CC110, ...)
            # correctly without a DB-specific regex/substring function.
            # R3.3(b): "contract_status" first so closed cost centers group
            # after the active ones instead of interleaving with them --
            # "active" < "closed" alphabetically already gives that order.
            .annotate(code_number=Cast(Substr("code", 3), IntegerField()))
        )
        # LV-280: el orden de omisión sólo entra si nadie pidió otro.
        column, direction = self._requested_sort()
        if column == "code":
            # El mixin ya ordenó por `code` (texto) antes de que existiera la
            # anotación; se rehace acá, por el número.
            prefix = "-" if direction == "desc" else ""
            queryset = queryset.order_by(f"{prefix}code_number", f"{prefix}code", "pk")
        elif not column:
            queryset = queryset.order_by("contract_status", Length("code"), "code")
        return queryset


class AircraftList(RegistryList):
    """LV-4 / LV-29: surface each aircraft's JAC insurance expiry as a column.

    LV-29 made `insurance_expiry` a real field on Aircraft (the user enters it
    from the DGAC/SIGO capture), so this no longer derives the date from an
    is_insurance Document -- the field is the canonical source, and
    `insurance_is_overdue` is a model property. The supporting file may still
    be attached as a document, but the column reads the field.
    """

    model = Aircraft
    template_name = "registry/aircraft_list.html"
    htmx_template_name = "registry/_aircraft_rows.html"
    sortable_columns = {
        "registration": "registration",
        "cost_center": "cost_center__code",
        "status": "status",
        "location": "current_location",
        "insurance": "insurance_expiry",
    }
    # LV-422: también por número de serie y por faena, que es como se las nombra en terreno.
    search_fields = [
        "registration",
        "model",
        "manufacturer",
        "serial_number",
        "cost_center__code",
    ]
    # LV-422: los filtros propios de esta lista (además de `q` y de «activo/archivado»),
    # los mismos tres que varían los atajos y que cuentan como «hay un filtro puesto».
    FILTER_KEYS = ("insurance", "condition", "cost_center")
    INSURANCE_CHOICES = (
        ("lapsed", gettext_lazy("Insurance lapsed")),
        ("soon", gettext_lazy("Insurance due ≤30 days")),
        ("missing", gettext_lazy("Insurance with no date on file")),
        ("attention", gettext_lazy("Insurance needing attention")),
    )
    # «Fuera de servicio» = dañada o en mantenimiento: lo que hoy no puede volar.
    GROUNDED = ("damaged", "maintenance")

    def _filter_params(self):
        """Los filtros pedidos, ya limpios: lo desconocido se ignora (convención del repo)."""
        get = self.request.GET
        return {key: get.get(key, "").strip() for key in self.FILTER_KEYS}

    def condition_choices(self):
        """Los estados de la flota más el atajo «fuera de servicio»."""
        return [
            *Aircraft.STATUS_CHOICES,
            ("grounded", gettext_lazy("Damaged or in maintenance")),
        ]

    def apply_filters(self, queryset, params):
        """LV-422: seguro, estado y faena, combinables (Y). Una clave o valor
        desconocido no filtra ni falla."""
        # LV-242: el criterio del seguro vive en `selectors` para que la lista muestre
        # exactamente los que la tarjeta del panel contó.
        queryset = filter_by_insurance(
            queryset, params.get("insurance"), timezone.localdate()
        )
        condition = params.get("condition")
        if condition == "grounded":
            queryset = queryset.filter(status__in=self.GROUNDED)
        elif condition in {value for value, _label in Aircraft.STATUS_CHOICES}:
            queryset = queryset.filter(status=condition)
        cost_center = params.get("cost_center")
        if cost_center == "none":
            queryset = queryset.filter(cost_center__isnull=True)
        elif cost_center:
            from apps.core.views import lookup_by_pk

            # Un pk malformado o de otra empresa no filtra por nada visible: lista vacía,
            # no un 500 ni una fuga.
            chosen = lookup_by_pk(
                self.scope_by_tenant(CostCenter.objects.all()), cost_center
            )
            queryset = (
                queryset.filter(cost_center=chosen) if chosen else queryset.none()
            )
        return queryset

    def _quick_filters(self):
        """LV-422: los atajos con su conteo, como en el padrón de operadores (LV-413). El
        número es **el de filas que trae el clic**: se cuenta con todos los filtros puestos
        y el del atajo encima. Un atajo activo se apaga con el mismo clic."""
        chips = (
            ("insurance", "lapsed", _("Insurance lapsed")),
            ("insurance", "soon", _("Insurance due ≤30 days")),
            ("condition", "grounded", _("Out of service")),
            ("cost_center", "none", _("No cost center")),
        )
        current = self._filter_params()
        result = []
        for key, value, label in chips:
            params = dict(current, **{key: value})
            query = self.request.GET.copy()
            for drop in ("page", "export"):
                query.pop(drop, None)
            active = current.get(key) == value
            if active:
                query.pop(key, None)
            else:
                query[key] = value
            result.append(
                {
                    "label": label,
                    "count": self.apply_filters(self._base_queryset, params).count(),
                    "active": active,
                    "url": f"?{query.urlencode()}",
                }
            )
        return result

    def _cost_center_options(self):
        """Las faenas que tienen aeronaves visibles: el selector no ofrece nada que la
        lista no pueda mostrar."""
        return (
            self.scope_by_tenant(CostCenter.objects.all())
            .filter(aircraft__isnull=False)
            .distinct()
            .order_by(Length("code"), "code")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self._filter_params()
        context["filters"] = params
        context["insurance_choices"] = self.INSURANCE_CHOICES
        context["condition_choices"] = self.condition_choices()
        context["cost_center_options"] = self._cost_center_options()
        context["quick_filters"] = self._quick_filters()
        context["is_filtered"] = context.get("is_filtered") or any(params.values())
        context["search_placeholder"] = _(
            "Registration, model, serial number or cost center…"
        )
        list_summary(
            context,
            self.request.GET,
            (
                ("q", _("Search"), None),
                ("insurance", _("Insurance"), self.INSURANCE_CHOICES),
                ("condition", _("Status"), self.condition_choices()),
                (
                    "cost_center",
                    _("Cost center"),
                    cost_center_choices(context["cost_center_options"], True),
                ),
                (
                    "is_active",
                    _("Records"),
                    (("active", _("Active")), ("archived", _("Archived"))),
                ),
            ),
            more=("cost_center", "is_active"),
        )
        # LV-423: la consulta de la lista viaja en el enlace a la ficha (`?back=`).
        back = self.request.GET.copy()
        for drop in ("export", "back"):
            back.pop(drop, None)
        context["list_query"] = back.urlencode()
        return context

    def get_queryset(self):
        # R3.2: no Meta.ordering fell back to created_at.
        queryset = self.scope_by_tenant(
            super().get_queryset().select_related("cost_center", "current_site")
        )
        # LV-280: `order_by` encima de lo que dejó `SortableColumnsMixin` lo
        # pisaría, y el clic en el encabezado no haría nada. El orden por defecto
        # sólo entra cuando nadie pidió otro.
        if not self._requested_sort()[0]:
            queryset = queryset.order_by("registration")
        # LV-242: `?insurance=` acota por el estado de la póliza, y es lo que hace
        # que la tarjeta del panel lleve a alguna parte. Decía "1 vencido" y el
        # clic traía las dieciséis aeronaves, así que el número informaba y no
        # servía.
        # LV-422: ahora es uno de tres filtros combinables (`apply_filters`); lo de
        # antes —empresa, búsqueda y estado— queda guardado como la base sobre la que
        # se cuentan los atajos.
        self._base_queryset = queryset
        return self.apply_filters(queryset, self._filter_params())

    def paginate_queryset(self, queryset, page_size):
        paginator, page, object_list, has_other = super().paginate_queryset(
            queryset, page_size
        )
        self._annotate_workshop_hold(object_list)
        return paginator, page, object_list, has_other

    def _annotate_workshop_hold(self, aircraft_list):
        """LV-454: una sola consulta para saber, de las filas de la página que están en
        mantenimiento, cuáles retiene una mantención activa en taller (sin N+1)."""
        in_maintenance = [a for a in aircraft_list if a.is_in_maintenance]
        user = self.request.user
        can_change = user.has_perm("registry.change_aircraft")
        can_open = user.has_perm("maintenance.view_maintenancerecord")
        for aircraft in aircraft_list:
            aircraft.can_return_to_service = False
            aircraft.workshop_hold_url = ""
        if not in_maintenance or not can_change:
            return
            return
        from apps.maintenance.models import MaintenanceRecord

        rows = (
            MaintenanceRecord.objects.filter(
                aircraft__in=in_maintenance,
                is_active=True,
                status__in=MaintenanceRecord.WORKSHOP_STATUSES,
            )
            .order_by("scheduled_date")
            .values_list("aircraft_id", "pk")
        )
        holds = {aircraft_id: pk for aircraft_id, pk in rows}
        for aircraft in in_maintenance:
            hold_pk = holds.get(aircraft.pk)
            aircraft.can_return_to_service = aircraft.is_active and hold_pk is None
            if hold_pk and can_open and aircraft.is_active:
                aircraft.workshop_hold_url = reverse(
                    "maintenance-detail", args=[hold_pk]
                )


class AircraftDetail(RegistryDetail):
    """OPS-6/R5.4: the aircraft fiche as expediente -- documents, movement
    timeline (cost-center reassignments from OPS-1 and location changes from
    OPS-3 both land in ResourceMovementLog, so one query surfaces both
    kinds), maintenance (open and historical) and cumulative flight hours,
    all on the one page instead of scattered across separate lists."""

    model = Aircraft
    template_name = "registry/aircraft_detail.html"

    def get_context_data(self, **kwargs):
        from apps.compliance.attachments import attached_documents_context

        from .selectors import movements_for_resource

        context = super().get_context_data(**kwargs)
        if self.request.user.has_perm("registry.view_resourcemovementlog"):
            context["movements"] = movements_for_resource("aircraft", self.object.pk)
        else:
            context["movements"] = None
        context.update(attached_documents_context(self.request.user, self.object))
        # LV-26: open maintenance for this aircraft, so the detail shows "this
        # M300 is due for / in maintenance" until it is resolved.
        if self.request.user.has_perm("maintenance.view_maintenancerecord"):
            from apps.maintenance.models import MaintenanceRecord

            # R5.1: excludes only the terminal status, not an explicit list of
            # the non-terminal ones -- the workshop chain added 4 more of
            # those (sent/at_workshop/finished/in_transit), and an aircraft
            # away at a workshop is exactly the kind of "open" this section
            # exists to surface.
            context["open_maintenance"] = (
                MaintenanceRecord.objects.filter(
                    aircraft=self.object,
                    is_active=True,
                )
                .exclude(status="completed")
                .order_by("scheduled_date")
            )
            # R5.4: the completed side of the same record set -- open_maintenance
            # above already covers "due for/in maintenance", so this is
            # deliberately just the closed ones, not the full unfiltered set,
            # to avoid showing every open record twice on the same page.
            context["maintenance_history"] = MaintenanceRecord.objects.filter(
                aircraft=self.object, is_active=True, status="completed"
            ).order_by("-completed_date")[:20]
        else:
            context["open_maintenance"] = None
            context["maintenance_history"] = None
        # R5.4/R7.1: cumulative flight time -- FlightRecord.duration is a
        # property (departure/arrival + midnight-crossing), not a DB column,
        # so this sums in Python; fine at one-aircraft scale.
        if self.request.user.has_perm("operations.view_flightrecord"):
            from apps.operations.selectors import (
                format_duration,
                total_flight_duration,
            )

            # LV-457: sin vuelos, «0 h» y no «0min» (se leía como un dato mal formateado).
            total = total_flight_duration(self.object)
            context["total_flight_hours"] = format_duration(total) if total else "0 h"
        else:
            context["total_flight_hours"] = None
        context.update(self._insurance_context())
        context.update(self._model_image_context())
        context["readiness"] = self._readiness_context()
        context.update(self._return_to_service_context())
        return context

    def _return_to_service_context(self):
        """LV-454: «Volver a servicio» sólo para una aeronave activa que está en
        mantenimiento y a quien puede cambiarla; si una mantención en taller la retiene,
        en vez del botón va el enlace a esa mantención."""
        aircraft = self.object
        user = self.request.user
        context = {"return_to_service_url": "", "workshop_hold": None}
        if (
            not aircraft.is_active
            or not aircraft.is_in_maintenance
            or not user.has_perm("registry.change_aircraft")
        ):
            return context
        hold = aircraft.workshop_hold()
        if hold is None:
            context["return_to_service_url"] = reverse(
                "aircraft-return-to-service", args=[aircraft.pk]
            )
        elif user.has_perm("maintenance.view_maintenancerecord"):
            context["workshop_hold"] = hold
        return context

    def _readiness_context(self):
        """LV-423: lo que, según los registros, impide volar con esta aeronave.

        Es la misma regla de «¿Puedo volar?» (`aircraft_check`), sin reimplementarla. No se
        calcula para una aeronave de baja o archivada: no es una condición sobre la que
        alguien pueda actuar.
        """
        from apps.operations.readiness import aircraft_check

        aircraft = self.object
        if not aircraft.is_active or aircraft.status in Aircraft.TERMINAL_STATUSES:
            return None
        return aircraft_check(aircraft, timezone.localdate())

    def _model_image_context(self):
        """LV-399: la foto oficial del modelo, si alguien la cargó; si no, la silueta."""
        from .models import AircraftModelImage

        image = AircraftModelImage.for_aircraft(self.object)
        url = ""
        if image is not None:
            url = "{}?v={}".format(
                reverse("aircraft-model-image", args=[image.pk]),
                int(image.updated_at.timestamp()),
            )
        return {
            "model_image": image,
            "model_image_url": url,
            "model_image_upload_url": (
                reverse("aircraft-model-image-upload", args=[self.object.pk])
                if self.object.is_active
                and self.object.model.strip()
                and self.request.user.has_perm("registry.change_aircraft")
                else ""
            ),
        }

    def _jac_resolution(self):
        """LV-623: la resolución vigente (la que llega más lejos) con lo que autoriza."""
        from django.contrib.contenttypes.models import ContentType

        from .models import JacInsuranceResolution

        if not self.request.user.has_perm("compliance.view_document"):
            return None
        return (
            JacInsuranceResolution.objects.filter(
                is_active=True,
                document__content_type=ContentType.objects.get_for_model(Aircraft),
                document__object_id=self.object.pk,
                document__is_current_version=True,
                document__is_active=True,
            )
            .select_related("document")
            .order_by("-document__expiry_date", "-created_at")
            .first()
        )

    def _insurance_context(self):
        """LV-81: the insurance filing as a stepper plus its trace.

        The history prefetches the actor's groups: the shared traceability
        block prints the user's role from `changed_by_user.groups`, which is one
        query per row without this (the LV-72 note says so, and it applies
        identically here).

        The transition buttons are gated on `change_aircraft`, the same
        permission the transition views themselves require -- offering a button
        that answers 403 is worse than not offering it.
        """
        from .insurance import pending_jac_document

        aircraft = self.object
        actions = []
        if self.request.user.has_perm("registry.change_aircraft"):
            # Only the one step forward from where it stands, so the page cannot
            # be used to jump the flow (the views refuse it anyway, via
            # valid_from_statuses -- this just does not invite it).
            next_step = {
                Aircraft.INSURANCE_STATUS_MISSING: (
                    _("Start the filing"),
                    "aircraft-insurance-pending",
                ),
                Aircraft.INSURANCE_STATUS_PENDING: (
                    _("Filed in SIGO"),
                    "aircraft-insurance-filed",
                ),
                Aircraft.INSURANCE_STATUS_FILED: (
                    _("The JAC authorized it"),
                    "aircraft-insurance-active",
                ),
                # From "active" the only move is a renewal, which starts the
                # cycle again -- the user's "faltante para actualizar".
                Aircraft.INSURANCE_STATUS_ACTIVE: (
                    _("Start a renewal"),
                    "aircraft-insurance-pending",
                ),
            }.get(aircraft.insurance_status)
            if next_step:
                label, route = next_step
                actions.append((label, reverse(route, args=[aircraft.pk])))
        can_upload = aircraft.is_active and self.request.user.has_perms(
            ("registry.view_aircraft", "compliance.add_document")
        )
        return {
            "jac_resolution": self._jac_resolution(),
            "can_apply_jac": aircraft.is_active
            and self.request.user.has_perm("registry.change_aircraft"),
            "jac_pending": (
                pending_jac_document(aircraft)
                if self.request.user.has_perm("compliance.view_document")
                else None
            ),
            "jac_upload_url": (
                f"{reverse('jac-resolution-new')}?aircraft={aircraft.pk}"
                if can_upload
                else ""
            ),
            "insurance_steps": aircraft.insurance_steps(),
            "insurance_history": aircraft.insurance_history.select_related(
                "changed_by_user"
            ).prefetch_related("changed_by_user__groups")[:20],
            "insurance_actions": actions,
        }


class AircraftJacApply(ModelPermissionRequiredMixin, View):
    """LV-628: aplicar al seguro una resolución JAC que quedó pendiente.

    Sólo POST, con `change_aircraft` y `view_document`, acotada a la empresa."""

    model = Aircraft
    permission_action = "change"
    http_method_names = ["post", "options"]

    def get_permission_required(self):
        return (*super().get_permission_required(), "compliance.view_document")

    def post(self, request, pk, document_pk):
        from apps.core.tenancy import scope_queryset_to_tenant

        from .insurance import _current_approvals, apply_jac_document

        aircraft = get_object_or_404(
            scope_queryset_to_tenant(
                Aircraft.objects.all(), request.user, registry_tenant_path(Aircraft)
            ),
            pk=pk,
            is_active=True,
        )
        document = get_object_or_404(_current_approvals(aircraft), pk=document_pk)
        before = aircraft.insurance_expiry
        with transaction.atomic():
            applied = apply_jac_document(aircraft, document, user=request.user)
        set_audit_context(
            request,
            aircraft,
            action="jac_resolution_applied",
            metadata={
                "document_id": str(document.pk),
                "previous_expiry": before.isoformat() if before else "",
                "new_expiry": str(aircraft.insurance_expiry or ""),
            },
        )
        if applied:
            messages.success(request, _("The resolution was applied to the insurance."))
        else:
            messages.info(request, _("The insurance already reflects this resolution."))
        return redirect(aircraft)


class AircraftReturnToService(ModelPermissionRequiredMixin, View):
    """LV-454: «Volver a servicio», el botón que faltaba para una aeronave que quedó
    «En mantenimiento» sin una mantención en taller que la retenga. La regla vive en
    `Aircraft.return_to_service`; esta vista sólo la invoca (POST, `change_aircraft`,
    acotada a la empresa) y deja la huella de auditoría."""

    model = Aircraft
    permission_action = "change"
    http_method_names = ["post", "options"]

    def post(self, request, pk):
        from apps.core.tenancy import scope_queryset_to_tenant
        from apps.core.views import _safe_next

        aircraft = get_object_or_404(
            scope_queryset_to_tenant(
                Aircraft.objects.all(), request.user, registry_tenant_path(Aircraft)
            ),
            pk=pk,
            is_active=True,
        )
        try:
            changed = aircraft.return_to_service(user=request.user)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            if changed:
                set_audit_context(request, aircraft, action="returned_to_service")
                messages.success(
                    request,
                    _("%(aircraft)s is back in service.") % {"aircraft": aircraft},
                )
            else:
                messages.info(
                    request,
                    _("%(aircraft)s is not in maintenance.") % {"aircraft": aircraft},
                )
        return redirect(
            _safe_next(request, fallback=reverse("aircraft-detail", args=[aircraft.pk]))
        )


class AircraftInsuranceTransition(StatusTransitionView):
    """LV-81: advance the insurance filing, never the airframe's condition.

    `status_field` is what keeps those apart: an aircraft's `status` is
    active/damaged/maintenance, and pointing these transitions at it would
    ground an aircraft as a side effect of its policy being authorized.
    """

    model = Aircraft
    status_field = "insurance_status"
    # LV-372 (F-08): la aeronave de otra empresa es 404.
    tenant_scope = "tenant_id"


class AircraftInsurancePending(AircraftInsuranceTransition):
    target_status = Aircraft.INSURANCE_STATUS_PENDING
    # From `active` too: renewing is where this cycle starts again.
    valid_from_statuses = [
        Aircraft.INSURANCE_STATUS_MISSING,
        Aircraft.INSURANCE_STATUS_ACTIVE,
    ]
    success_message = gettext_lazy("Insurance filing started.")


class AircraftInsuranceFiled(AircraftInsuranceTransition):
    target_status = Aircraft.INSURANCE_STATUS_FILED
    valid_from_statuses = [Aircraft.INSURANCE_STATUS_PENDING]
    success_message = gettext_lazy("Recorded as filed in SIGO, awaiting the JAC.")


class AircraftInsuranceActive(AircraftInsuranceTransition):
    """The last step, guarded: found on the screen, not by a test.

    Without the guard the fiche could read "Póliza vigente" and "Sin vigencia de
    póliza en ficha" at once, because the transition writes only the status
    (`update_fields`), so `clean()`'s normalization never runs. Same shape and
    same reason as `RequireDgacPermitPdfMixin` on the permit (LV-51/LV-64/R2.4):
    **this app's status must not outrun the real paperwork.** The person clicking
    this is reading the certificate, which always states the validity period --
    the JAC does not authorize a policy without one.
    """

    target_status = Aircraft.INSURANCE_STATUS_ACTIVE
    valid_from_statuses = [Aircraft.INSURANCE_STATUS_FILED]
    success_message = gettext_lazy("Insurance recorded as authorized.")

    def post(self, request, pk):
        aircraft = self.get_object(pk)
        if aircraft.insurance_expiry is None:
            messages.error(
                request,
                _(
                    "Enter the policy's validity date before recording the "
                    "JAC's authorization."
                ),
            )
            return redirect(aircraft)
        return super().post(request, pk)


class OperatorDetail(RegistryDetail):
    """OPS-6: this operator's own assignment timeline."""

    model = Operator
    template_name = "registry/operator_detail.html"

    def get_context_data(self, **kwargs):
        from apps.compliance.attachments import attached_documents_context

        from .selectors import movements_for_resource

        context = super().get_context_data(**kwargs)
        if self.request.user.has_perm("registry.view_resourcemovementlog"):
            context["movements"] = movements_for_resource("operator", self.object.pk)
        else:
            context["movements"] = None
        # R5.8: the ficha's own Qualifications card, replacing the sidebar's
        # "Habilitaciones" as the place to see this operator's ratings --
        # authorizations (free text, excluded above) said the same thing with
        # no date most of the time.
        context["qualifications"] = (
            self.object.qualifications.filter(is_active=True)
            .select_related("qualification_type")
            .order_by("qualification_type__name")
        )
        context["today"] = timezone.localdate()
        # LV-369: salida de la empresa. La acción exige los dos permisos y el
        # motivo/nota sólo se ven con `change_operator`: la ficha la lee quien
        # tiene `view_operator`, y eso no alcanza para un dato sensible.
        user = self.request.user
        context["departure_url"] = reverse("operator-departure", args=[self.object.pk])
        context["can_depart"] = (
            not self.object.has_left_company
            and user.has_perm("registry.delete_operator")
            and user.has_perm("registry.change_operator")
        )
        context["can_see_departure_detail"] = user.has_perm("registry.change_operator")
        # «Archivar» a secas no decía para qué sirve: ahora que salir de la empresa
        # tiene su acción, archivar queda para lo cargado por error o duplicado.
        context["archive_label"] = _("Archive (error or duplicate)")
        # LV-158: el historial de pruebas de conocimientos, que es donde el
        # usuario pidió que quedara: *"al operador quedar en el historial […] con
        # un aprobado o insuficiente"*. Va en la ficha y no en una pantalla
        # aparte porque la pregunta que responde —"cómo está este profesional"—
        # se hace mirando a la persona, junto a su credencial y sus
        # habilitaciones.
        context["assessments"] = (
            self.object.knowledge_assessments.filter(is_active=True)
            if self.request.user.has_perm("registry.view_knowledgeassessment")
            else None
        )
        # LV-173: los archivados se **ven**, aparte y en gris. Un intento
        # retirado que desaparece de la pantalla es indistinguible de uno
        # borrado para quien mira la ficha, y el punto de archivar en vez de
        # borrar es justamente que quede el rastro. Sólo para quien puede
        # retirarlos: para el resto son ruido sobre una ficha que se lee para
        # saber cómo está la persona hoy.
        context["archived_assessments"] = (
            self.object.knowledge_assessments.filter(is_active=False)
            if self.request.user.has_perm("registry.delete_knowledgeassessment")
            else None
        )
        # B7: la línea de inactividad existe en el contexto sólo con la regla
        # encendida; apagada, la ficha y sus consultas quedan como estaban.
        if settings.INACTIVITY_RULE_ENABLED:
            context["inactivity"] = self.object.inactivity(context["today"])
        context.update(attached_documents_context(self.request.user, self.object))
        return context


class AssignmentList(RegistryList):
    model = Assignment
    template_name = "registry/assignment_list.html"
    htmx_template_name = "registry/_assignment_table_body.html"
    search_fields = [
        "operator__full_name",
        "operator__employee_id",
        "aircraft__registration",
        "aircraft__model",
        "cost_center__code",
    ]
    # Acota por su cuenta (abajo): una asignación heredada sin faena cae al tenant de su operador,
    # y el acotado genérico por faena la dejaría fuera (LV-372).
    tenant_scope = None

    def get_queryset(self):
        from django.db.models import Q
        from apps.core.tenancy import visible_tenant_ids

        queryset = (
            super().get_queryset().select_related("operator", "aircraft", "cost_center")
        )
        # T3.2 Fase 1/2: shared tenant resolution + canonical scope by the cost
        # center's tenant (operator fallback only when the legacy Assignment has
        # no cost center), instead of the OR-any-FK that leaked across tenants.
        tenant_ids = visible_tenant_ids(self.request.user)
        if tenant_ids is not None:
            queryset = queryset.filter(
                Q(cost_center__tenant_id__in=tenant_ids)
                | Q(cost_center__isnull=True, operator__tenant_id__in=tenant_ids)
            )
        status = self.request.GET.get("status")
        if status in {"planned", "confirmed", "completed", "cancelled"}:
            queryset = queryset.filter(status=status)
        if self.request.GET.get("review") == "needs_review":
            queryset = queryset.filter(is_active=True, cost_center__isnull=True)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        queryset = self.get_queryset()
        context["assignment_summary"] = {
            "active": queryset.filter(
                is_active=True, status__in=["planned", "confirmed"]
            ).count(),
            "confirmed": queryset.filter(is_active=True, status="confirmed").count(),
            "review": queryset.filter(is_active=True, cost_center__isnull=True).count(),
        }
        return context


# Derived models reach the tenant through their cost center, so the object-level
# scoping (F-03/F-06) needs the explicit path.
_CC_TENANT_PATH = "cost_center__tenant_id"

AssignmentDetail, AssignmentCreate, AssignmentUpdate = (
    type(
        "AssignmentDetail",
        (RegistryDetail,),
        {"model": Assignment, "tenant_path": _CC_TENANT_PATH},
    ),
    # `UX-22`: la tercera alta repetitiva que nombra el plan, "movimientos".
    # Mover recursos entre faenas se hace por tandas —una faena que arranca se
    # lleva varias asignaciones de una vez— y cada una deja su fila en
    # `ResourceMovementLog`. Las de operador y aeronave no lo llevan porque ya
    # son en lote (`OperatorBulkAssign`): asignan varios en un solo envío, que
    # resuelve lo mismo de otra forma.
    type(
        "AssignmentCreate",
        (SaveAndAddAnotherMixin, RegistryCreate),
        {"model": Assignment, "form_class": AssignmentForm},
    ),
    type(
        "AssignmentUpdate",
        (RegistryUpdate,),
        {
            "model": Assignment,
            "form_class": AssignmentForm,
            "tenant_path": _CC_TENANT_PATH,
        },
    ),
)


class AssignmentListMixin:
    """LV-631: what the two assignment lists share: filters, order and summary."""

    resource_field = ""
    resource_model = None
    LOCATION_FILTER = ""

    def movable_resources(self):
        return self.resource_model.objects.filter(is_active=True)

    def get_queryset(self):
        queryset = super().get_queryset().select_related("cost_center")
        params = self.request.GET
        center = params.get("cost_center")
        if center:
            chosen = lookup_by_pk(CostCenter.objects.all(), center)
            queryset = (
                queryset.filter(cost_center=chosen) if chosen else queryset.none()
            )
        condition = situation_filter(params.get("situation"), timezone.localdate())
        if condition is not None:
            queryset = queryset.filter(condition)
        location = params.get("location")
        if self.LOCATION_FILTER and location in dict(Aircraft.LOCATION_CHOICES):
            queryset = queryset.filter(**{self.LOCATION_FILTER: location})
        if not params.get("sort"):
            # Grouped by cost center, newest first inside each resource.
            queryset = queryset.order_by(
                "cost_center__code", *self.resource_order, "-start_date", "pk"
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        params = self.request.GET
        name = self.model._meta.model_name
        today = timezone.localdate()
        assignments = self.scope_by_tenant(
            self.model.objects.filter(is_active=True), "cost_center__tenant_id"
        )
        current = assignments.filter(situation_filter("current", today))
        counts = dict(
            current.values_list("cost_center_id").annotate(
                total=Count(f"{self.resource_field}_id", distinct=True)
            )
        )
        centers = list(
            CostCenter.objects.filter(
                pk__in=assignments.values("cost_center_id")
            ).order_by("code")
        )
        unassigned = []
        if user.has_perm(f"registry.view_{self.resource_field}"):
            unassigned = list(
                self.scope_by_tenant(self.movable_resources())
                .exclude(pk__in=current.values(f"{self.resource_field}_id"))
                .order_by(*self.unassigned_order)
            )
        can_move = user.has_perm(f"registry.add_{name}") and user.has_perm(
            f"registry.change_{name}"
        )
        context.update(
            faena_counts=[(c, counts[c.pk]) for c in centers if c.pk in counts],
            center_options=centers,
            unassigned=unassigned,
            situation_choices=self.model.SITUATION_CHOICES,
            location_choices=Aircraft.LOCATION_CHOICES,
            selected_center=params.get("cost_center", ""),
            selected_situation=params.get("situation", ""),
            selected_location=params.get("location", ""),
            is_filtered=any(
                params.get(key)
                for key in ("q", "is_active", "cost_center", "situation", "location")
            ),
            can_move=can_move,
            can_change=user.has_perm(f"registry.change_{name}"),
            can_see_details=user.has_perm(f"registry.view_{self.resource_field}"),
            can_locate=user.has_perm("registry.change_aircraft"),
            today=today,
        )
        if can_move:
            context["bulk_move_url"] = reverse(f"{name}-move")
        return context


class OperatorAssignmentList(AssignmentListMixin, RegistryList):
    """OPS-1 / LV-31: an operator anchored to a cost center over a period, with
    its own columns instead of the generic Name/Created/Status table."""

    model = OperatorAssignment
    resource_field = "operator"
    resource_model = Operator
    resource_order = ("operator__full_name",)
    unassigned_order = ("full_name",)
    template_name = "registry/operatorassignment_list.html"
    htmx_template_name = "registry/_operatorassignment_rows.html"
    # LV-280. «Propósito» es una elección con texto libre cuando es «otro»: ordenar
    # por la clave agruparía por código y no por lo que se lee, así que no ordena.
    sortable_columns = {
        "operator": "operator__full_name",
        "cost_center": "cost_center__code",
        "status": "status",
        "since": "start_date",
    }
    search_fields = [
        "operator__full_name",
        "operator__employee_id",
        "cost_center__code",
        "cost_center__name",
    ]

    def movable_resources(self):
        return super().movable_resources().filter(left_company_on__isnull=True)

    def get_queryset(self):
        return super().get_queryset().select_related("operator")


class AircraftAssignmentList(AssignmentListMixin, RegistryList):
    """OPS-1 / LV-31: an aircraft anchored to a cost center over a period, with
    its own columns (mirror of the operator-assignment list)."""

    model = AircraftAssignment
    resource_field = "aircraft"
    resource_model = Aircraft
    resource_order = ("aircraft__registration",)
    unassigned_order = ("registration",)
    LOCATION_FILTER = "aircraft__current_location"
    template_name = "registry/aircraftassignment_list.html"
    htmx_template_name = "registry/_aircraftassignment_rows.html"
    # LV-280: el espejo de la lista de operadores.
    sortable_columns = {
        "aircraft": "aircraft__registration",
        "cost_center": "cost_center__code",
        "status": "status",
        "since": "start_date",
    }
    search_fields = [
        "aircraft__registration",
        "aircraft__model",
        "aircraft__serial_number",
        "cost_center__code",
        "cost_center__name",
    ]

    def movable_resources(self):
        return super().movable_resources().exclude(status="retired")

    def get_queryset(self):
        return (
            super().get_queryset().select_related("aircraft", "aircraft__current_site")
        )


class AssignmentFormPageMixin:
    """LV-631: the two-column page of the assignment forms."""

    template_name = "registry/assignment_form.html"
    htmx_template_name = "registry/assignment_form.html"

    def form_is_long(self, form):
        return True

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["cancel_url"] = reverse(f"{self.model._meta.model_name}-list")
        return context


class AssignmentEditMixin(AssignmentFormPageMixin):
    resource_field = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["submit_label"] = _("Save changes")
        context["summary"] = resource_situation(
            self.resource_field,
            [getattr(self.object, self.resource_field)],
            self.request.user,
        )
        return context


class OperatorAssignmentEdit(AssignmentEditMixin, RegistryUpdate):
    model = OperatorAssignment
    form_class = OperatorAssignmentForm
    tenant_path = "cost_center__tenant_id"
    resource_field = "operator"


class AircraftAssignmentEdit(WorkshopLinkMixin, AssignmentEditMixin, RegistryUpdate):
    model = AircraftAssignment
    form_class = AircraftAssignmentForm
    tenant_path = "cost_center__tenant_id"
    resource_field = "aircraft"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["show_location"] = self.request.user.has_perm("registry.change_aircraft")
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
            apply_location(
                form, self.object.aircraft, self.object.cost_center, self.request.user
            )
        return response


class OperatorBulkAssign(
    AssignmentFormPageMixin, HtmxFormMixin, ModelPermissionRequiredMixin, FormView
):
    """LV-18: assign many operators to one cost center in a single submit.

    Takes over the operator-assignment "+ New" entry point so the common case
    (drop 5-10 operators onto a contract) is one action, not one per operator.
    Editing a single existing assignment still goes through the ModelForm.
    """

    model = OperatorAssignment
    permission_action = "add"
    form_class = OperatorBulkAssignForm
    resources_field = "operators"

    def get_success_url(self):
        return reverse("operatorassignment-list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("Assign operators to a cost center")
        context["submit_label"] = _("Assign")
        return context

    def form_valid(self, form):
        moved = bulk_assign_operators(
            operators=form.cleaned_data["operators"],
            cost_center=form.cleaned_data["cost_center"],
            status=form.cleaned_data["status"],
            purpose=form.cleaned_data["purpose"],
            purpose_detail=form.cleaned_data["purpose_detail"],
            user=self.request.user,
        )
        report_moves(self.request, moved, len(form.cleaned_data[self.resources_field]))
        return super().form_valid(form)


OperatorAssignmentDetail, OperatorAssignmentCreate, OperatorAssignmentUpdate = (
    type(
        "OperatorAssignmentDetail",
        (RegistryDetail,),
        {"model": OperatorAssignment, "tenant_path": _CC_TENANT_PATH},
    ),
    OperatorBulkAssign,
    OperatorAssignmentEdit,
)


class AircraftBulkAssign(
    WorkshopLinkMixin,
    AssignmentFormPageMixin,
    HtmxFormMixin,
    ModelPermissionRequiredMixin,
    FormView,
):
    """R5.6: assign many aircraft to one cost center in a single submit --
    the same pattern as OperatorBulkAssign above (LV-18), which had no
    aircraft equivalent. Takes over the aircraft-assignment "+ New" entry
    point; editing a single existing assignment still goes through the
    ModelForm.
    """

    model = AircraftAssignment
    permission_action = "add"
    form_class = AircraftBulkAssignForm
    resources_field = "aircraft"

    def get_success_url(self):
        return reverse("aircraftassignment-list")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["title"] = _("Assign aircraft to a cost center")
        context["submit_label"] = _("Assign")
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["show_location"] = self.request.user.has_perm("registry.change_aircraft")
        return kwargs

    def form_valid(self, form):
        moved = bulk_assign_aircraft(
            aircraft=form.cleaned_data["aircraft"],
            cost_center=form.cleaned_data["cost_center"],
            status=form.cleaned_data["status"],
            purpose=form.cleaned_data["purpose"],
            purpose_detail=form.cleaned_data["purpose_detail"],
            user=self.request.user,
        )
        for aircraft in form.cleaned_data["aircraft"]:
            aircraft.refresh_from_db()
            apply_location(
                form, aircraft, form.cleaned_data["cost_center"], self.request.user
            )
        report_moves(self.request, moved, len(form.cleaned_data[self.resources_field]))
        return super().form_valid(form)


AircraftAssignmentDetail, AircraftAssignmentCreate, AircraftAssignmentUpdate = (
    type(
        "AircraftAssignmentDetail",
        (RegistryDetail,),
        {"model": AircraftAssignment, "tenant_path": _CC_TENANT_PATH},
    ),
    AircraftBulkAssign,
    AircraftAssignmentEdit,
)


class ResourceMovementLogList(
    CsvExportMixin, SearchMixin, ModelViewPermissionRequiredMixin, ListView
):
    """OPS-1: the read-only movement trail -- never a create/edit surface.

    resource_id is a bare UUID (it can point at an Operator or an Aircraft
    depending on resource_kind), so this resolves a display label per row
    instead of asking the template to know which model to look up. That same
    bare UUID is why this is the one padrón list that cannot use
    TenantScopedQuerysetMixin's plain `tenant_path` (R5.3): there is no ORM
    join from this model to a tenant, so scoping and "search by aircraft
    registration / operator name" are both done here by resolving matching
    resource ids first, then filtering on (resource_kind, resource_id).
    """

    model = ResourceMovementLog
    template_name = "registry/resourcemovementlog_list.html"
    htmx_template_name = "registry/_resourcemovementlog_rows.html"
    context_object_name = "objects"
    paginate_by = 50
    # UX-07. "Recurso" no está: la columna muestra el operador o la aeronave
    # resueltos desde `(resource_kind, resource_id)`, que es una referencia
    # genérica -- ordenar por `resource_id` daría un orden por UUID, o sea
    # aleatorio con aspecto de orden. Y ordenar por `resource_kind` agruparía
    # aeronaves y operadores sin ordenar dentro de cada grupo, que es lo que el
    # selector "Todos los recursos" ya resuelve mejor.
    sortable_columns = {
        "movement": "movement",
        "changed_by": "changed_by_user",
        "created": "created_at",
    }
    search_fields = [
        "detail",
        "from_cost_center__code",
        "from_cost_center__name",
        "to_cost_center__code",
        "to_cost_center__name",
        "changed_by_user__username",
    ]

    def get_queryset(self):
        from apps.core.tenancy import visible_tenant_ids

        # Bypasses SearchMixin.get_queryset() on purpose: it would AND its own
        # search_fields filter with whatever runs here, but resource-label
        # search (below) needs to OR into the same query, not stack on top of
        # it as a second, narrower one.
        queryset = ListView.get_queryset(self).select_related(
            "from_cost_center", "to_cost_center", "changed_by_user"
        )

        kind = self.request.GET.get("resource_kind")
        if kind in {"operator", "aircraft"}:
            queryset = queryset.filter(resource_kind=kind)

        # LV-88: bounded by default. The question this page gets asked is "what
        # moved recently", and answering it with every movement since the
        # beginning of time buries this week's three rows under last year's
        # eighty. The window is a visible selector, never an invisible cap --
        # "Todo" is one click away, and the header says which window is on.
        days = self.selected_days()
        if days:
            queryset = queryset.filter(
                created_at__gte=timezone.now() - timedelta(days=days)
            )

        tenant_ids = visible_tenant_ids(self.request.user)
        if tenant_ids is not None:
            aircraft_ids = Aircraft.objects.filter(
                tenant_id__in=tenant_ids
            ).values_list("pk", flat=True)
            operator_ids = Operator.objects.filter(
                tenant_id__in=tenant_ids
            ).values_list("pk", flat=True)
            queryset = queryset.filter(
                Q(resource_kind="aircraft", resource_id__in=aircraft_ids)
                | Q(resource_kind="operator", resource_id__in=operator_ids)
            )

        query_text = self.request.GET.get("q", "").strip()
        if query_text:
            matching_aircraft_ids = Aircraft.objects.filter(
                registration__icontains=query_text
            ).values_list("pk", flat=True)
            matching_operator_ids = Operator.objects.filter(
                full_name__icontains=query_text
            ).values_list("pk", flat=True)
            field_query = Q()
            for field in self.search_fields:
                field_query |= Q(**{f"{field}__icontains": query_text})
            queryset = queryset.filter(
                field_query
                | Q(resource_kind="aircraft", resource_id__in=matching_aircraft_ids)
                | Q(resource_kind="operator", resource_id__in=matching_operator_ids)
            )

        return queryset

    # LV-88: the windows offered, and the default. 30 days covers "this month's
    # moves" without hiding a fortnight-old one.
    PERIODS = [(7, _("Last 7 days")), (30, _("Last 30 days")), (90, _("Last 90 days"))]
    DEFAULT_DAYS = 30

    def selected_days(self):
        """The window in days, or None for "everything on record"."""
        raw = self.request.GET.get("days")
        if raw == "all":
            return None
        try:
            days = int(raw)
        except (TypeError, ValueError):
            return self.DEFAULT_DAYS
        return (
            days
            if days in {value for value, _label in self.PERIODS}
            else (self.DEFAULT_DAYS)
        )

    def get_context_data(self, **kwargs):
        from .selectors import label_movements

        context = super().get_context_data(**kwargs)
        context["title"] = _("Resource movements")
        context["selected_kind"] = self.request.GET.get("resource_kind", "")
        context["objects"] = label_movements(context["objects"])
        days = self.selected_days()
        context["periods"] = self.PERIODS
        context["selected_days"] = "all" if days is None else days
        # The count of the *filtered* set, not of the page: "23 movements" over
        # a paginated list of 50 has to mean the window, or the number is a
        # statement about pagination rather than about the operation.
        context["movement_count"] = self.get_queryset().count()
        return context

    def render_csv_response(self, queryset):
        # resource_id is a bare UUID that resolves to an Operator or Aircraft
        # depending on resource_kind -- CsvExportMixin's default export only
        # knows real model fields, so this hand-builds rows with the
        # label_movements()-resolved resource_label in place of the UUID,
        # the same way TaskReportCsvView hand-builds rows for computed
        # columns instead of using the generic field list.
        from .selectors import label_movements

        entries = label_movements(queryset)

        def rows():
            yield "\ufeff"
            buffer = _CsvEchoBuffer()
            writer = csv.writer(buffer, lineterminator="\r\n")
            yield writer.writerow(
                [
                    _("Resource kind"),
                    _("Resource"),
                    _("Movement"),
                    _("From"),
                    _("To"),
                    _("Changed by"),
                    _("Created"),
                ]
            )
            for entry in entries:
                yield writer.writerow(
                    [
                        neutralize(entry.get_resource_kind_display()),
                        neutralize(entry.resource_label),
                        neutralize(entry.get_movement_display()),
                        neutralize(entry.from_cost_center),
                        neutralize(entry.to_cost_center),
                        neutralize(entry.changed_by_user),
                        neutralize(entry.created_at),
                    ]
                )

        response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="{self.get_csv_filename()}"'
        )
        return response


(
    _QualificationAutoList,
    QualificationDetail,
    QualificationCreate,
    QualificationUpdate,
) = make_views(Qualification, QualificationForm, "Qualification")
# Qualification reaches the tenant through its operator (F-03/F-06).
QualificationDetail.tenant_path = "operator__tenant_id"
QualificationUpdate.tenant_path = "operator__tenant_id"


class QualificationList(RegistryList):
    """LV-14: operator-centric habilitations list.

    One row per operator (not per qualification, which repeated the operator's
    name across rows), with the operator's qualification types as chips in one
    column. Search/is_active still filter the underlying qualifications; the
    CSV export keeps exporting the individual qualifications (the real data).
    """

    model = Qualification
    template_name = "registry/qualification_list.html"
    htmx_template_name = "registry/_qualification_rows.html"
    search_fields = [
        "operator__full_name",
        "operator__employee_id",
        "qualification_type__name",
    ]

    def _qualifications_queryset(self):
        """The Qualification rows after search/is_active (used for the CSV and
        to derive which operators to show)."""
        return super().get_queryset()

    def get_queryset(self):
        operator_ids = list(
            self._qualifications_queryset()
            .values_list("operator_id", flat=True)
            .distinct()
        )
        return (
            Operator.objects.filter(pk__in=operator_ids)
            .order_by("full_name")
            # LV-57 added a cost-center column to this list; without this the
            # row partial costs one query per operator.
            .select_related("cost_center")
            .prefetch_related(
                Prefetch(
                    "qualifications",
                    queryset=Qualification.objects.filter(is_active=True)
                    .select_related("qualification_type")
                    .order_by("qualification_type__name"),
                    to_attr="active_qualifications",
                )
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["today"] = timezone.localdate()
        return context

    def get(self, request, *args, **kwargs):
        # Export the underlying qualifications (render_csv_response builds its
        # columns from self.model == Qualification), not the grouped operators.
        if request.GET.get("export") == "csv":
            queryset = self._qualifications_queryset().select_related(
                "operator", "qualification_type"
            )
            return self.render_csv_response(queryset)
        return super().get(request, *args, **kwargs)


class BatteryList(RegistryList):
    """R7.2 (ISO 7.1.3): LiPo inventory and cycle count, read-only.

    No create/update/archive views deliberately -- ADR-0002 makes AeroLink the
    master of battery data and the plan item said "diseñar la forma, no llenarla
    a mano". Until `X.4` syncs it this list is empty, which is the honest state:
    a hand-kept cycle count would look like evidence while drifting from the
    aircraft's real number.
    """

    model = Battery
    template_name = "registry/battery_list.html"
    htmx_template_name = "registry/_battery_rows.html"
    search_fields = ["serial_number", "model", "manufacturer", "firmware_version"]
    # UX-07. Ordenar por ciclos y por salud es la razón por la que esta pantalla
    # existe: la pregunta que se le hace es "cuál batería está por salir", y sin
    # orden había que leer las cincuenta filas.
    sortable_columns = {
        "serial": "serial_number",
        "cycles": "cycle_count",
        "health": "health_percent",
        "aircraft": "aircraft__registration",
        "firmware": "firmware_version",
        "status": "status",
        "synced": "synced_at",
    }

    def get_queryset(self):
        return self.scope_by_tenant(super().get_queryset().select_related("aircraft"))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["last_sync"] = self._last_sync()
        return context

    @staticmethod
    def _last_sync():
        """LV-592: la última corrida terminada de `sync_batteries` (las de prueba no cuentan).

        Sólo fecha, fallo y «feed vacío»: el resumen del trabajo es global y puede llevar
        el texto de un error, así que no se muestra.
        """
        run = (
            JobRun.objects.filter(command="sync_batteries")
            .exclude(result=JobRun.RESULT_RUNNING)
            .exclude(summary__startswith="[dry-run]")
            .order_by("-started_at")
            .first()
        )
        if run is None:
            return None
        return {
            "when": run.started_at,
            "failed": run.result == JobRun.RESULT_ERROR,
            "empty_feed": run.summary.startswith("feed: 0,"),
        }


# B4.3: the qualification-type catalog. Config model like compliance's
# DocumentType -- list/create/update only, no detail/archive/restore.
class QualificationTypeList(RegistryList):
    model = QualificationType
    # LV-280: las tres columnas genéricas (Nombre / Creado / Estado).
    sortable_columns = {"name": "name", "created": "created_at", "status": "is_active"}
    search_fields = ["name", "code", "model_keywords"]


class QualificationTypeCreate(RegistryCreate):
    model = QualificationType
    form_class = QualificationTypeForm


class QualificationTypeUpdate(RegistryUpdate):
    model = QualificationType
    form_class = QualificationTypeForm


# LV-372 (F-08): `ImportBatch` no lleva empresa; la de un lote es la de las filas que creó.
IMPORT_ENTITY_MODELS = {
    "registry.costcenter": CostCenter,
    "registry.aircraft": Aircraft,
    "registry.operator": Operator,
}
# Cuántos lotes recientes se miran buscando el primero visible para la persona: tope fijo, para
# que el ofrecimiento de deshacer no recorra el historial entero.
IMPORT_OFFER_LOOKBACK = 25


def import_batch_is_visible(batch, user):
    """El lote es de la empresa de quien mira: **todas** las filas que creó le son visibles.

    Un lote sin filas no se puede atribuir a ninguna empresa; sólo lo ve quien lo hizo (o root).
    """
    from apps.core.tenancy import scope_queryset_to_visible_tenants

    created_ids = batch.created_ids
    if not created_ids:
        return user.is_superuser or batch.actor_id == user.pk
    model = IMPORT_ENTITY_MODELS.get(batch.entity)
    if model is None:
        return False
    created = model.objects.filter(pk__in=created_ids)
    visible = scope_queryset_to_visible_tenants(created, user)
    return not created.exclude(pk__in=visible.values("pk")).exists()


def import_target_tenant(user):
    """`(tenant_id, error)`: la empresa donde se crean las filas importadas.

    Es la **única** empresa que ve quien importa, explícita. Root conserva la empresa por defecto.
    Con varias membresías no se adivina: se rechaza, porque crear en la empresa equivocada es un
    dato de una empresa dentro de la otra.
    """
    from apps.core.tenancy import get_default_tenant, visible_tenant_ids

    tenant_ids = visible_tenant_ids(user)
    if tenant_ids is None:
        return get_default_tenant(), None
    if len(tenant_ids) != 1:
        return None, _(
            "You belong to more than one organization, so the import cannot tell which one "
            "should receive the records. Ask an administrator to import on your behalf."
        )
    return tenant_ids[0], None


def checked_row(model, tenant_id, row):
    """`row` when the model accepts it, or the reasons it does not."""
    try:
        model(tenant_id=getattr(tenant_id, "pk", tenant_id), **row).full_clean()
    except ValidationError as error:
        return "; ".join(
            message if name == NON_FIELD_ERRORS else f"{name}: {message}"
            for name, messages_ in error.message_dict.items()
            for message in messages_
        )
    return row


class CostCenterImportView(ModelPermissionRequiredMixin, View):
    model = CostCenter
    permission_action = "add"
    entity_key = "registry.costcenter"
    entity_context = {}

    def last_applied_batch(self):
        """Most recent applied batch of this entity **visible to the user**, for the revert offer."""
        batches = ImportBatch.objects.filter(
            entity=self.entity_key, status="applied"
        ).order_by("-created_at")[:IMPORT_OFFER_LOOKBACK]
        for batch in batches:
            if import_batch_is_visible(batch, self.request.user):
                return batch
        return None

    def _target_or_error(self, request):
        """`(tenant_id, None)` o `(None, respuesta)` con el error de formulario ya dibujado."""
        tenant_id, error = import_target_tenant(request.user)
        if error is None:
            return tenant_id, None
        return None, render(
            request,
            "registry/costcenter_import.html",
            {"rows": [], "errors": [error], "preview": True, **self.entity_context},
        )

    def _apply_feedback(self, request, created_count):
        # Applying used to redirect with no confirmation, and the revert that
        # exists precisely for this batch was linked nowhere in the UI.
        messages.success(
            request,
            _("%(count)s %(name)s imported. You can undo this from the import page.")
            % {
                "count": created_count,
                "name": self.model._meta.verbose_name_plural,
            },
        )

    def get(self, request):
        if request.GET.get("template") == "1":
            response = HttpResponse(
                "code,name\r\n", content_type="text/csv; charset=utf-8"
            )
            response["Content-Disposition"] = (
                'attachment; filename="cost-centers-template.csv"'
            )
            return response
        return render(
            request,
            "registry/costcenter_import.html",
            {"rows": [], "errors": [], "last_batch": self.last_applied_batch()},
        )

    @staticmethod
    def parse(upload, tenant_id):
        spec = CsvImportSpec(("code", "name"), "code")
        # El código sólo es único dentro de la empresa donde se importa.
        existing = set(
            CostCenter.objects.filter(tenant_id=tenant_id).values_list(
                "code", flat=True
            )
        )
        return spec.parse(
            upload,
            existing,
            lambda raw, _line: (
                checked_row(
                    CostCenter,
                    tenant_id,
                    {"code": raw["code"].strip(), "name": raw["name"].strip()},
                )
                if raw["name"].strip()
                else "code y name son obligatorios."
            ),
        )

    def post(self, request):
        tenant_id, refusal = self._target_or_error(request)
        if refusal is not None:
            return refusal
        rows, errors = self.parse(request.FILES.get("file"), tenant_id)
        if errors or request.POST.get("apply") != "1":
            return render(
                request,
                "registry/costcenter_import.html",
                {"rows": rows, "errors": errors, "preview": True},
            )
        with transaction.atomic():
            batch = ImportBatch.objects.create(
                actor=request.user, entity="registry.costcenter", rows=rows
            )
            created = [
                CostCenter.objects.create(tenant_id=tenant_id, **row) for row in rows
            ]
            batch.created_ids = [str(obj.pk) for obj in created]
            batch.save(update_fields=["created_ids", "updated_at"])
        self._apply_feedback(request, len(created))
        return redirect("costcenter-list")


class CostCenterImportRevertView(ModelPermissionRequiredMixin, View):
    model = ImportBatch
    permission_action = "change"

    def post(self, request, pk):
        with transaction.atomic():
            batch = get_object_or_404(
                ImportBatch.objects.select_for_update(),
                pk=pk,
                entity__in=list(IMPORT_ENTITY_MODELS),
                status="applied",
            )
            # LV-372 (F-08): el lote de otra empresa no existe para quien mira.
            if not import_batch_is_visible(batch, request.user):
                raise Http404
            model = IMPORT_ENTITY_MODELS[batch.entity]
            model.objects.filter(pk__in=batch.created_ids).update(is_active=False)
            # LV-630: the assignments the import opened are archived with them.
            opened = {
                Aircraft: (AircraftAssignment, "aircraft_id__in"),
                Operator: (OperatorAssignment, "operator_id__in"),
            }.get(model)
            if opened:
                assignment_model, lookup = opened
                assignment_model.objects.filter(**{lookup: batch.created_ids}).update(
                    is_active=False, updated_at=timezone.now()
                )
            batch.status = "reverted"
            batch.reverted_at = timezone.now()
            batch.save(update_fields=["status", "reverted_at", "updated_at"])
        # A browser does nothing with a 204, so the form on the import page
        # appeared to have no effect. Non-HTMX callers get a redirect with a
        # message instead.
        if request.headers.get("HX-Request") == "true":
            return HttpResponse(status=204)
        messages.success(
            request,
            _("%(count)s imported records archived.")
            % {"count": len(batch.created_ids)},
        )
        referer = request.META.get("HTTP_REFERER", "")
        if referer and url_has_allowed_host_and_scheme(
            referer,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(referer)
        return redirect("costcenter-list")


def import_centers(tenant_id):
    """`{code: (pk, contract_status)}` of the cost centers an import may name."""
    return {
        code: (pk, contract)
        for code, pk, contract in CostCenter.objects.filter(
            is_active=True, tenant_id=tenant_id
        ).values_list("code", "pk", "contract_status")
    }


def import_center(centers, code):
    """`(pk, None)`, or `(None, error)` for the row."""
    pk, contract = centers.get(code.strip(), (None, None))
    if pk is None:
        return None, "centro de costo inexistente."
    if contract == CostCenter.CONTRACT_CLOSED:
        return None, _("The contract of this cost center is closed.")
    return pk, None


def create_imported(model, tenant_id, row, user):
    """LV-630: an imported record gets its first assignment, not a bare value."""
    values = dict(row)
    center = CostCenter.objects.get(pk=values.pop("cost_center_id"))
    obj = model.objects.create(tenant_id=tenant_id, **values)
    create_initial_assignment(obj, center, user)
    return obj


class AircraftImportView(CostCenterImportView):
    model = Aircraft
    entity_key = "registry.aircraft"
    entity_context = {"entity": "aircraft"}

    def get(self, request):
        if request.GET.get("template") == "1":
            response = HttpResponse(
                "registration,type,model,manufacturer,year,cost_center,status\r\n",
                content_type="text/csv; charset=utf-8",
            )
            response["Content-Disposition"] = (
                'attachment; filename="aircraft-template.csv"'
            )
            return response
        return render(
            request,
            "registry/costcenter_import.html",
            {
                "rows": [],
                "errors": [],
                "entity": "aircraft",
                "last_batch": self.last_applied_batch(),
            },
        )

    @staticmethod
    def parse(upload, tenant_id):
        spec = CsvImportSpec(
            (
                "registration",
                "type",
                "model",
                "manufacturer",
                "year",
                "cost_center",
                "status",
            ),
            "registration",
        )
        # La matrícula es única en toda la base (no por empresa): se mira en todas.
        existing = set(Aircraft.objects.values_list("registration", flat=True))
        centers = import_centers(tenant_id)

        def build(raw, _line):
            center, refusal = import_center(centers, raw["cost_center"])
            if refusal:
                return refusal
            year = raw["year"].strip()
            if year and not year.isdecimal():
                return _("year: enter a whole number.")
            return checked_row(
                Aircraft,
                tenant_id,
                {
                    "registration": raw["registration"].strip(),
                    "type": raw["type"].strip(),
                    "model": raw["model"].strip(),
                    "manufacturer": raw["manufacturer"].strip(),
                    "year": int(year) if year else None,
                    "cost_center_id": str(center),
                    "status": raw["status"].strip() or "active",
                },
            )

        return spec.parse(upload, existing, build)

    def post(self, request):
        tenant_id, refusal = self._target_or_error(request)
        if refusal is not None:
            return refusal
        rows, errors = self.parse(request.FILES.get("file"), tenant_id)
        if errors or request.POST.get("apply") != "1":
            return render(
                request,
                "registry/costcenter_import.html",
                {"rows": rows, "errors": errors, "preview": True, "entity": "aircraft"},
            )
        with transaction.atomic():
            batch = ImportBatch.objects.create(
                actor=request.user, entity="registry.aircraft", rows=rows
            )
            created = [
                create_imported(Aircraft, tenant_id, row, request.user) for row in rows
            ]
            batch.created_ids = [str(obj.pk) for obj in created]
            batch.save(update_fields=["created_ids", "updated_at"])
        self._apply_feedback(request, len(created))
        return redirect("aircraft-list")


class OperatorImportView(CostCenterImportView):
    model = Operator
    entity_key = "registry.operator"
    entity_context = {"entity": "operator"}

    def get(self, request):
        if request.GET.get("template") == "1":
            response = HttpResponse(
                "employee_id,full_name,email,phone,cost_center\r\n",
                content_type="text/csv; charset=utf-8",
            )
            response["Content-Disposition"] = (
                'attachment; filename="operators-template.csv"'
            )
            return response
        return render(
            request,
            "registry/costcenter_import.html",
            {
                "rows": [],
                "errors": [],
                "entity": "operator",
                "last_batch": self.last_applied_batch(),
            },
        )

    @staticmethod
    def parse(upload, tenant_id):
        spec = CsvImportSpec(
            ("employee_id", "full_name", "email", "phone", "cost_center"), "employee_id"
        )
        # `employee_id` es único por empresa (`registry_operator_tenant_employee_uniq`).
        existing = set(
            Operator.objects.filter(tenant_id=tenant_id).values_list(
                "employee_id", flat=True
            )
        )
        centers = import_centers(tenant_id)

        def build(raw, _line):
            if not raw["full_name"].strip():
                return "full_name es obligatorio."
            center, refusal = import_center(centers, raw["cost_center"])
            if refusal:
                return refusal
            return checked_row(
                Operator,
                tenant_id,
                {
                    "employee_id": raw["employee_id"].strip(),
                    "full_name": raw["full_name"].strip(),
                    "email": raw["email"].strip(),
                    "phone": raw["phone"].strip(),
                    "cost_center_id": str(center),
                },
            )

        return spec.parse(upload, existing, build)

    def post(self, request):
        tenant_id, refusal = self._target_or_error(request)
        if refusal is not None:
            return refusal
        rows, errors = self.parse(request.FILES.get("file"), tenant_id)
        if errors or request.POST.get("apply") != "1":
            return render(
                request,
                "registry/costcenter_import.html",
                {"rows": rows, "errors": errors, "preview": True, "entity": "operator"},
            )
        with transaction.atomic():
            batch = ImportBatch.objects.create(
                actor=request.user, entity="registry.operator", rows=rows
            )
            created = [
                create_imported(Operator, tenant_id, row, request.user) for row in rows
            ]
            batch.created_ids = [str(obj.pk) for obj in created]
            batch.save(update_fields=["created_ids", "updated_at"])
        self._apply_feedback(request, len(created))
        return redirect("operator-list")
