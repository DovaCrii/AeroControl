"""LV-631: move, release and locate equipment and people from the assignment screens.

Every action revalidates on the server which records it may touch: the ids in the
URL or the form are filtered by the user's tenants and by what can still be moved.
"""

import uuid

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import FormView

from apps.core.audit import set_audit_context
from apps.core.tenancy import scope_queryset_to_tenant
from apps.core.views import ModelPermissionRequiredMixin, TenantScopedChoicesMixin

from .forms import (
    AircraftLocationForm,
    AircraftMoveForm,
    OperatorMoveForm,
    apply_location,
)
from .models import Aircraft, AircraftAssignment, Operator, OperatorAssignment
from .selectors import resource_situation
from .services import move_resources, release_assignment


def _uuids(values):
    found = []
    for value in values:
        try:
            found.append(uuid.UUID(str(value)))
        except ValueError:
            continue
    return found


def safe_next(request, fallback):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return target
    return fallback


def report_moves(request, moved, chosen):
    """Say how many moved: the rest were already in that cost center."""
    messages.success(
        request,
        _("Moved: %(moved)d. Already in that cost center: %(kept)d.")
        % {"moved": moved, "kept": chosen - moved},
    )


class WorkshopLinkMixin:
    """Let the workshop-hold error link to the record, for who may see it."""

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.can_see_maintenance = self.request.user.has_perm(
            "maintenance.view_maintenancerecord"
        )
        return form


class MoveView(
    WorkshopLinkMixin, TenantScopedChoicesMixin, ModelPermissionRequiredMixin, FormView
):
    """Move one or several resources to another cost center.

    Ending the current assignment changes it and the new one adds a row, so it
    takes both permissions.
    """

    template_name = "registry/assignment_form.html"
    model = None
    resource_model = None
    resource_field = ""

    def get_permission_required(self):
        name = self.model._meta.model_name
        return (f"registry.add_{name}", f"registry.change_{name}")

    def movable(self):
        return self.resource_model.objects.filter(is_active=True)

    def get_resources(self):
        if not hasattr(self, "_resources"):
            if self.request.method == "POST":
                wanted = _uuids(self.request.POST.getlist("resource"))
            else:
                wanted = _uuids(self.request.GET.getlist("resource"))
                rows = scope_queryset_to_tenant(
                    self.model.objects.all(),
                    self.request.user,
                    "cost_center__tenant_id",
                ).filter(pk__in=_uuids(self.request.GET.getlist("ids")))
                wanted += list(rows.values_list(f"{self.resource_field}_id", flat=True))
            self._resources = list(
                scope_queryset_to_tenant(self.movable(), self.request.user)
                .filter(pk__in=wanted)
                .select_related("cost_center")
            )
            if not self._resources:
                raise Http404
        return self._resources

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["resources"] = self.get_resources()
        return kwargs

    def list_url(self):
        return reverse(f"{self.model._meta.model_name}-list")

    def get_success_url(self):
        return safe_next(self.request, self.list_url())

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        resources = self.get_resources()
        context.update(
            title=self.title,
            submit_label=_("Move"),
            resources=resources,
            summary=resource_situation(
                self.resource_field, resources, self.request.user
            ),
            next=safe_next(self.request, ""),
            cancel_url=self.get_success_url(),
        )
        return context

    def form_valid(self, form):
        data = form.cleaned_data
        resources = self.get_resources()
        with transaction.atomic():
            moved = move_resources(
                model=self.model,
                resource_field=self.resource_field,
                resources=resources,
                cost_center=data["cost_center"],
                date=data["date"],
                reason=data["reason"],
                user=self.request.user,
            )
            for resource in resources:
                apply_location(form, resource, data["cost_center"], self.request.user)
        set_audit_context(
            self.request,
            resources[0],
            action="moved",
            metadata={"moved": moved, "selected": len(resources)},
        )
        report_moves(self.request, moved, len(resources))
        return redirect(self.get_success_url())


class AircraftMove(MoveView):
    model = AircraftAssignment
    resource_model = Aircraft
    resource_field = "aircraft"
    form_class = AircraftMoveForm
    title = _("Move aircraft")

    def movable(self):
        return super().movable().exclude(status="retired")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["show_location"] = self.request.user.has_perm("registry.change_aircraft")
        return kwargs


class OperatorMove(MoveView):
    model = OperatorAssignment
    resource_model = Operator
    resource_field = "operator"
    form_class = OperatorMoveForm
    title = _("Move operators")

    def movable(self):
        return super().movable().filter(left_company_on__isnull=True)


class ReleaseView(ModelPermissionRequiredMixin, View):
    """End an open assignment today, leaving the resource without cost center."""

    permission_action = "change"
    model = None

    def post(self, request, pk):
        today = timezone.localdate()
        assignment = get_object_or_404(
            scope_queryset_to_tenant(
                self.model.objects.filter(
                    Q(end_date__isnull=True) | Q(end_date__gte=today),
                    is_active=True,
                    status__in=self.model.ACTIVE_STATUSES,
                ),
                request.user,
                "cost_center__tenant_id",
            ),
            pk=pk,
        )
        release_assignment(assignment, user=request.user)
        set_audit_context(request, assignment, action="released")
        messages.success(request, _("The assignment was released."))
        return redirect(
            safe_next(request, reverse(f"{self.model._meta.model_name}-list"))
        )


class AircraftAssignmentRelease(ReleaseView):
    model = AircraftAssignment


class OperatorAssignmentRelease(ReleaseView):
    model = OperatorAssignment


class AircraftLocationUpdate(
    WorkshopLinkMixin, TenantScopedChoicesMixin, ModelPermissionRequiredMixin, FormView
):
    """Say where the equipment is without changing its cost center."""

    model = Aircraft
    permission_action = "change"
    template_name = "registry/assignment_form.html"
    form_class = AircraftLocationForm

    def get_aircraft(self):
        if not hasattr(self, "_aircraft"):
            self._aircraft = get_object_or_404(
                scope_queryset_to_tenant(
                    Aircraft.objects.filter(is_active=True), self.request.user
                ),
                pk=self.kwargs["pk"],
            )
        return self._aircraft

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["aircraft"] = self.get_aircraft()
        return kwargs

    def get_success_url(self):
        return safe_next(
            self.request, reverse("aircraft-detail", args=[self.get_aircraft().pk])
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        aircraft = self.get_aircraft()
        context.update(
            title=_("Update location"),
            submit_label=_("Update location"),
            summary=resource_situation("aircraft", [aircraft], self.request.user),
            next=safe_next(self.request, ""),
            cancel_url=self.get_success_url(),
        )
        return context

    def form_valid(self, form):
        aircraft = self.get_aircraft()
        if apply_location(form, aircraft, None, self.request.user):
            set_audit_context(self.request, aircraft, action="location_changed")
            messages.success(self.request, _("Location updated."))
        else:
            messages.info(self.request, _("The location was already that one."))
        return redirect(self.get_success_url())
