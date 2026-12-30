"""LV-622: cargar la Resolución Exenta de la JAC, revisar lo leído y confirmar.

Mismo patrón que el ingreso a taller (`maintenance.intake_views`):

1. **Subir** (desde la ficha de la aeronave, sin aeronave, o desde cualquier carga
   de documentos cuando el PDF es la resolución, LV-665; también al mover o
   reemplazar un documento, LV-666): se valida y se guarda en una ruta **provisional**, con un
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
from django.db.models import Q
from django.forms.models import ModelChoiceIterator
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, pgettext_lazy
from django.views import View

from apps.compliance.forms import issue_date_is_required, upload_errors
from apps.compliance.models import Document, DocumentType
from apps.compliance.storage import DocumentStorageError, get_document_storage
from apps.compliance.upload_context import resolve_doc_type
from apps.core.audit import add_audit_sibling, set_audit_context
from apps.core.intake_pending import PENDING_ROOT, purge_stale_pending_safely
from apps.core.tenancy import scope_queryset_to_tenant, tenant_id_of
from apps.core.views import ModelPermissionRequiredMixin

from .insurance import JAC_APPROVAL_CODE
from .jac_reader import recognize_pdf, registry_digits, resolution_from_pdf
from .models import (
    Aircraft,
    CostCenter,
    JacInsuranceHold,
    JacInsuranceResolution,
    normalize_serial,
)

SALT = "registry.jac-resolution.v1"
MAX_AGE = 3600  # una hora, como el ingreso a taller
# Bajo la raíz que ya purga `purge_intake_pending`.
PENDING_PREFIX = f"{PENDING_ROOT}/jac-"
SESSION_KEY = "jac_resolution_token"
# Cargar el papel. Mover el seguro pide además `registry.change_aircraft`, y esa regla
# vive en la señal de `insurance.py`, no acá.
PERMISSIONS = ("registry.view_aircraft", "compliance.add_document")
# LV-666: mover o reemplazar modifica un documento que ya existe.
CHANGE_PERMISSIONS = ("registry.view_aircraft", "compliance.change_document")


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


class AircraftChoiceIterator(ModelChoiceIterator):
    """LV-665: los drones de la faena desde la que se cargó, primero; sin quitar otros."""

    def __iter__(self):
        centre = self.field.cost_center
        if centre is None:
            yield from super().__iter__()
            return
        if self.field.empty_label is not None:
            yield ("", self.field.empty_label)
        own, others = [], []
        for aircraft in self.queryset:
            group = own if aircraft.cost_center_id == centre.pk else others
            group.append(self.choice(aircraft))
        if own:
            yield (_("Aircraft of %(code)s") % {"code": centre.code}, own)
        if others:
            yield (_("Other aircraft"), others)


class AircraftChoiceField(forms.ModelChoiceField):
    iterator = AircraftChoiceIterator
    cost_center = None

    def label_from_instance(self, obj):
        return obj.selector_label


def paper_mismatches(proposal, aircraft, *, typed_registry=""):
    """Qué identificadores del papel contradicen a la aeronave: registro, serie, matrícula."""
    found = []
    named = getattr(proposal, "dgac_registries", ()) or (typed_registry,)
    registries = {registry_digits(value) for value in named} - {""}
    if registries and registry_digits(aircraft.registration) not in registries:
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
        self,
        *args,
        user,
        doc_type,
        proposal=None,
        can_replace=False,
        cost_center=None,
        limit=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.proposal = proposal
        fleet = scope_queryset_to_tenant(Aircraft.objects.filter(is_active=True), user)
        if limit is not None:
            fleet = fleet.filter(limit)
        self.fields["aircraft"].cost_center = cost_center
        self.fields["aircraft"].queryset = fleet.order_by("registration")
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


def stash(request, uploaded, *, aircraft=None, typed=None, extra=None):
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
            **{key: str(value) for key, value in (extra or {}).items() if value},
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
    """La única aeronave de la empresa que el papel nombra (serie o registro), o `None`.

    LV-665: si la serie no calza con ninguna, se prueba el registro. Un papel que
    nombra varios registros no propone ninguna.
    """
    if len(getattr(proposal, "dgac_registries", ())) > 1:
        return None
    serial = normalize_serial(getattr(proposal, "serial_number", None))
    wanted = registry_digits(getattr(proposal, "dgac_registry", None))
    if not serial and not wanted:
        return None
    fleet = list(
        scope_queryset_to_tenant(Aircraft.objects.filter(is_active=True), user)
    )
    matches = [a for a in fleet if serial and a.serial_number == serial]
    if not matches and wanted:
        matches = [a for a in fleet if registry_digits(a.registration) == wanted]
    return matches[0] if len(matches) == 1 else None


def _scoped_cost_center(user, raw):
    if not raw:
        return None
    try:
        return (
            scope_queryset_to_tenant(CostCenter.objects.filter(is_active=True), user)
            .filter(pk=raw)
            .first()
        )
    except (ValueError, ValidationError):
        return None


def _is_pdf(uploaded):
    return uploaded is not None and uploaded.name.lower().endswith(".pdf")


def looks_like_resolution(uploaded):
    """LV-665: reconocimiento fuerte de un PDF **ya validado**; siempre lo rebobina."""
    if not _is_pdf(uploaded):
        return False
    try:
        uploaded.seek(0)
        data = uploaded.read()
    finally:
        uploaded.seek(0)
    return recognize_pdf(data)[1]


def _intake_subject(request):
    """`(aeronave, faena)` del registro elegido, o `None` si no admite la lectura."""
    entity_type = request.POST.get("entity_type") or ""
    object_id = request.POST.get("object_id") or ""
    aircraft_type = str(ContentType.objects.get_for_model(Aircraft).pk)
    if entity_type in ("", aircraft_type):
        aircraft = _scoped_aircraft(request.user, object_id)
        return None if object_id and aircraft is None else (aircraft, None)
    if entity_type == str(ContentType.objects.get_for_model(CostCenter).pk):
        centre = _scoped_cost_center(request.user, object_id)
        return None if object_id and centre is None else (None, centre)
    return None


def _typed(request, prefilled=None):
    typed = {
        name: request.POST.get(name, "")
        for name in ("issue_date", "expiry_date", "notes")
    }
    # Lo que la pantalla precargó desde el permiso no lo escribió la persona.
    for name, value in (prefilled or {}).items():
        if value and typed.get(name) == str(value):
            typed[name] = ""
    return typed


def _to_review(request):
    url = reverse("jac-resolution-review")
    if request.headers.get("HX-Request") == "true":
        response = HttpResponse(status=204)
        response["HX-Redirect"] = url
        return response
    return redirect(url)


def intake_from_document_form(request, *, uploaded=None, prefilled=None):
    """LV-622/LV-665: una carga de documentos que es la resolución pasa a la lectura.

    Entra con el tipo de la JAC elegido, o con cualquier otro (o ninguno) si el PDF
    se reconoce con fuerza. Devuelve `None` cuando no corresponde y la carga sigue
    como siempre; si el PDF se reconoció y falta permiso, lo anota en
    `request.jac_unread` para avisar después de guardar.
    """
    uploaded = uploaded or request.FILES.get("file")
    if request.POST.get("skip_recognition") == "1" or not _is_pdf(uploaded):
        return None
    if _doc_type() is None:
        return None
    chosen = resolve_doc_type(request.POST.get("doc_type"))
    picked = chosen is not None and chosen.code == JAC_APPROVAL_CODE
    subject = _intake_subject(request)
    if subject is None or upload_errors(uploaded):
        return None
    strong = looks_like_resolution(uploaded)
    if not (picked or strong):
        return None
    if not request.user.has_perms(PERMISSIONS):
        request.jac_unread = strong
        return None
    aircraft, centre = subject
    stash(
        request,
        uploaded,
        aircraft=aircraft,
        typed=_typed(request, prefilled),
        extra={
            "c": centre.pk if centre else "",
            "k": chosen.code if chosen else "",
        },
    )
    return _to_review(request)


def intake_from_replace(request, document):
    """LV-666: la versión nueva de una resolución se lee; no hereda las fechas.

    Con las dos fechas escritas a mano la carga sigue como siempre.
    """
    uploaded = request.FILES.get("file")
    chosen = resolve_doc_type(request.POST.get("doc_type"))
    if (
        not _is_pdf(uploaded)
        or document.doc_type.code != JAC_APPROVAL_CODE
        or chosen is None
        or chosen.code != JAC_APPROVAL_CODE
        or (request.POST.get("issue_date") and request.POST.get("expiry_date"))
        or document.content_type != ContentType.objects.get_for_model(Aircraft)
        or not request.user.has_perms(CHANGE_PERMISSIONS)
    ):
        return None
    aircraft = _scoped_aircraft(request.user, document.object_id)
    if aircraft is None or upload_errors(uploaded):
        return None
    stash(
        request,
        uploaded,
        aircraft=aircraft,
        typed=_typed(request),
        extra={"r": document.pk},
    )
    return _to_review(request)


# --- Vistas ----------------------------------------------------------------------


class JacPermissionMixin(ModelPermissionRequiredMixin):
    """Ver la flota y cargar documentos."""

    model = Aircraft
    permission_action = "view"

    def get_permission_required(self):
        return PERMISSIONS


class JacFlowMixin(JacPermissionMixin):
    """Revisar, confirmar y cancelar: el permiso depende de qué hace el token.

    Mover o reemplazar (LV-666) modifica un documento; el resto lo crea.
    """

    def get_permission_required(self):
        if self.request.method == "POST":
            token = self.request.POST.get("token", "")
        else:
            token = self.request.session.get(SESSION_KEY, "")
        try:
            payload = signing.loads(token, salt=SALT)
        except signing.BadSignature:
            payload = {}
        if payload.get("d") or payload.get("r"):
            return CHANGE_PERMISSIONS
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
    if not request.user.has_perm("compliance.add_document"):
        return redirect("company-documents")
    return redirect("jac-resolution-new")


def _doc_type():
    return DocumentType.objects.filter(code=JAC_APPROVAL_CODE).first()


def _not_configured(request):
    messages.error(request, _("The JAC resolution document type is not configured."))
    return redirect("aircraft-list")


def _existing_document(request, payload):
    """El documento que se mueve o reemplaza, vuelto a acotar; `None` si es una carga.

    Levanta `JacTokenError` si dejó de ser movible o reemplazable entretanto.
    """
    pk = payload.get("d") or payload.get("r")
    if not pk:
        return None
    document = (
        scope_queryset_to_tenant(Document.objects.all(), request.user)
        .filter(pk=pk, is_active=True, is_current_version=True)
        .first()
    )
    if document is None:
        raise JacTokenError
    if payload.get("d"):
        from apps.compliance.reassign import blocking_reason

        if blocking_reason(document):
            raise JacTokenError
    return document


def _form_scope(request, payload, document):
    """Los argumentos del formulario que dependen de desde dónde se llegó."""
    scope = {"cost_center": _scoped_cost_center(request.user, payload.get("c"))}
    if payload.get("d"):
        limit = Q(tenant_id=document.tenant_id)
        if document.content_type == ContentType.objects.get_for_model(Aircraft):
            limit &= ~Q(pk=document.object_id)
        scope["limit"] = limit
    elif payload.get("r"):
        scope["limit"] = Q(pk=document.object_id)
    return scope


RESOLUTION_FIELDS = (
    "resolution_number",
    "valid_from",
    "certificate_number",
    "policy_number",
    "insurer",
    "dgac_registry",
    "activity",
    "authorized_zones",
)


def _initial(payload, proposal, aircraft, document=None):
    """Lo escrito en la carga manda sobre lo leído, como en LV-297."""
    initial = {"aircraft": aircraft, "replace_previous": True}
    if proposal is not None:
        for name in RESOLUTION_FIELDS:
            initial[name] = getattr(proposal, name)
        initial["issue_date"] = proposal.signed_date
        initial["expiry_date"] = proposal.valid_until
        initial["third_party_cover"] = {True: "yes", False: "no"}.get(
            proposal.third_party_cover, ""
        )
    if payload.get("d"):
        initial["notes"] = document.notes
        # Lo ya confirmado llena lo que la relectura no trae.
        saved = JacInsuranceResolution.objects.filter(document=document).first()
        if saved is not None:
            for name in RESOLUTION_FIELDS:
                initial[name] = initial.get(name) or getattr(saved, name)
    for name, value in payload.get("t", {}).items():
        if name == "notes":
            initial[name] = value
        else:
            with suppress(ValueError):
                initial[name] = date.fromisoformat(value)
    return initial


def _render_review(request, token, form, proposal, aircraft, payload):
    read_registry = getattr(proposal, "dgac_registry", None)
    registries = getattr(proposal, "dgac_registries", ())
    if len(registries) > 1:
        registry_state = "several"
    elif not read_registry:
        registry_state = "unread"
    elif aircraft is None:
        registry_state = "none"
    elif registry_digits(read_registry) == registry_digits(aircraft.registration):
        registry_state = "match"
    else:
        registry_state = "mismatch"
    labels = field_labels()
    other = paper_mismatches(proposal, aircraft) if aircraft else []
    centre = _scoped_cost_center(request.user, payload.get("c"))
    chosen = resolve_doc_type(payload.get("k"))
    if chosen is not None and chosen.code == JAC_APPROVAL_CODE:
        chosen = None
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
            "registries": ", ".join(registries),
            "registry_state": registry_state,
            "aircraft": aircraft,
            "cost_center": centre,
            "other_cost_center": bool(
                centre and aircraft and aircraft.cost_center_id != centre.pk
            ),
            "chosen_type": chosen,
            "can_keep": bool(chosen or centre),
            "moving": bool(payload.get("d")),
        },
    )


def _can_replace(user):
    return user.has_perms(("compliance.change_document", "registry.change_aircraft"))


class JacResolutionReview(JacFlowMixin, View):
    """Paso 2: lo leído del archivo provisional, en un formulario editable."""

    def get(self, request):
        token = request.session.get(SESSION_KEY)
        try:
            payload, _data, proposal = _load_pending(token, request.user)
            document = _existing_document(request, payload)
        except JacTokenError:
            return _expired(request)
        doc_type = _doc_type()
        if doc_type is None:
            return _not_configured(request)
        aircraft = _scoped_aircraft(request.user, payload["a"]) or propose_aircraft(
            request.user, proposal
        )
        form = JacResolutionForm(
            initial=_initial(payload, proposal, aircraft, document),
            user=request.user,
            doc_type=doc_type,
            can_replace=_can_replace(request.user),
            **_form_scope(request, payload, document),
        )
        return _render_review(request, token, form, proposal, aircraft, payload)


class JacResolutionConfirm(JacFlowMixin, View):
    """Paso 3: recién aquí se guarda algo."""

    http_method_names = ["post", "options"]

    def post(self, request):
        token = request.POST.get("token")
        try:
            payload, data, proposal = _load_pending(token, request.user)
            existing = _existing_document(request, payload)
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
            **_form_scope(request, payload, existing),
        )
        if not form.is_valid():
            return _render_review(
                request,
                token,
                form,
                proposal,
                form.cleaned_data.get("aircraft"),
                payload,
            )
        try:
            document, aircraft, replaced, duplicate = self._save(
                request, form, proposal, payload, data, doc_type
            )
        except JacTokenError:
            return _expired(request)
        request.session.pop(SESSION_KEY, None)
        self._report(request, aircraft, form, replaced, duplicate)
        centre = _scoped_cost_center(request.user, payload.get("c"))
        if centre and aircraft.cost_center_id != centre.pk:
            messages.warning(
                request,
                _("The aircraft chosen does not belong to cost center %(code)s.")
                % {"code": centre.code},
            )
        if payload.get("r"):
            return redirect("document-detail", pk=document.pk)
        return redirect(_back_url(aircraft))

    @staticmethod
    def _save(request, form, proposal, payload, data, doc_type):
        from apps.compliance.views import save_uploaded_file, uploaded_file_cleanup

        values = form.cleaned_data
        aircraft = values["aircraft"]
        content_type = ContentType.objects.get_for_model(Aircraft)
        moving, replacing = payload.get("d"), payload.get("r")
        duplicate = (
            Document.objects.filter(
                tenant_id=aircraft.tenant_id,
                content_sha256=payload["h"],
                is_active=True,
            )
            .exclude(pk=moving or replacing)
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
        origin = None
        with uploaded_file_cleanup() as stored, transaction.atomic():
            old_version = None
            if moving or replacing:
                old_version = (
                    Document.objects.select_for_update()
                    .filter(
                        pk=moving or replacing,
                        is_active=True,
                        is_current_version=True,
                    )
                    .first()
                )
                if old_version is None:
                    raise JacTokenError
            previous = []
            if values.get("replace_previous"):
                previous = list(
                    Document.objects.select_for_update()
                    .filter(
                        content_type=content_type,
                        object_id=aircraft.pk,
                        doc_type=doc_type,
                        is_current_version=True,
                        is_active=True,
                        expiry_date__lte=values["expiry_date"],
                    )
                    .exclude(pk=moving or replacing)
                )
            if moving:
                # LV-666: la misma fila cambia de dueño; el archivo no se toca.
                document = old_version
                origin = document.content_object
                if not request.user.has_perm("registry.change_aircraft"):
                    JacInsuranceHold.objects.filter(document=document).update(
                        confirmed_at=None, confirmed_by=None
                    )
            else:
                document = Document(
                    tenant_id=tenant_id_of(aircraft),
                    title=title[:200],
                    content_sha256=payload["h"],
                )
            document.content_type = content_type
            document.object_id = aircraft.pk
            document.doc_type = doc_type
            document.issue_date = values["issue_date"]
            document.expiry_date = values["expiry_date"]
            document.notes = values["notes"]
            if replacing:
                Document.objects.filter(pk=old_version.pk).update(
                    is_current_version=False, updated_at=timezone.now()
                )
                old_version.is_current_version = False
                document._supersedes = old_version
            document.full_clean(exclude=["file_path"])
            document.save()
            if not moving:
                stored["path"] = save_uploaded_file(
                    document,
                    SimpleUploadedFile(
                        "resolution.pdf", data, content_type="application/pdf"
                    ),
                    reuse_of=duplicate,
                )
            signed = getattr(proposal, "signed_date", None)
            resolution = JacInsuranceResolution.objects.filter(
                document=document
            ).first() or JacInsuranceResolution(document=document)
            resolution.date_from_signature = (
                bool(signed) and values["issue_date"] == signed
            )
            resolution.third_party_cover = {"yes": True, "no": False}.get(
                values["third_party_cover"]
            )
            for name in RESOLUTION_FIELDS:
                setattr(resolution, name, values[name])
            resolution.full_clean()
            resolution.save()
            superseded = _("Replaced by a newer version (automatic closure)")
            if replacing:
                old_version.resolve_related_alerts(reason=superseded, source=document)
            for old in previous:
                old.is_current_version = False
                old.save(update_fields=["is_current_version", "updated_at"])
                old.resolve_related_alerts(reason=superseded, source=document)
            transaction.on_commit(lambda: _discard(payload["p"]))

        read = {
            "signed_date": values["issue_date"],
            "valid_until": values["expiry_date"],
            "third_party_cover": {"yes": True, "no": False}.get(
                values["third_party_cover"]
            ),
            **{name: values[name] for name in RESOLUTION_FIELDS},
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
                **({"moved_from": str(origin.pk) if origin else ""} if moving else {}),
                **({"replaced_document_id": str(replacing)} if replacing else {}),
            },
        )
        if moving:
            if isinstance(origin, Aircraft):
                messages.warning(
                    request,
                    _(
                        "The insurance date of aircraft %(registration)s was not "
                        "changed: check its file."
                    )
                    % {"registration": origin.registration},
                )
            add_audit_sibling(request, document, action="document_reassigned")
            add_audit_sibling(request, origin, action="document_moved_out")
        else:
            add_audit_sibling(
                request,
                document,
                action="document_replaced" if replacing else "uploaded",
            )
        for old in previous:
            add_audit_sibling(request, old, action="document_replaced")
        aircraft.refresh_from_db()
        return document, aircraft, previous, duplicate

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


def _keep_url(payload):
    """LV-665: volver a la carga con lo que se había elegido, sin reconocimiento."""
    query = {"skip_recognition": "1"}
    model, pk = (CostCenter, payload.get("c")) if payload.get("c") else (Aircraft, "")
    pk = pk or payload.get("a")
    if pk:
        query["entity_type"] = ContentType.objects.get_for_model(model).pk
        query["object_id"] = pk
    if payload.get("k"):
        query["doc_type"] = payload["k"]
    return f"{reverse('document-create')}?{urlencode(query)}"


class JacResolutionCancel(JacFlowMixin, View):
    http_method_names = ["post", "options"]

    def post(self, request):
        try:
            payload = _read_token(request.POST.get("token", ""), request.user)
        except JacTokenError:
            return redirect("aircraft-list")
        _discard(payload["p"])
        request.session.pop(SESSION_KEY, None)
        if payload.get("d") or payload.get("r"):
            return redirect("document-detail", pk=payload.get("d") or payload["r"])
        if request.POST.get("keep"):
            return redirect(_keep_url(payload))
        centre = _scoped_cost_center(request.user, payload.get("c"))
        aircraft = _scoped_aircraft(request.user, payload["a"])
        if aircraft is None and centre is not None:
            return redirect(
                f"{reverse('costcenter-detail', args=[centre.pk])}#tab-documents"
            )
        return redirect(_back_url(aircraft))
