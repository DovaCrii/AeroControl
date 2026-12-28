"""LV-622: cargar la Resolución Exenta de la JAC, revisar lo leído y confirmar.

Mismo patrón que el ingreso a taller (`maintenance.intake_views`):

1. **Subir** (desde la ficha de la aeronave, sin aeronave, o desde la carga de
   documentos con ese tipo): se valida y se guarda en una ruta **provisional**, con un
   token firmado en la sesión. No se crea ninguna fila.
2. **Revisar**: el servidor relee el archivo guardado y prellena el formulario.
3. **Confirmar**: relee, valida, y recién entonces crea el documento, su
   `JacInsuranceResolution` y mueve el seguro de la aeronave (`insurance.py`, por la
   señal de `Document`). Las alertas se cierran por el mecanismo existente.

Nada de la lectura viaja por el cliente.
"""

import hashlib
from contextlib import suppress
from datetime import date
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.contrib.contenttypes.models import ContentType
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, pgettext_lazy
from django.views import View

from apps.compliance.forms import issue_date_is_required, upload_errors
from apps.compliance.models import Document, DocumentType
from apps.compliance.storage import DocumentStorageError, get_document_storage
from apps.compliance.upload_context import resolve_doc_type
from apps.core.audit import add_audit_sibling, set_audit_context
from apps.core.intake_pending import PENDING_ROOT, purge_stale_pending_safely
from apps.core.tenancy import scope_queryset_to_tenant
from apps.core.views import ModelPermissionRequiredMixin

from .insurance import JAC_APPROVAL_CODE
from .jac_reader import registry_digits, resolution_from_pdf
from .models import Aircraft, JacInsuranceResolution, normalize_serial

SALT = "registry.jac-resolution.v1"
MAX_AGE = 3600  # una hora, como el ingreso a taller
# Bajo la raíz que ya purga `purge_intake_pending`.
PENDING_PREFIX = f"{PENDING_ROOT}/jac-"
SESSION_KEY = "jac_resolution_token"
# Cargar el papel. Mover el seguro pide además `registry.change_aircraft`, y esa regla
# vive en la señal de `insurance.py`, no acá.
PERMISSIONS = ("registry.view_aircraft", "compliance.add_document")


class JacTokenError(Exception):
    """Token alterado, vencido, de otra persona, o el archivo provisional cambió."""


def field_labels():
    # Un literal por etiqueta: `_(variable)` no lo extrae `makemessages`.
    return {
        "resolution_number": _("Resolution number"),
        "signed_date": _("Resolution date"),
        "valid_from": _("Coverage starts"),
        "valid_until": _("Coverage ends"),
        "certificate_number": _("Certificate number"),
        "policy_number": _("Policy number"),
        "insurer": _("Insurer"),
        "dgac_registry": _("DGAC registry number"),
        "activity": _("Authorized activity"),
        "authorized_zones": _("Authorized flight zones"),
        "third_party_cover": _("Third-party liability insurance"),
    }


def _date_field(label, required=False):
    return forms.DateField(
        label=label,
        required=required,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )


def _text_field(label, length):
    return forms.CharField(label=label, max_length=length, required=False)


class AircraftChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.selector_label


def paper_mismatches(proposal, aircraft, *, typed_registry=""):
    """Qué identificadores del papel contradicen a la aeronave: registro, serie, matrícula."""
    found = []
    registry = registry_digits(
        getattr(proposal, "dgac_registry", None) or typed_registry
    )
    if registry and registry != registry_digits(aircraft.registration):
        found.append("registry")
    serial = normalize_serial(getattr(proposal, "serial_number", None))
    if serial and aircraft.serial_number and serial != aircraft.serial_number:
        found.append("serial")
    registration = registry_digits(getattr(proposal, "registration", None))
    if registration and registration != registry_digits(aircraft.registration):
        found.append("registration")
    return found


class JacResolutionForm(forms.Form):
    aircraft = AircraftChoiceField(
        queryset=Aircraft.objects.none(),
        label=pgettext_lazy("workshop intake", "Aircraft"),
    )
    confirm_mismatch = forms.BooleanField(
        required=False,
        label=gettext_lazy(
            "I checked the paper: link it to this aircraft even though its "
            "identifiers differ."
        ),
    )
    resolution_number = _text_field(gettext_lazy("Resolution number"), 30)
    issue_date = _date_field(gettext_lazy("Resolution date"))
    valid_from = _date_field(gettext_lazy("Coverage starts"))
    expiry_date = _date_field(gettext_lazy("Coverage ends"), required=True)
    certificate_number = _text_field(gettext_lazy("Certificate number"), 50)
    policy_number = _text_field(gettext_lazy("Policy number"), 50)
    insurer = _text_field(gettext_lazy("Insurer"), 150)
    dgac_registry = _text_field(gettext_lazy("DGAC registry number"), 30)
    activity = _text_field(gettext_lazy("Authorized activity"), 150)
    authorized_zones = _text_field(gettext_lazy("Authorized flight zones"), 300)
    third_party_cover = forms.ChoiceField(
        label=gettext_lazy("Third-party liability insurance"),
        required=False,
        choices=[
            ("", "—"),
            ("yes", gettext_lazy("Yes")),
            ("no", gettext_lazy("No")),
        ],
    )
    notes = forms.CharField(
        label=gettext_lazy("Notes"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    replace_previous = forms.BooleanField(
        required=False,
        label=gettext_lazy(
            "Mark this aircraft's earlier JAC resolutions as replaced by this one"
        ),
    )

    def __init__(
        self, *args, user, doc_type, proposal=None, can_replace=False, **kwargs
    ):
        super().__init__(*args, **kwargs)
        self.proposal = proposal
        self.fields["aircraft"].queryset = scope_queryset_to_tenant(
            Aircraft.objects.filter(is_active=True), user
        ).order_by("registration")
        self.fields["issue_date"].required = issue_date_is_required(doc_type)
        if not can_replace:
            del self.fields["replace_previous"]

    def clean(self):
        cleaned = super().clean()
        aircraft = cleaned.get("aircraft")
        # Lo leído del PDF manda sobre lo escrito: borrar la casilla no salta el cotejo.
        if (
            aircraft
            and paper_mismatches(
                self.proposal, aircraft, typed_registry=cleaned.get("dgac_registry")
            )
            and not cleaned.get("confirm_mismatch")
        ):
            self.add_error(
                "confirm_mismatch",
                _("Confirm the link or choose the aircraft the resolution names."),
            )
        issued, start, end = (
            cleaned.get(name) for name in ("issue_date", "valid_from", "expiry_date")
        )
        if end and issued and end < issued:
            self.add_error(
                "expiry_date", _("The expiry date cannot be before the issue date.")
            )
        elif end and start and end < start:
            self.add_error(
                "expiry_date", _("The coverage cannot end before it starts.")
            )
        return cleaned


# --- Archivo provisional y token -------------------------------------------------


def stash(request, uploaded, *, aircraft=None, typed=None):
    """Guarda el PDF en la ruta provisional y deja su token en la sesión."""
    purge_stale_pending_safely()
    digest = hashlib.sha256()
    for chunk in uploaded.chunks():
        digest.update(chunk)
    uploaded.seek(0)
    path = f"{PENDING_PREFIX}{uuid4().hex}.pdf"
    get_document_storage().save(path, uploaded)
    request.session[SESSION_KEY] = signing.dumps(
        {
            "p": path,
            "h": digest.hexdigest(),
            "u": str(request.user.pk),
            "a": str(aircraft.pk) if aircraft else "",
            "t": {key: value for key, value in (typed or {}).items() if value},
        },
        salt=SALT,
    )


def _read_token(token, user):
    try:
        payload = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except signing.BadSignature as exc:
        raise JacTokenError from exc
    if payload.get("u") != str(user.pk) or not str(payload.get("p", "")).startswith(
        PENDING_PREFIX
    ):
        raise JacTokenError
    return payload


def _load_pending(token, user):
    """`(payload, bytes, propuesta)`: todo sale del archivo guardado."""
    payload = _read_token(token or "", user)
    try:
        stream = get_document_storage().open(payload["p"])
    except (DocumentStorageError, OSError) as exc:
        raise JacTokenError from exc
    try:
        data = stream.read()
    finally:
        with suppress(Exception):
            stream.close()
    if hashlib.sha256(data).hexdigest() != payload["h"]:
        raise JacTokenError
    return payload, data, resolution_from_pdf(data)


def _discard(path):
    with suppress(DocumentStorageError, OSError):
        get_document_storage().delete(path)


def _scoped_aircraft(user, raw):
    if not raw:
        return None
    try:
        return (
            scope_queryset_to_tenant(Aircraft.objects.filter(is_active=True), user)
            .filter(pk=raw)
            .first()
        )
    except (ValueError, ValidationError):
        return None


def propose_aircraft(user, proposal):
    """La única aeronave de la empresa que el papel nombra (serie o registro), o `None`."""
    serial = normalize_serial(getattr(proposal, "serial_number", None))
    wanted = registry_digits(getattr(proposal, "dgac_registry", None))
    if not serial and not wanted:
        return None
    fleet = scope_queryset_to_tenant(Aircraft.objects.filter(is_active=True), user)
    matches = [
        aircraft
        for aircraft in fleet
        if (serial and aircraft.serial_number == serial)
        or (not serial and registry_digits(aircraft.registration) == wanted)
    ]
    return matches[0] if len(matches) == 1 else None


def intake_from_document_form(request):
    """LV-622: la carga de documentos con este tipo pasa a la lectura y confirmación.

    Devuelve `None` cuando no corresponde (otro tipo, no es PDF, otro sujeto, sin
    permiso o archivo rechazado) y la carga sigue como siempre.
    """
    uploaded = request.FILES.get("file")
    doc_type = resolve_doc_type(request.POST.get("doc_type"))
    if (
        uploaded is None
        or doc_type is None
        or doc_type.code != JAC_APPROVAL_CODE
        or not uploaded.name.lower().endswith(".pdf")
        or not request.user.has_perms(PERMISSIONS)
    ):
        return None
    entity_type = request.POST.get("entity_type")
    aircraft_type = ContentType.objects.get_for_model(Aircraft)
    if entity_type and entity_type != str(aircraft_type.pk):
        return None
    object_id = request.POST.get("object_id")
    aircraft = _scoped_aircraft(request.user, object_id)
    if (object_id and aircraft is None) or upload_errors(uploaded):
        return None
    stash(
        request,
        uploaded,
        aircraft=aircraft,
        typed={
            name: request.POST.get(name, "")
            for name in ("issue_date", "expiry_date", "notes")
        },
    )
    url = reverse("jac-resolution-review")
    if request.headers.get("HX-Request") == "true":
        response = HttpResponse(status=204)
        response["HX-Redirect"] = url
        return response
    return redirect(url)


# --- Vistas ----------------------------------------------------------------------


class JacPermissionMixin(ModelPermissionRequiredMixin):
    """Ver la flota y cargar documentos."""

    model = Aircraft
    permission_action = "view"

    def get_permission_required(self):
        return PERMISSIONS


class JacResolutionUpload(JacPermissionMixin, View):
    """Paso 1: subir el PDF, desde la ficha (`?aircraft=`) o sin aeronave."""

    def _aircraft(self, raw):
        if not raw:
            return None
        aircraft = _scoped_aircraft(self.request.user, raw)
        if aircraft is None:
            raise Http404
        return aircraft

    def _page(self, aircraft, errors=()):
        return render(
            self.request,
            "registry/jac_resolution_upload.html",
            {
                "title": _("Upload JAC insurance resolution"),
                "aircraft": aircraft,
                "errors": list(errors),
                "cancel_url": _back_url(aircraft),
            },
        )

    def get(self, request):
        return self._page(self._aircraft(request.GET.get("aircraft")))

    def post(self, request):
        aircraft = self._aircraft(request.POST.get("aircraft"))
        uploaded = request.FILES.get("file")
        if uploaded is None:
            return self._page(aircraft, [_("Choose the file to upload.")])
        if not uploaded.name.lower().endswith(".pdf"):
            return self._page(aircraft, [_("Upload the resolution as a PDF.")])
        problems = upload_errors(uploaded)
        if problems:
            return self._page(aircraft, problems)
        stash(request, uploaded, aircraft=aircraft)
        return redirect("jac-resolution-review")


def _back_url(aircraft):
    if aircraft is None:
        return reverse("aircraft-list")
    return f"{reverse('aircraft-detail', args=[aircraft.pk])}#section-insurance"


def _expired(request):
    messages.error(
        request, _("The review expired or is no longer valid. Upload the file again.")
    )
    return redirect("jac-resolution-new")


def _doc_type():
    return DocumentType.objects.filter(code=JAC_APPROVAL_CODE).first()


def _not_configured(request):
    messages.error(request, _("The JAC resolution document type is not configured."))
    return redirect("aircraft-list")


def _initial(payload, proposal, aircraft):
    """Lo escrito en la carga manda sobre lo leído, como en LV-297."""
    initial = {"aircraft": aircraft, "replace_previous": True}
    if proposal is not None:
        for name in (
            "resolution_number",
            "valid_from",
            "certificate_number",
            "policy_number",
            "insurer",
            "dgac_registry",
            "activity",
            "authorized_zones",
        ):
            initial[name] = getattr(proposal, name)
        initial["issue_date"] = proposal.signed_date
        initial["expiry_date"] = proposal.valid_until
        initial["third_party_cover"] = {True: "yes", False: "no"}.get(
            proposal.third_party_cover, ""
        )
    for name, value in payload.get("t", {}).items():
        if name == "notes":
            initial[name] = value
        else:
            with suppress(ValueError):
                initial[name] = date.fromisoformat(value)
    return initial


def _render_review(request, token, form, proposal, aircraft):
    read_registry = getattr(proposal, "dgac_registry", None)
    if not read_registry:
        registry_state = "unread"
    elif aircraft is None:
        registry_state = "none"
    elif registry_digits(read_registry) == registry_digits(aircraft.registration):
        registry_state = "match"
    else:
        registry_state = "mismatch"
    labels = field_labels()
    other = paper_mismatches(proposal, aircraft) if aircraft else []
    return render(
        request,
        "registry/jac_resolution_review.html",
        {
            "serial_mismatch": "serial" in other,
            "registration_mismatch": "registration" in other,
            "has_mismatch": bool(other),
            "can_change_aircraft": request.user.has_perm("registry.change_aircraft"),
            "title": _("Review the JAC resolution"),
            "form": form,
            "token": token,
            "readable": proposal is not None,
            "missing": [labels[name] for name in proposal.missing()]
            if proposal
            else [],
            "signed_date": getattr(proposal, "signed_date", None),
            "registry": read_registry,
            "registry_state": registry_state,
            "aircraft": aircraft,
        },
    )


def _can_replace(user):
    return user.has_perms(("compliance.change_document", "registry.change_aircraft"))


class JacResolutionReview(JacPermissionMixin, View):
    """Paso 2: lo leído del archivo provisional, en un formulario editable."""

    def get(self, request):
        token = request.session.get(SESSION_KEY)
        try:
            payload, _data, proposal = _load_pending(token, request.user)
        except JacTokenError:
            return _expired(request)
        doc_type = _doc_type()
        if doc_type is None:
            return _not_configured(request)
        aircraft = _scoped_aircraft(request.user, payload["a"]) or propose_aircraft(
            request.user, proposal
        )
        form = JacResolutionForm(
            initial=_initial(payload, proposal, aircraft),
            user=request.user,
            doc_type=doc_type,
            can_replace=_can_replace(request.user),
        )
        return _render_review(request, token, form, proposal, aircraft)


class JacResolutionConfirm(JacPermissionMixin, View):
    """Paso 3: recién aquí se guarda algo."""

    http_method_names = ["post", "options"]

    def post(self, request):
        token = request.POST.get("token")
        try:
            payload, data, proposal = _load_pending(token, request.user)
        except JacTokenError:
            return _expired(request)
        doc_type = _doc_type()
        if doc_type is None:
            return _not_configured(request)
        form = JacResolutionForm(
            request.POST,
            user=request.user,
            doc_type=doc_type,
            proposal=proposal,
            can_replace=_can_replace(request.user),
        )
        if not form.is_valid():
            return _render_review(
                request, token, form, proposal, form.cleaned_data.get("aircraft")
            )
        aircraft, replaced, duplicate = self._save(
            request, form, proposal, payload, data, doc_type
        )
        request.session.pop(SESSION_KEY, None)
        self._report(request, aircraft, form, replaced, duplicate)
        return redirect(_back_url(aircraft))

    @staticmethod
    def _save(request, form, proposal, payload, data, doc_type):
        from apps.compliance.views import save_uploaded_file, uploaded_file_cleanup

        values = form.cleaned_data
        aircraft = values["aircraft"]
        content_type = ContentType.objects.get_for_model(Aircraft)
        duplicate = (
            Document.objects.filter(
                tenant_id=aircraft.tenant_id,
                content_sha256=payload["h"],
                is_active=True,
            )
            .order_by("created_at")
            .first()
        )
        title = " · ".join(
            part
            for part in (
                str(doc_type),
                values["resolution_number"],
                aircraft.registration,
            )
            if part
        )
        with uploaded_file_cleanup() as stored, transaction.atomic():
            previous = []
            if values.get("replace_previous"):
                previous = list(
                    Document.objects.select_for_update().filter(
                        content_type=content_type,
                        object_id=aircraft.pk,
                        doc_type=doc_type,
                        is_current_version=True,
                        is_active=True,
                        expiry_date__lte=values["expiry_date"],
                    )
                )
            document = Document(
                tenant_id=aircraft.tenant_id,
                content_type=content_type,
                object_id=aircraft.pk,
                doc_type=doc_type,
                title=title[:200],
                issue_date=values["issue_date"],
                expiry_date=values["expiry_date"],
                notes=values["notes"],
                content_sha256=payload["h"],
            )
            document.full_clean(exclude=["file_path"])
            document.save()
            stored["path"] = save_uploaded_file(
                document,
                SimpleUploadedFile(
                    "resolution.pdf", data, content_type="application/pdf"
                ),
                reuse_of=duplicate,
            )
            signed = getattr(proposal, "signed_date", None)
            resolution = JacInsuranceResolution(
                document=document,
                date_from_signature=bool(signed) and values["issue_date"] == signed,
                third_party_cover={"yes": True, "no": False}.get(
                    values["third_party_cover"]
                ),
                **{
                    name: values[name]
                    for name in (
                        "resolution_number",
                        "valid_from",
                        "certificate_number",
                        "policy_number",
                        "insurer",
                        "dgac_registry",
                        "activity",
                        "authorized_zones",
                    )
                },
            )
            resolution.full_clean()
            resolution.save()
            for old in previous:
                old.is_current_version = False
                old.save(update_fields=["is_current_version", "updated_at"])
                old.resolve_related_alerts()
            transaction.on_commit(lambda: _discard(payload["p"]))

        read = {
            "resolution_number": values["resolution_number"],
            "signed_date": values["issue_date"],
            "valid_from": values["valid_from"],
            "valid_until": values["expiry_date"],
            "certificate_number": values["certificate_number"],
            "policy_number": values["policy_number"],
            "insurer": values["insurer"],
            "dgac_registry": values["dgac_registry"],
            "activity": values["activity"],
            "authorized_zones": values["authorized_zones"],
            "third_party_cover": {"yes": True, "no": False}.get(
                values["third_party_cover"]
            ),
        }
        from_pdf = sorted(
            name
            for name, value in read.items()
            if proposal is not None
            and getattr(proposal, name) is not None
            and getattr(proposal, name) == value
        )
        set_audit_context(
            request,
            aircraft,
            action="jac_resolution_confirmed",
            metadata={
                "document": str(document.pk),
                "fields_from_pdf": from_pdf,
                "fields_typed": sorted(
                    name
                    for name, value in read.items()
                    if value not in (None, "") and name not in from_pdf
                ),
                "registry_mismatch_confirmed": bool(values["confirm_mismatch"]),
                "insurance_may_change": request.user.has_perm(
                    "registry.change_aircraft"
                ),
                "replaced_documents": [str(old.pk) for old in previous],
            },
        )
        add_audit_sibling(request, document, action="uploaded")
        for old in previous:
            add_audit_sibling(request, old, action="document_replaced")
        aircraft.refresh_from_db()
        return aircraft, previous, duplicate

    @staticmethod
    def _report(request, aircraft, form, replaced, duplicate):
        declared = form.cleaned_data["expiry_date"]
        if not request.user.has_perm("registry.change_aircraft"):
            messages.warning(
                request,
                _(
                    "Resolution saved. The insurance on the aircraft file was not "
                    "changed: that needs permission to edit aircraft."
                ),
            )
        elif aircraft.insurance_expiry == declared:
            messages.success(
                request,
                _("Resolution saved. Insurance on file is valid until %(date)s.")
                % {"date": declared.strftime("%d-%m-%Y")},
            )
        else:
            messages.success(
                request,
                _(
                    "Resolution saved. The file already had a later validity "
                    "(%(date)s), so it was not moved back."
                )
                % {"date": aircraft.insurance_expiry.strftime("%d-%m-%Y")},
            )
        if declared < timezone.localdate():
            messages.warning(request, _("This resolution has already lapsed."))
        if replaced:
            messages.info(request, _("Earlier resolutions were marked as replaced."))
        if duplicate is not None:
            messages.warning(
                request,
                _(
                    "This file is byte-for-byte the same as %(title)s, already on "
                    "file. It was uploaded anyway: if it is the same paper covering "
                    "both records, that is expected."
                )
                % {"title": duplicate.title},
            )


class JacResolutionCancel(JacPermissionMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request):
        try:
            payload = _read_token(request.POST.get("token", ""), request.user)
        except JacTokenError:
            return redirect("aircraft-list")
        _discard(payload["p"])
        request.session.pop(SESSION_KEY, None)
        return redirect(_back_url(_scoped_aircraft(request.user, payload["a"])))
