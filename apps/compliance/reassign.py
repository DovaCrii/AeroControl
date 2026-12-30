"""LV-666: mover un documento a la ficha de una aeronave.

Se mueve **la misma fila** (mismo archivo, misma historia) y queda auditado de dónde
salió y adónde llegó. Si el archivo es la Resolución de la JAC, no se mueve sin
pasar por la misma revisión que la carga (`apps.registry.jac_views`).
"""

from contextlib import suppress

from django import forms
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import pgettext_lazy
from django.views import View

from apps.core.audit import add_audit_sibling, set_audit_context
from apps.core.tenancy import scope_queryset_to_tenant
from apps.core.views import ModelPermissionRequiredMixin

from .models import Document, MissionReview
from .storage import DocumentStorageError, get_document_storage

CHANGE_PERMISSIONS = ("compliance.change_document", "registry.view_aircraft")


def blocking_reason(document):
    """Por qué este documento no se puede mover, o `None` si se puede."""
    from apps.geo.models import GeoPlan
    from apps.maintenance.models import WorkshopIntake
    from apps.operations.models import FlightLogAnalysis

    subject = (document.content_type.app_label, document.content_type.model)
    if not document.is_current_version:
        return _("Only the current version of a document can be moved.")
    if (
        document.doc_type.is_operational_record
        or MissionReview.objects.filter(document=document).exists()
    ):
        return _("An operational record or a mission review cannot be moved.")
    if (
        subject == ("maintenance", "maintenancerecord")
        or WorkshopIntake.objects.filter(
            Q(quote_document=document) | Q(source_document=document)
        ).exists()
    ):
        return _("Maintenance uses this document, so it cannot be moved.")
    if (
        subject == ("geo", "geoplan")
        or GeoPlan.objects.filter(source_document=document).exists()
    ):
        return _("A geospatial plan uses this document, so it cannot be moved.")
    if FlightLogAnalysis.objects.filter(document=document).exists():
        return _("A flight analysis uses this document, so it cannot be moved.")
    return None


class AssignAircraftForm(forms.Form):
    aircraft = forms.ModelChoiceField(
        queryset=None, label=pgettext_lazy("workshop intake", "Aircraft")
    )

    def __init__(self, *args, document, user, **kwargs):
        from apps.registry.models import Aircraft

        super().__init__(*args, **kwargs)
        fleet = scope_queryset_to_tenant(
            Aircraft.objects.filter(is_active=True, tenant_id=document.tenant_id), user
        )
        if document.content_type == ContentType.objects.get_for_model(Aircraft):
            fleet = fleet.exclude(pk=document.object_id)
        self.fields["aircraft"].queryset = fleet.order_by("registration")
        self.fields["aircraft"].label_from_instance = lambda obj: obj.selector_label


def _resolution_bytes(document):
    """Los bytes del archivo si es una resolución JAC en PDF; si no, `None`."""
    from apps.registry.insurance import JAC_APPROVAL_CODE
    from apps.registry.jac_reader import recognize_pdf

    from .models import DocumentType

    if not document.file_path.lower().endswith(".pdf"):
        return None
    if not DocumentType.objects.filter(code=JAC_APPROVAL_CODE).exists():
        return None
    try:
        stream = get_document_storage().open(document.file_path)
    except (DocumentStorageError, OSError):
        return None
    try:
        data = stream.read()
    finally:
        with suppress(Exception):
            stream.close()
    if document.doc_type.code == JAC_APPROVAL_CODE or recognize_pdf(data)[1]:
        return data
    return None


class DocumentAssignAircraft(ModelPermissionRequiredMixin, View):
    model = Document
    permission_action = "change"

    def get_permission_required(self):
        return CHANGE_PERMISSIONS

    def _document(self, pk):
        return get_object_or_404(
            scope_queryset_to_tenant(Document.objects.all(), self.request.user),
            pk=pk,
            is_active=True,
        )

    def _page(self, document, form):
        return render(
            self.request,
            "compliance/document_assign_aircraft.html",
            {
                "title": _("Assign to an aircraft"),
                "document": document,
                "form": form,
            },
        )

    def _refuse(self, document, reason):
        messages.error(self.request, reason)
        return redirect("document-detail", pk=document.pk)

    def get(self, request, pk):
        document = self._document(pk)
        reason = blocking_reason(document)
        if reason:
            return self._refuse(document, reason)
        return self._page(
            document, AssignAircraftForm(document=document, user=request.user)
        )

    def post(self, request, pk):
        document = self._document(pk)
        reason = blocking_reason(document)
        if reason:
            return self._refuse(document, reason)
        form = AssignAircraftForm(request.POST, document=document, user=request.user)
        if not form.is_valid():
            return self._page(document, form)
        aircraft = form.cleaned_data["aircraft"]
        data = _resolution_bytes(document)
        if data is not None:
            from apps.registry.jac_views import stash

            stash(
                request,
                SimpleUploadedFile("resolution.pdf", data),
                aircraft=aircraft,
                extra={"d": document.pk},
            )
            return redirect("jac-resolution-review")
        if not self._move(document, aircraft):
            return self._refuse(document, _("That document can no longer be moved."))
        messages.success(
            request,
            _("Document moved to aircraft %(registration)s.")
            % {"registration": aircraft.registration},
        )
        return redirect("document-detail", pk=document.pk)

    def _move(self, document, aircraft):
        from apps.registry.models import Aircraft, JacInsuranceHold

        with transaction.atomic():
            row = Document.objects.select_for_update().get(pk=document.pk)
            if not row.is_active or blocking_reason(row):
                return False
            origin = row.content_object
            previous = {
                "type": row.content_type.model,
                "id": str(row.object_id),
            }
            if not self.request.user.has_perm("registry.change_aircraft"):
                # LV-628: una confirmación dada en otra ficha no vale para ésta.
                JacInsuranceHold.objects.filter(document=row).update(
                    confirmed_at=None, confirmed_by=None
                )
            row.content_type = ContentType.objects.get_for_model(Aircraft)
            row.object_id = aircraft.pk
            row.save(update_fields=["content_type", "object_id", "updated_at"])
        set_audit_context(
            self.request,
            row,
            action="document_reassigned",
            metadata={
                "from": previous,
                "to": {"type": "aircraft", "id": str(aircraft.pk)},
            },
        )
        add_audit_sibling(self.request, origin, action="document_moved_out")
        add_audit_sibling(self.request, aircraft, action="document_moved_in")
        return True
