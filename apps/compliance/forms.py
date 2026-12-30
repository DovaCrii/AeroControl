import hashlib
import re
from pathlib import Path
from uuid import UUID

from django import forms
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db.models import Case, IntegerField, Q, Value, When
from django.forms.models import ModelChoiceIterator
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.core.forms import AeroModelForm
from apps.core.tenancy import tenant_id_of
from .models import (
    Alert,
    AlertRule,
    Deliverable,
    Document,
    DocumentType,
    NonConformity,
)
from .security import scan_uploaded_file
from .upload_context import suggested_codes_for
from .watchables import (
    WATCHABLE_MODELS,
    entity_type_choices,
    field_choices_for,
    resolve_model,
    watchable_fields,
)

DOCUMENTABLE_MODELS = {
    ("registry", "aircraft"),
    ("registry", "operator"),
    ("registry", "qualification"),
    ("registry", "costcenter"),
    ("operations", "flightpermission"),
    ("maintenance", "maintenancerecord"),
    # R10.5: el plan geoespacial y la solicitud SIGO. Los papeles de una faena
    # llegan **antes** que el permiso —el KMZ del cliente, el correo que pide el
    # vuelo, la constancia de lo presentado en SIGO— y hasta acá el único
    # colgadero era `flightpermission`, que en esa etapa todavía no existe. Sin
    # esto, ese archivo se guardaba en el disco de alguien.
    ("geo", "geoplan"),
    ("operations", "flightrequest"),
    # Company-wide documents (AOC, procedures, forms) hang off the tenant.
    ("core", "operationaltenant"),
}

# Accepted uploads and the magic bytes each one must actually start with, so a
# renamed executable cannot pass as a document. KMZ is the flight-area export
# from Google Earth: a ZIP holding a KML, hence the same signature as DOCX.
# Plain KML is XML, which may or may not carry the declaration, so both openings
# are accepted.
ALLOWED_UPLOAD_SIGNATURES = {
    "pdf": (b"%PDF-",),
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "docx": (b"PK\x03\x04",),
    "xlsx": (b"PK\x03\x04",),
    "kmz": (b"PK\x03\x04",),
    "kml": (b"<?xml", b"<kml", b"\xef\xbb\xbf<?xml", b"\xef\xbb\xbf<kml"),
    # LV-290: el «Registro de vuelo» que el portal de la DGAC pide adjuntar es un
    # `.TXT` (la bitácora técnica que escribe el control del RPA). Un texto plano no
    # tiene firma que comprobar, así que va con la tupla vacía y `_signature_matches`
    # lo trata aparte: lo que se exige es que **sea texto**, no que empiece de cierta
    # manera.
    "txt": (),
}

# Extensiones de texto plano: sin «magic bytes», se valida por contenido.
TEXT_EXTENSIONS = frozenset({"txt"})

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


def upload_errors(uploaded):
    """Every reason to refuse one uploaded file, as a list of messages.

    Extracted from `DocumentForm.clean` when LV-86 added the bulk upload: the
    two paths **must** apply the same guards, and a second copy is how one of
    them quietly ends up accepting a renamed executable. Returns the errors
    instead of raising so a batch can report file by file rather than dying on
    the first bad one.
    """
    errors = []
    extension = Path(uploaded.name).suffix.lower().lstrip(".")
    if extension not in ALLOWED_UPLOAD_SIGNATURES:
        # Built from the same mapping that validates the content, so the
        # message cannot claim to accept something we reject.
        return [
            _("Allowed file types: %(types)s.")
            % {"types": ", ".join(sorted(e.upper() for e in ALLOWED_UPLOAD_SIGNATURES))}
        ]
    if uploaded.size > MAX_UPLOAD_BYTES:
        return [_("The maximum file size is 20 MB.")]
    if not _signature_matches(uploaded, extension):
        errors.append(_("The uploaded file content does not match its extension."))
    try:
        scan_uploaded_file(uploaded)
    except RuntimeError as exc:
        errors.append(str(exc))
    return errors


def _signature_matches(uploaded, extension):
    """Whether the bytes start the way the extension promises."""
    signatures = ALLOWED_UPLOAD_SIGNATURES[extension]
    current_position = uploaded.tell()
    uploaded.seek(0)
    if extension in TEXT_EXTENSIONS:
        # LV-290: un `.txt` no empieza de ninguna manera en particular, pero un
        # ejecutable o un binario renombrado a `.txt` sí trae bytes nulos en sus
        # primeros kilobytes y un texto no. Es la misma defensa que las firmas
        # —que un archivo renombrado no pase por documento— adaptada a lo que un
        # texto sí permite comprobar.
        sample = uploaded.read(8192)
        uploaded.seek(current_position)
        return b"\x00" not in sample
    header = uploaded.read(16)
    uploaded.seek(current_position)
    return any(header.startswith(signature) for signature in signatures)


SUGGESTED_GROUP_LABEL = _("Suggested for this record")


def file_fingerprint(uploaded):
    """El sha256 del archivo, por trozos; lo deja rebobinado para quien lo guarda."""
    digest = hashlib.sha256()
    try:
        for chunk in uploaded.chunks():
            digest.update(chunk)
    finally:
        if hasattr(uploaded, "seek"):
            uploaded.seek(0)
    return digest.hexdigest()


def find_same_file(sha, tenant_id, *, exclude_pk=None):
    """El documento de **esa empresa** que ya tiene byte por byte el mismo archivo."""
    if not tenant_id:
        return None
    return (
        Document.objects.filter(tenant_id=tenant_id, content_sha256=sha, is_active=True)
        .exclude(pk=exclude_pk)
        .order_by("created_at")
        .first()
    )


class CategorizedDocumentTypeIterator(ModelChoiceIterator):
    """The document-type options, as `<optgroup>`s in category order.

    LV-95: the picker was eighteen names in a flat list, ordered by whoever
    seeded them, so finding one meant reading all of them. Django renders a
    grouped option list when the iterator yields `(group_label, [choices])`,
    which is all this does.

    A type whose category is not a declared choice (a value left behind by a
    removed category) is **not** dropped -- it comes out under "Other". An
    option that silently disappears from a picker reads as a deleted document
    type, and the row it belongs to would become unselectable with nothing on
    screen saying why.
    """

    def __iter__(self):
        if self.field.empty_label is not None:
            yield ("", self.field.empty_label)
        grouped = {}
        types = list(self.queryset)
        # LV-387: the types usual for the record being filed come first, as their
        # own group, and are *moved* out of their category -- an option value
        # that appears twice would break which one is `selected`.
        by_code = {document_type.code: document_type for document_type in types}
        suggested = []
        for code in getattr(self.field, "suggested_codes", ()):
            document_type = by_code.get(code)
            if document_type is not None and document_type not in suggested:
                suggested.append(document_type)
        if suggested:
            yield (
                SUGGESTED_GROUP_LABEL,
                [self.choice(document_type) for document_type in suggested],
            )
            types = [t for t in types if t not in suggested]
        for document_type in types:
            grouped.setdefault(document_type.category, []).append(
                self.choice(document_type)
            )
        for value, label in DocumentType.CATEGORY_CHOICES:
            options = grouped.pop(value, [])
            if value == DocumentType.CATEGORY_OTHER:
                # "Other" is declared last, so anything still ungrouped by now
                # has nowhere else to go.
                for orphans in grouped.values():
                    options.extend(orphans)
                grouped = {}
            if options:
                yield (label, options)


DOC_TYPE_HINT_ID = "doc-type-hint"


class DocumentTypeSelect(forms.Select):
    """A native `<select>` whose options carry what the hint under it needs.

    LV-386: each option gets `data-description` and `data-expiry` (yes/no) so
    `static/js/doc-type-hint.js` can update the hint without a round trip. The
    select stays native -- keyboard, screen reader and theme come for free.
    """

    def __init__(self, attrs=None, choices=()):
        merged = {"aria-describedby": DOC_TYPE_HINT_ID, "data-doc-type-select": ""}
        merged.update(attrs or {})
        super().__init__(merged, choices)

    def create_option(
        self, name, value, label, selected, index, subindex=None, attrs=None
    ):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        instance = getattr(value, "instance", None)
        if instance is not None:
            option["attrs"]["data-description"] = instance.description
            option["attrs"]["data-expiry"] = "yes" if instance.requires_expiry else "no"
            option["attrs"]["data-issue"] = (
                "yes" if instance.requires_issue_date else "no"
            )
        return option


class CategorizedDocumentTypeChoiceField(forms.ModelChoiceField):
    """A document-type picker grouped by `DocumentType.category`."""

    iterator = CategorizedDocumentTypeIterator
    widget = DocumentTypeSelect
    # Codes offered first (LV-387); set per form instance, never shared.
    suggested_codes = ()

    def label_from_instance(self, obj):
        # LV-386: "Name · REF" when the paper carries a form code.
        if obj.reference_code:
            return f"{obj.name} · {obj.reference_code}"
        return obj.name


def _let_the_server_ask_for_the_type(field):
    """LV-665: sin `required` en el HTML, el navegador deja enviar sin tipo.

    El servidor lo sigue exigiendo; pero antes mira si el PDF es una resolución JAC,
    y para eso el archivo tiene que llegar.
    """
    field.widget.use_required_attribute = lambda initial: False


def issue_date_is_required(doc_type):
    """LV-395: a missing type keeps the old rule (the date is asked for).

    Only a type that says `requires_issue_date=False` lets the field stay empty;
    with no type at all the form already carries its own error.
    """
    return doc_type is None or doc_type.requires_issue_date


class DocTypeHintMixin:
    """Gives the template the type to describe under the picker (no JS needed)."""

    def selected_doc_type(self):
        value = self["doc_type"].value()
        if not value:
            return None
        try:
            return self.fields["doc_type"].queryset.filter(pk=value).first()
        except (TypeError, ValueError, ValidationError):
            return None


def selectable_document_types(current_pk=None):
    """The types a picker may offer, newest classification order aside.

    Active types only -- an archived type means "stop filing under this".
    `current_pk` keeps the type a document already carries, so archiving a type
    never turns "replace this document" into an unfixable validation error on a
    field the person did not touch.
    """
    condition = Q(is_active=True)
    if current_pk:
        try:
            # `doc_type` can arrive from a URL parameter (DocumentCreate
            # prefills from GET), so it is not necessarily a valid key.
            condition |= Q(pk=UUID(str(current_pk)))
        except (AttributeError, TypeError, ValueError):
            pass
    # LV-385: por `sort_order` y luego por nombre, que es el orden de cada sección.
    return DocumentType.objects.filter(condition).order_by("sort_order", "name")


DOCUMENTABLE_MODEL_LABELS = {
    ("registry", "aircraft"): _("Aircraft record"),
    ("registry", "operator"): _("Operator record"),
    ("registry", "qualification"): _("Qualification"),
    ("registry", "costcenter"): _("Cost center"),
    ("operations", "flightpermission"): _("Flight permission"),
    ("maintenance", "maintenancerecord"): _("Maintenance record"),
    ("geo", "geoplan"): _("Geospatial plan"),
    ("operations", "flightrequest"): _("Flight request"),
    ("core", "operationaltenant"): _("Company"),
}


def _natural_key(text):
    """LV-482: orden humano -- "CC 99" antes de "CC 684", sin distinguir mayúsculas."""
    return [
        (0, int(part), "") if part.isdigit() else (1, 0, part.casefold())
        for part in re.split(r"(\d+)", str(text))
        if part
    ]


def ordered_entity_types():
    """LV-482: los tipos de entidad por el rótulo que ve la persona, no por pp_label.

    El orden de la lista visible es el del rótulo traducido; se expresa como un
    CASE para que siga siendo un queryset (el campo lo exige).
    """
    keys = sorted(
        DOCUMENTABLE_MODELS,
        key=lambda key: _natural_key(DOCUMENTABLE_MODEL_LABELS[key]),
    )
    allowed = Q()
    for app_label, model in keys:
        allowed |= Q(app_label=app_label, model=model)
    position = Case(
        *[
            When(app_label=app_label, model=model, then=Value(index))
            for index, (app_label, model) in enumerate(keys)
        ],
        default=Value(len(keys)),
        output_field=IntegerField(),
    )
    return ContentType.objects.filter(allowed).order_by(position)


def ordered_record_choices(records):
    """LV-482: los registros por su texto (código de faena, matrícula, nombre)."""
    return sorted(
        ((str(record.pk), str(record)) for record in records),
        key=lambda choice: _natural_key(choice[1]),
    )


ISSUE_DATE_HELP = _(
    "The date written on the document (for example, the date of the report), "
    "not the date of the event it describes."
)
ISSUE_DATE_OPTIONAL_HELP = _(
    "Optional for this document type. If the document carries a date, enter the "
    "date written on it."
)
ISSUE_DATE_PERMIT_HELP = _(
    "For a flight permit, leave the dates blank to take the permit's validity."
)
ISSUE_DATE_REQUIRED_ERROR = _("This document type requires an issue date.")


def issue_date_help(content_type=None, doc_type=None):
    """LV-482: la ayuda de «Fecha de emisión» según la entidad y el tipo elegidos.

    La frase del permiso sólo sale para un permiso de vuelo: en cualquier otra
    ficha dejar la fecha en blanco da error, y la ayuda decía lo contrario.
    """
    if content_type is not None and (
        content_type.app_label,
        content_type.model,
    ) == ("operations", "flightpermission"):
        return ISSUE_DATE_PERMIT_HELP
    if doc_type is not None and not doc_type.requires_issue_date:
        return ISSUE_DATE_OPTIONAL_HELP
    return ISSUE_DATE_HELP


def issue_date_missing_error(doc_type):
    """El error nombra el tipo que exige la fecha; sin tipo, el genérico."""
    if doc_type is None:
        return _("This field is required.")
    return ISSUE_DATE_REQUIRED_ERROR


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """A file field that keeps every selected file.

    Django's `FileField` deliberately returns only the last file of a multiple
    selection, so a `multiple` widget alone silently drops the rest -- the
    documented way to accept several is this pair (Django docs, "Uploading
    multiple files"). Each file is then validated on its own, so one bad file
    reports itself instead of failing the batch anonymously.
    """

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"multiple": True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(item, initial) for item in data]
        return [single(data, initial)]


class EntityScopeMixin:
    """El registro al que se adjunta un documento sólo puede ser de las empresas de la persona.

    LV-372 (F-08). `entity_type` + `object_id` son una referencia genérica: el formulario ofrecía
    (y la validación aceptaba) cualquier registro activo del modelo elegido, de **cualquier**
    empresa. `scope_form_choices` llama a `scope_to_user` con quien mira; sin llamarlo (pruebas,
    consola) no se acota, igual que antes.
    """

    scope_user = None

    def scope_to_user(self, user):
        self.scope_user = user
        raw = self.data.get("entity_type") or self.initial.get("entity_type")
        if raw:
            self._populate_object_choices(raw)

    def _entity_records(self, model):
        from apps.core.tenancy import scope_queryset_for_model

        return scope_queryset_for_model(
            model._default_manager.filter(is_active=True), self.scope_user
        )


class DocumentBulkUploadForm(DocTypeHintMixin, EntityScopeMixin, forms.Form):
    """LV-86: several files onto the same record, in one action.

    Deliberately **one record and one document type per batch**, not a free
    drop of unrelated files: the ambiguous case the user raised -- a file the
    system cannot attribute -- simply cannot arise here, because the person
    says up front what these belong to. That leaves the batch with only one
    real failure mode (a file that is not an acceptable document), which is
    reported per file rather than silently dropped.

    Titles are generated per file the same way `DocumentForm` does when the
    title is left blank, plus the file's own name to tell them apart -- twelve
    documents called "Póliza · RPA-5534 · 2026-08-04" would be worse than none.
    """

    entity_type = forms.ModelChoiceField(
        queryset=ContentType.objects.none(),
        empty_label=_("Select an entity type"),
        label=_("Entity type"),
    )
    object_id = forms.ChoiceField(choices=(), label=_("Related record"))
    doc_type = CategorizedDocumentTypeChoiceField(
        queryset=DocumentType.objects.none(), label=_("Document type")
    )
    files = MultipleFileField(
        label=_("Files"),
        help_text=_("Select several at once, or drop them here."),
    )
    # LV-395: not `required` at the field level -- whether it is needed depends on
    # the document type, so `clean` decides (same as `expiry_date`).
    issue_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        label=_("Issue date"),
    )
    expiry_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
        label=_("Expiry date"),
        help_text=_("Applied to every file in this batch."),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["entity_type"].queryset = ordered_entity_types()
        self.fields["entity_type"].label_from_instance = lambda content_type: (
            DOCUMENTABLE_MODEL_LABELS[(content_type.app_label, content_type.model)]
        )
        self.fields["doc_type"].queryset = selectable_document_types()
        _let_the_server_ask_for_the_type(self.fields["doc_type"])
        self.fields["issue_date"].help_text = issue_date_help(
            doc_type=self.selected_doc_type()
        )
        # LV-94: the same HTMX wiring DocumentForm has. Without it this page
        # only worked when opened from a record's own file (which fills both
        # fields from the URL); reached any other way, "Related record" stayed
        # empty with no way to fill it. The endpoint returns the field by name,
        # so both forms can share it.
        self.fields["entity_type"].widget.attrs.update(
            {
                "hx-get": reverse("document-entity-options"),
                "hx-trigger": "change",
                "hx-target": "#document-object-field",
                "hx-swap": "outerHTML",
            }
        )
        raw_entity_type = self.data.get("entity_type") or self.initial.get(
            "entity_type"
        )
        if raw_entity_type:
            self._populate_object_choices(raw_entity_type)

    def _populate_object_choices(self, content_type_id):
        try:
            content_type = ContentType.objects.get(pk=content_type_id)
        except (ContentType.DoesNotExist, TypeError, ValueError):
            return
        if (content_type.app_label, content_type.model) not in DOCUMENTABLE_MODELS:
            return
        model = content_type.model_class()
        if model is None:
            return
        self.fields["object_id"].choices = ordered_record_choices(
            self._entity_records(model)
        )

    def clean(self):
        cleaned = super().clean()
        entity_type, object_id = cleaned.get("entity_type"), cleaned.get("object_id")
        if entity_type and object_id:
            model = entity_type.model_class()
            record = (
                self._entity_records(model).filter(pk=object_id).first()
                if model is not None
                else None
            )
            if record is None:
                self.add_error("object_id", _("Select an active existing record."))
            else:
                cleaned["record"] = record

        doc_type = cleaned.get("doc_type")
        if doc_type and doc_type.requires_expiry and not cleaned.get("expiry_date"):
            self.add_error(
                "expiry_date", _("This document type requires an expiry date.")
            )
        if (
            "issue_date" not in self.errors
            and not cleaned.get("issue_date")
            and issue_date_is_required(doc_type)
        ):
            self.add_error("issue_date", issue_date_missing_error(doc_type))

        for uploaded in cleaned.get("files") or []:
            for error in upload_errors(uploaded):
                # Named, so a rejected file in a batch of twelve says which one.
                self.add_error(
                    "files",
                    _("%(name)s: %(error)s")
                    % {
                        "name": uploaded.name,
                        "error": error,
                    },
                )
        issued, expires = cleaned.get("issue_date"), cleaned.get("expiry_date")
        if issued and expires and expires < issued:
            self.add_error(
                "expiry_date",
                _("The expiry date cannot be before the issue date."),
            )
        return cleaned

    def titles_for(self, record):
        """One generated title per file, in the order they were submitted."""
        base = DocumentForm._autogenerate_title(
            record,
            self.cleaned_data.get("doc_type"),
            self.cleaned_data.get("issue_date"),
        )
        return [
            f"{base} · {Path(uploaded.name).stem}"[:200]
            for uploaded in self.cleaned_data["files"]
        ]


class DocumentForm(DocTypeHintMixin, EntityScopeMixin, AeroModelForm):
    # LV-2: free-text titles drifted (same document type worded differently
    # session to session). Optional here; clean() fills it in from the
    # document type, the related record and the issue date when left blank,
    # so the common case needs no typing and stays consistent.
    title = forms.CharField(
        required=False,
        label=_("Title"),
        help_text=_(
            "Leave blank to generate it from the document type, "
            "the related record and the issue date."
        ),
    )
    entity_type = forms.ModelChoiceField(
        queryset=ContentType.objects.none(),
        empty_label=_("Select an entity type"),
        label=_("Entity type"),
    )
    object_id = forms.ChoiceField(
        choices=(),
        label=_("Related record"),
        help_text=_("Select an entity type first."),
    )
    doc_type = CategorizedDocumentTypeChoiceField(
        queryset=DocumentType.objects.none(), label=_("Document type")
    )
    file = forms.FileField(required=True, label=_("File"))

    class Meta:
        model = Document
        # LV-95: the order the person actually works in -- what this belongs to,
        # what it is, the file, its validity -- and only then the optional
        # fields. `title` used to come first while its own help text says it is
        # derived from the three answers below it, so the form opened by asking
        # for something that could not be answered yet.
        fields = (
            "entity_type",
            "object_id",
            "doc_type",
            "file",
            "issue_date",
            "expiry_date",
            "title",
            "notes",
        )
        labels = {
            "doc_type": _("Document type"),
            "file": _("File"),
            "issue_date": _("Issue date"),
            "expiry_date": _("Expiry date"),
        }

    def __init__(self, *args, current_doc_type=None, **kwargs):
        # `current_doc_type`: the type of the document being replaced, which may
        # have been archived since (DocumentReplace passes it). Never read from
        # the initial data: that can come from the query string.
        super().__init__(*args, **kwargs)
        # LV-79: DocumentCreate proposes the dates the linked record already
        # holds. Say where they came from, or a pre-filled field reads as a
        # value someone else entered and nobody dares correct it -- and the
        # DGAC can perfectly well issue a resolution on a date of its own.
        # LV-297: para un permiso de vuelo las fechas salen del propio permiso, así que
        # dejarlas en blanco es válido ahí (se resuelve en `clean`). Para cualquier otra
        # entidad `clean` sigue exigiendo la fecha de emisión.
        self.fields["issue_date"].required = False
        if not self.is_bound:
            for name in ("issue_date", "expiry_date"):
                if self.initial.get(name):
                    self.fields[name].help_text = _(
                        "Taken from the linked record. Correct it if the "
                        "document says otherwise."
                    )
        self.fields["entity_type"].queryset = ordered_entity_types()
        self.fields["entity_type"].label_from_instance = lambda content_type: (
            DOCUMENTABLE_MODEL_LABELS[(content_type.app_label, content_type.model)]
        )
        self.fields["entity_type"].widget.attrs.update(
            {
                "hx-get": reverse("document-entity-options"),
                "hx-trigger": "change",
                "hx-target": "#document-object-field",
                "hx-swap": "outerHTML",
            }
        )
        if self.instance and self.instance.pk and not self.instance._state.adding:
            self.fields["entity_type"].initial = self.instance.content_type
        # The type already on the document survives even if it was archived
        # (DocumentReplace prefills it) -- see selectable_document_types.
        current_type = current_doc_type or getattr(self.instance, "doc_type_id", None)
        self.fields["doc_type"].queryset = selectable_document_types(
            current_pk=getattr(current_type, "pk", current_type)
        )
        _let_the_server_ask_for_the_type(self.fields["doc_type"])
        raw_entity_type = self.data.get("entity_type") or self.initial.get(
            "entity_type"
        )
        # LV-482: la ayuda de la fecha depende de la entidad y del tipo; se fija
        # aquí, ya con el queryset de tipos puesto. «Tomada del registro»
        # (sólo sin enlazar) sigue ganando.
        self.fields["issue_date"].help_text = issue_date_help(
            self._content_type_or_none(raw_entity_type), self.selected_doc_type()
        )
        if not self.is_bound and self.initial.get("issue_date"):
            self.fields["issue_date"].help_text = _(
                "Taken from the linked record. Correct it if the "
                "document says otherwise."
            )
        if raw_entity_type:
            self._populate_object_choices(raw_entity_type)
            self._suggest_document_types(raw_entity_type)
        # LV-622: con este tipo las fechas no se teclean; se leen del PDF.
        selected = self.selected_doc_type()
        if selected is not None and selected.code == "jac-insurance-approval":
            self.fields["file"].help_text = _(
                "A PDF of the JAC resolution is read and shown for you to confirm; "
                "the dates can be left blank."
            )
        # LV-1: an empty catalog makes the required "Document type" field look
        # broken (nothing to pick). Point at where to fix it instead of
        # leaving the picker to speak for itself.
        if not DocumentType.objects.filter(is_active=True).exists():
            self.fields["doc_type"].help_text = _(
                "No document types configured yet. Create one first."
            )

    @staticmethod
    def _content_type_or_none(content_type_id):
        if not content_type_id:
            return None
        try:
            return ContentType.objects.filter(pk=content_type_id).first()
        except (TypeError, ValueError, ValidationError):
            return None

    def _suggest_document_types(self, content_type_id):
        """LV-387: offer first the types usual for the record's kind.

        For an unbound form the entity comes from `initial`, which the view has
        already limited to a record the user may see; with no record there is
        no group. The type prefilled from the URL leads the group.
        """
        try:
            content_type = ContentType.objects.filter(pk=content_type_id).first()
        except (TypeError, ValueError, ValidationError):
            content_type = None
        if content_type is None:
            return
        codes = suggested_codes_for(content_type.app_label, content_type.model)
        if not codes:
            return
        if not self.is_bound:
            prefilled = self.initial.get("doc_type")
            prefilled = getattr(prefilled, "pk", prefilled)
            if prefilled:
                try:
                    chosen = self.fields["doc_type"].queryset.filter(pk=prefilled)
                    code = chosen.values_list("code", flat=True).first()
                except (TypeError, ValueError, ValidationError):
                    code = None
                if code:
                    codes = [code] + [other for other in codes if other != code]
        self.fields["doc_type"].suggested_codes = codes

    def _populate_object_choices(self, content_type_id):
        try:
            content_type = ContentType.objects.get(pk=content_type_id)
        except (ContentType.DoesNotExist, TypeError, ValueError):
            return
        if (content_type.app_label, content_type.model) not in DOCUMENTABLE_MODELS:
            return
        model = content_type.model_class()
        if model is None:
            return
        choices = ordered_record_choices(self._entity_records(model))
        self.fields["object_id"].choices = choices
        self.fields["object_id"].help_text = (
            _("Select the operational record this document belongs to.")
            if choices
            else _("There are no active records of this type yet.")
        )

    def clean(self):
        cleaned = super().clean()
        entity_type = cleaned.get("entity_type")
        object_id = cleaned.get("object_id")
        if (
            entity_type
            and (entity_type.app_label, entity_type.model) not in DOCUMENTABLE_MODELS
        ):
            self.add_error(
                "entity_type",
                _("This entity type cannot receive compliance documents."),
            )
        elif entity_type and object_id:
            model = entity_type.model_class()
            record = (
                self._entity_records(model).filter(pk=object_id).first()
                if model is not None
                else None
            )
            if record is None:
                self.add_error("object_id", _("Select an active existing record."))
            else:
                self._take_dates_from_permit(cleaned, record)
                # LV-625: la empresa del documento es la de su registro.
                self.tenant_id = tenant_id_of(record)
            if record is not None and not cleaned.get("title"):
                cleaned["title"] = self._autogenerate_title(
                    record, cleaned.get("doc_type"), cleaned.get("issue_date")
                )

        if "issue_date" in self.errors:
            pass
        elif not cleaned.get("issue_date") and issue_date_is_required(
            cleaned.get("doc_type")
        ):
            self.add_error(
                "issue_date", issue_date_missing_error(cleaned.get("doc_type"))
            )
        uploaded = cleaned.get("file")
        if uploaded:
            for error in upload_errors(uploaded):
                self.add_error("file", error)
            self._fingerprint(uploaded)
        doc_type = cleaned.get("doc_type")
        if doc_type and doc_type.requires_expiry and not cleaned.get("expiry_date"):
            self.add_error(
                "expiry_date", _("This document type requires an expiry date.")
            )
        return cleaned

    AUTHORIZATION_CODE = "dgac-rpa-operation-authorization"

    @staticmethod
    def _window_from_upload(uploaded):
        """LV-299: la vigencia que declara el PDF recién subido, o `None`.

        Lee sin consumir el archivo: lo rebobina antes y deja el cursor donde estaba,
        porque después hay que guardarlo y calcular su huella.
        """
        from apps.operations.dgac_pdf import window_from_pdf

        position = uploaded.tell()
        try:
            uploaded.seek(0)
            return window_from_pdf(uploaded)
        finally:
            uploaded.seek(position)

    def _take_dates_from_permit(self, cleaned, record):
        """Completa las fechas en blanco de un documento de permiso: PDF, luego permiso.

        LV-297, pedido del usuario (2026-10-08): las fechas de inicio y fin de la
        operación **no se teclean**; volver a escribirlas sólo abre la puerta a
        equivocarse. LV-299 (2026-10-13): *"yo puedo subir el permiso y eso saca las
        fechas"* — un permiso recién creado **no tiene fechas** (la DGAC las entrega
        con la autorización), así que derivarlas del permiso no alcanzaba y el
        formulario se atascaba en «campo obligatorio» justo al subir el papel que las
        trae.

        Orden de autoridad, de mayor a menor: **lo escrito a mano** (la DGAC puede
        emitir una resolución con fecha propia) → **el PDF de la autorización** (es la
        fuente) → **el permiso**. El PDF sólo se lee para el tipo «Autorización de
        Operación RPA» y sólo si falta alguna fecha; si no se puede leer (o trae dos
        rangos) se cae al permiso, y si tampoco hay, el formulario pide las fechas
        como siempre.
        """
        from apps.operations.models import FlightPermission

        if not isinstance(record, FlightPermission):
            return
        missing = not cleaned.get("issue_date") or not cleaned.get("expiry_date")
        doc_type = cleaned.get("doc_type")
        uploaded = cleaned.get("file")
        window = None
        # Sólo se lee un archivo que ya pasó la validación de extensión, tamaño y
        # firma: leer primero y validar después le daría a cualquier archivo, bueno
        # o malo, una pasada por el analizador de PDF.
        if (
            missing
            and uploaded
            and doc_type is not None
            and doc_type.code == self.AUTHORIZATION_CODE
            and not upload_errors(uploaded)
        ):
            window = self._window_from_upload(uploaded)
        if not cleaned.get("issue_date"):
            cleaned["issue_date"] = (window[0] if window else None) or record.valid_from
        if not cleaned.get("expiry_date"):
            cleaned["expiry_date"] = (
                window[1] if window else None
            ) or record.valid_until

    def _fingerprint(self, uploaded):
        """LV-200, paso 1: la huella del archivo, y quién ya la tiene.

        Pedido del usuario: *"en ocasiones una carta puede estar ligada a varios
        permisos; buscar una forma de optimizar y no subir/repetir el mismo
        archivo muchas veces"*.

        **`content_sha256` ya existía y estaba a medias**: lo escribe únicamente el
        importador del repositorio `Z:` (`R4.2`), así que **todo lo subido desde la
        app lo tenía vacío** — el campo servía para detectar una reimportación y
        para nada más. Llenarlo al subir es lo que vuelve posible cualquier cosa
        que quiera reconocer un archivo repetido, y por eso es el paso 1: sin la
        huella, "no repetir el archivo" no tiene con qué compararse.

        Se calcula por trozos y no con `uploaded.read()`: un PDF de la DGAC entra
        por `TemporaryUploadedFile` cuando pasa el umbral de memoria de Django, y
        leerlo entero para hashearlo lo cargaría dos veces. Y se rebobina al
        terminar — quien guarda el archivo después lee el mismo objeto, y dejarlo
        consumido escribiría un archivo de cero bytes.

        **Avisa, no bloquea.** Un archivo idéntico ya cargado es casi siempre lo
        que el usuario describe —la misma carta que cubre varios permisos— y no un
        error: es información para quien está subiendo, no una puerta cerrada. El
        aviso lo emite la vista, que es la que tiene `messages`; el formulario sólo
        deja el hallazgo a la vista en `self.duplicate_of`. Es el mismo reparto que
        `B4.4` usa para la habilitación que no calza con la aeronave.

        ⚠️ **Lo que hoy no puede detectar**: los documentos cargados antes de esta
        fila no tienen huella, así que subir de nuevo uno de ellos no avisa nada
        hasta que se calcule la de los existentes — una corrida de datos aparte,
        que hay que medir antes porque lee todos los archivos del almacenamiento.
        """
        self.content_sha256 = file_fingerprint(uploaded)
        # LV-627: sólo se busca entre los de la empresa del registro; sin registro
        # resuelto no hay contra qué comparar. Ni se nombra ni se reutiliza el de otra.
        self.duplicate_of = find_same_file(
            self.content_sha256,
            getattr(self, "tenant_id", None),
            exclude_pk=self.instance.pk,
        )

    @staticmethod
    def _autogenerate_title(record, doc_type, issue_date):
        parts = [str(doc_type)] if doc_type else []
        parts.append(str(record))
        if issue_date:
            # LV-659: dd-mm-aaaa, como el resto de la pantalla.
            parts.append(issue_date.strftime("%d-%m-%Y"))
        return " · ".join(parts)[:200]

    def save(self, commit=True):
        document = super().save(commit=False)
        document.content_type = self.cleaned_data["entity_type"]
        # LV-200: la huella viaja al registro. Sin esto, el cálculo del `clean` se
        # perdería y `content_sha256` seguiría vacío para todo lo que sube la app —
        # que es justo el estado que esta fila vino a cambiar.
        if getattr(self, "content_sha256", ""):
            document.content_sha256 = self.content_sha256
        if getattr(self, "tenant_id", None):
            document.tenant_id = self.tenant_id
        if commit:
            document.save()
        return document


class DocumentTypeForm(AeroModelForm):
    class Meta:
        model = DocumentType
        # LV-95: `category` is here, not left to its default -- a type created
        # from this screen without one would land under "Other" and quietly
        # undo the grouping for the next person who looks for it.
        fields = [
            "name",
            "code",
            "category",
            "description",
            "reference_code",
            "sort_order",
            "requires_expiry",
            "requires_issue_date",
            "is_insurance",
        ]
        # LV-22: without explicit labels Django auto-derives an English one
        # ("Requires expiry") whose msgid is in no catalog, so it renders in
        # English inside the Spanish UI.
        labels = {
            "name": _("Name"),
            "code": _("Code"),
            "category": _("Category"),
            "requires_expiry": _("Requires expiry"),
            "requires_issue_date": _("Requires issue date"),
            "is_insurance": _("Is insurance"),
        }


class AlertRuleForm(AeroModelForm):
    """Both fields are pickers, not free text.

    field_to_watch depends on the chosen entity, so its options are narrowed to
    that model once one is selected (on a bound form or when editing); before
    that it offers every watchable field and the model's clean() rejects a
    mismatch.

    **LV-78 step 3a:** `create_kanban_task`, `target_board` and `target_stage`
    left this form. The board was decommissioned and frozen, and the form was
    still the way to *switch on* automatic card creation into it -- a loaded gun
    on a screen somebody edits for unrelated reasons. The columns stay (nothing
    is deleted until the board itself goes); what is removed is the ability to
    turn this on from the UI. A rule that already has it enabled keeps behaving
    exactly as before, and `generate_alerts` now says so out loud instead of
    filing cards into a board nobody opens.
    """

    entity_type = forms.ChoiceField(
        choices=[("", "---------")] + entity_type_choices(),
        label=_("Entity type"),
    )
    field_to_watch = forms.ChoiceField(choices=[], label=_("Field to watch"))

    class Meta:
        model = AlertRule
        fields = [
            "name",
            "entity_type",
            "field_to_watch",
            "days_before_expiry",
            "enabled",
        ]
        labels = {
            "name": _("Name"),
            "days_before_expiry": _("Days before expiry"),
            "enabled": _("Enabled"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        selected = self.data.get("entity_type") or self.initial.get("entity_type")
        if not selected and self.instance and self.instance.pk:
            selected = self.instance.entity_type
        options = field_choices_for(selected) if selected else self._all_field_choices()
        self.fields["field_to_watch"].choices = [("", "---------")] + options

    @staticmethod
    def _all_field_choices():
        names = []
        for key in WATCHABLE_MODELS:
            for name in watchable_fields(resolve_model(key)):
                if name not in names:
                    names.append(name)
        return [(name, name) for name in sorted(names)]


class AlertForm(AeroModelForm):
    class Meta:
        model = Alert
        fields = ["alert_rule", "content_type", "object_id", "message"]
        labels = {
            "alert_rule": _("Alert rule"),
            "content_type": _("Content type"),
            "object_id": _("Object id"),
            "message": _("Message"),
        }

    scope_user = None

    def scope_to_user(self, user):
        """`scope_form_choices` nos dice quién mira (LV-372, F-08). Sin llamarlo (pruebas, consola)
        el registro sólo tiene que existir, igual que antes."""
        self.scope_user = user

    def clean(self):
        """`object_id` es una referencia genérica libre: debe ser un registro **que existe** del
        tipo elegido y de las empresas de quien crea la alerta. Antes se aceptaba cualquier UUID,
        incluso inexistente o de otra empresa; esa alerta quedaba colgada de un objeto ajeno."""
        from apps.core.tenancy import scope_queryset_for_model

        cleaned = super().clean()
        content_type = cleaned.get("content_type")
        object_id = cleaned.get("object_id")
        if content_type is None or object_id is None:
            return cleaned
        model = content_type.model_class()
        found = (
            model is not None
            and scope_queryset_for_model(
                model._default_manager.filter(pk=object_id), self.scope_user
            ).exists()
        )
        if not found:
            self.add_error(
                "object_id", _("No record of that type with this id was found.")
            )
        return cleaned


class DeliverableForm(AeroModelForm):
    """R7.4. `status` is not editable here: it moves through the validate /
    release / reject actions, which carry the signature and the gate. A status
    dropdown would let someone type "released" past the acceptance check."""

    class Meta:
        model = Deliverable
        fields = [
            "title",
            "cost_center",
            "flight_permissions",
            "gsd_achieved_cm",
            "rmse_xy_cm",
            "rmse_z_cm",
            "gcp_count",
            "checkpoint_count",
            "coverage_pct",
            "overlap_pct",
            "notes",
        ]
        widgets = {"flight_permissions": forms.CheckboxSelectMultiple}
        labels = {
            "title": _("Title"),
            "cost_center": _("Cost center"),
            "flight_permissions": _("Flight permissions"),
            "gsd_achieved_cm": _("Achieved GSD (cm)"),
            "rmse_xy_cm": _("Horizontal RMSE (cm)"),
            "rmse_z_cm": _("Vertical RMSE (cm)"),
            "gcp_count": _("Control points"),
            "checkpoint_count": _("Check points"),
            "coverage_pct": _("Coverage (%)"),
            "overlap_pct": _("Overlap (%)"),
            "notes": _("Notes"),
        }
        help_texts = {
            "gsd_achieved_cm": _(
                "Compared against the cost center's required GSD, when set."
            ),
            "checkpoint_count": _(
                "Points held back from the adjustment. An RMSE computed only "
                "over control points is not an independent check."
            ),
        }


class NonConformityForm(AeroModelForm):
    """R7.6. `status` is not a field: closing goes through the action that
    checks the root cause is on record first."""

    class Meta:
        model = NonConformity
        fields = [
            "title",
            "source",
            "cost_center",
            "detected_on",
            "occurred_time",
            "location",
            "injuries",
            "property_damage",
            "aircraft",
            "external_aircraft",
            "pilot",
            "external_pilot",
            "description",
            "root_cause_category",
            "root_cause",
            "corrective_action",
            "reported_to_dgac_at",
            "written_report_on",
            "dgac_report_reference",
            "notes",
        ]
        labels = {
            "title": _("Title"),
            "source": _("Source"),
            "cost_center": _("Cost center"),
            "detected_on": _("Detected on"),
            "occurred_time": _("Time of the event"),
            "location": _("Location"),
            "injuries": _("Injuries"),
            "property_damage": _("Property damage"),
            "aircraft": _("Aircraft involved"),
            "external_aircraft": _("External aircraft"),
            "pilot": _("Pilot involved"),
            "external_pilot": _("External pilot"),
            "written_report_on": _("Written report on"),
            "description": _("Description"),
            "root_cause_category": _("Cause category"),
            "root_cause": _("Root cause"),
            "corrective_action": _("Corrective action"),
            "reported_to_dgac_at": _("Reported to DGAC on"),
            "dgac_report_reference": _("DGAC report reference"),
            "notes": _("Notes"),
        }
        help_texts = {
            "source": _(
                "Where the finding appeared, not why it happened: the why is "
                "the root cause."
            ),
            "root_cause_category": _(
                "What kind of cause it was. It is what lets the report say "
                "which cause repeats; the text below is what an auditor reads."
            ),
            "root_cause": _(
                "Required before closing. Leave blank until it is actually "
                "investigated -- a placeholder looks answered."
            ),
            "reported_to_dgac_at": _(
                "Only when the event required notifying the authority."
            ),
            "occurred_time": _("Only for an incident or accident."),
            "injuries": _("Pending means it is not known yet."),
            "property_damage": _("Pending means it is not known yet."),
            "aircraft": _("An aircraft of the fleet. Leave blank if it is external."),
            "external_aircraft": _(
                "Model when the aircraft is not on the fleet (for example, on "
                "loan from a supplier). Do not enter the owner or any person."
            ),
            "pilot": _("A pilot of the roster. Leave blank if it is external."),
            "external_pilot": _(
                "Name or role of the pilot when not on the roster. Do not "
                "enter personal identifiers."
            ),
            "written_report_on": _(
                "Date of the written report of the incident (24-hour term)."
            ),
        }

    INCIDENT_WIDGET_FIELDS = (
        "occurred_time",
        "location",
        "injuries",
        "property_damage",
        "aircraft",
        "external_aircraft",
        "pilot",
        "external_pilot",
        "written_report_on",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # LV-461: sin JavaScript todos los campos siguen a la vista y son
        # opcionales; el script solo oculta los de incidente cuando el origen
        # no es «Incidente o accidente» (`static/js/incident-fields.js`).
        self.fields["source"].widget.attrs["data-incident-source"] = (
            NonConformity.SOURCE_INCIDENT
        )
        for name in self.INCIDENT_WIDGET_FIELDS:
            self.fields[name].widget.attrs["data-incident-field"] = "1"
        for name in ("injuries", "property_damage"):
            self.fields[name].widget.choices = [
                ("unknown", _("Pending")),
                ("true", _("Yes")),
                ("false", _("No")),
            ]


class AlertResolveForm(forms.Form):
    """R6.2: ISO 10.2 asks for the root cause on record, not just "handled".
    A plain Form, not a ModelForm -- this only ever feeds Alert.resolve(),
    never a direct model save, and the field it collects (the reason) does
    not have to exist until resolution."""

    reason = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 2}),
        label=_("Reason / root cause"),
        help_text=_("Why this happened and how it was addressed."),
    )


class OwnerForm(forms.Form):
    """`UX-14`: a quién se le asigna una alerta o una no conformidad.

    **A un usuario de la aplicación y no a un operador.** La alerta ya derivaba
    un `Operator` para su tarea de seguimiento, pero esa pregunta es otra —*de
    quién es la credencial que vence*—; ésta es *quién se hace cargo de
    resolverla*, y quien resuelve es alguien con permiso acá. Cumplimiento, que
    es quien más trabaja la bandeja, no vuela y no tiene ficha de operador.

    Se ofrecen sólo cuentas **activas**: asignarle trabajo a alguien dado de baja
    es dejar la fila sin dueño con aspecto de tenerlo.

    `required=False` a propósito: vaciar el campo **desasigna**, que es una acción
    legítima —alguien se va, o se asignó por error— y no necesita un botón
    aparte.
    """

    assigned_to = forms.ModelChoiceField(
        queryset=None,
        required=False,
        label=_("Owner"),
        empty_label=_("Nobody yet"),
        help_text=_("Leave it empty to unassign."),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from django.contrib.auth.models import User

        self.fields["assigned_to"].queryset = User.objects.filter(
            is_active=True
        ).order_by("username")
