from datetime import date, timedelta

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy
import re
from pathlib import Path
from uuid import uuid4

from apps.core.actor import current_actor
from apps.core.changes import changed_fields
from apps.core.models import BaseModel, OperationalTenant
from apps.core.tenancy import get_default_tenant
from apps.workboard.models import KanbanBoard, KanbanStage, KanbanTask
from .urgency import URGENCY_BUCKETS, urgency_bucket
from .watchables import resolve_model, watchable_fields

DGAC_BOARD_NAME = "Cumplimiento DGAC"


def document_upload_path(instance, filename):
    """Return the relative storage path used for manually saved documents."""

    def safe_segment(value, fallback):
        segment = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(str(value)).name).strip("._")
        return segment or fallback

    model_name = instance.content_type.model if instance.content_type_id else "entity"
    doc_type_code = safe_segment(instance.doc_type.code, "document")
    safe_model = safe_segment(model_name, "entity")
    safe_filename = safe_segment(filename, "upload")
    return (
        f"{doc_type_code}/{safe_model}/{instance.object_id}/{uuid4()}_{safe_filename}"
    )


class DocumentType(BaseModel):
    # LV-95: what shelf this type lives on. The picker was a flat list of
    # eighteen names in creation order, so finding "Certificado de
    # aeronavegabilidad" meant reading every option -- and the order carried no
    # meaning at all (it is the order somebody happened to seed them in).
    #
    # The grouping is by **what the document is about**, which is how a person
    # looks for one: a credential belongs to a person, an airworthiness
    # certificate to an aircraft, a permission letter to the DGAC dossier. It is
    # deliberately *not* derived from the flags that already exist
    # (`is_insurance`, `is_operational_record`): those answer "does the app do
    # something special with this?", a different question, and only two of the
    # seven groups would have an answer.
    CATEGORY_PERSONNEL = "personnel"
    CATEGORY_AIRCRAFT = "aircraft"
    CATEGORY_DGAC = "dgac"
    CATEGORY_OPERATIONAL = "operational"
    CATEGORY_MAINTENANCE = "maintenance"
    CATEGORY_COMPANY = "company"
    CATEGORY_OTHER = "other"
    # Order matters: this is the order the groups appear in every picker.
    # "Other" is last on purpose -- it is where an unclassified type lands, not
    # a shelf anybody looks in first.
    CATEGORY_CHOICES = [
        (CATEGORY_PERSONNEL, _("Personnel")),
        (CATEGORY_AIRCRAFT, pgettext_lazy("document category", "Aircraft")),
        (CATEGORY_DGAC, _("DGAC filings")),
        (CATEGORY_OPERATIONAL, _("Operational records")),
        (CATEGORY_MAINTENANCE, _("Maintenance and calibration")),
        (CATEGORY_COMPANY, _("Company")),
        (CATEGORY_OTHER, pgettext_lazy("document category", "Other")),
    ]

    name = models.CharField(max_length=150)
    code = models.CharField(max_length=50, unique=True)
    # LV-385: the taxonomy of the catalog. `name` is a noun plus a qualifier with
    # no parenthesis; the form code the paper carries (REG-015, LVE-003, .TXT)
    # lives in `reference_code`, and `description` says in one line what the
    # document is for. `sort_order` orders the types inside their category.
    description = models.CharField(
        max_length=200,
        blank=True,
        verbose_name=_("Description"),
        help_text=_("One line saying what this document is for."),
    )
    reference_code = models.CharField(
        max_length=20,
        blank=True,
        verbose_name=_("Form code"),
        help_text=_("The code the paper carries, if any (for example REG-015)."),
    )
    sort_order = models.PositiveSmallIntegerField(
        default=0,
        verbose_name=_("Sort order"),
        help_text=_("Orders the types inside their category; lower comes first."),
    )
    # Defaults to "other" so a type created without thinking about it is
    # visibly unclassified instead of silently filed under a real group.
    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default=CATEGORY_OTHER,
        verbose_name=_("Category"),
        help_text=_("Groups this type inside the document-type picker."),
    )
    requires_expiry = models.BooleanField(default=True)
    # LV-395: some papers record an inscription, not an event in time (the RPA
    # registration certificate), so asking for an issue date only invites an
    # invented one. Defaults to True: every type keeps asking unless told not to.
    requires_issue_date = models.BooleanField(
        default=True,
        verbose_name=_("Requires issue date"),
        help_text=_(
            "Untick for papers that carry no issue date worth recording "
            "(for example the RPA registration certificate)."
        ),
    )
    # LV-4: flags the type whose expiry the Aircraft list surfaces as a
    # column (e.g. liability insurance). Not unique by design -- a fleet may
    # split insurance into more than one policy type -- the aircraft list
    # takes whichever of this aircraft's current documents of a flagged type
    # expires soonest.
    is_insurance = models.BooleanField(
        default=False,
        verbose_name=_("Insurance document type"),
        help_text=_(
            "Shows this type's expiry on the aircraft list (e.g. liability insurance)."
        ),
    )
    # LV-30: flags the per-flight operational records (flight log, RPA
    # checklist, drone inspection) that the operational-records repository and
    # the monthly compliance review track -- a different category from the
    # company-wide procedures, which stay ordinary documents.
    is_operational_record = models.BooleanField(
        default=False,
        verbose_name=_("Operational record type"),
        help_text=_(
            "A per-flight record (flight log, checklist, inspection) tracked in "
            "the operational-records repository and the monthly review."
        ),
    )

    class Meta:
        ordering = ["sort_order", "name"]
        # LV-80: without these the screen title falls back to Django's English
        # derivation of the class name ("Document type" / "Document types").
        verbose_name = _("document type")
        verbose_name_plural = _("document types")

    def __str__(self):
        return self.name


def newest_first():
    """LV-395: `Document` ordering, newest issue date first, undated ones last.

    `issue_date` can now be null, and a plain `-issue_date` puts the nulls
    **first** on PostgreSQL and last on SQLite. Ties fall back to the upload time.
    """
    return (models.F("issue_date").desc(nulls_last=True), "-created_at")


class Document(BaseModel):
    # T3.2 Fase 0b: own tenant FK. A Document points at any entity through a
    # GenericForeignKey, so its tenant cannot be derived with a cheap join like
    # the other records -- this is also the F-05 gap (download authorization had
    # no tenant path). Root aggregate, carries its own tenant.
    tenant = models.ForeignKey(
        OperationalTenant,
        on_delete=models.PROTECT,
        default=get_default_tenant,
        related_name="documents",
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.PROTECT)
    object_id = models.UUIDField()
    content_object = GenericForeignKey("content_type", "object_id")
    doc_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    file_path = models.CharField(max_length=500)
    # LV-395: optional, and only for the types that say so
    # (`DocumentType.requires_issue_date`); the forms enforce it for the rest.
    issue_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    is_current_version = models.BooleanField(default=True)
    # R4.2: idempotency and provenance for the Z: repository importer.
    # `file_path` cannot detect a re-import -- document_upload_path() mints a
    # fresh uuid4() into the path every time. `content_sha256` catches the
    # real case found in production of two files sharing a name with
    # different content (a policy PDF filed under two subfolders, 110176 B
    # vs 107152 B) -- deduplicating by name alone would silently keep only
    # one. `source_reference` is the path relative to the import source
    # (e.g. `Z:`), so a rerun can tell "already imported this exact file"
    # from "new file at this path" without re-hashing everything.
    content_sha256 = models.CharField(max_length=64, blank=True)
    source_reference = models.CharField(max_length=500, blank=True)

    class Meta:
        verbose_name = _("document")
        verbose_name_plural = _("documents")
        indexes = [
            models.Index(
                fields=["expiry_date", "is_current_version"],
                name="compliance_doc_expiry_cur_idx",
            ),
            # Django only indexes the FK half of a GenericForeignKey; the
            # report and the calendar filter on the (type, id) pair.
            models.Index(
                fields=["content_type", "object_id"],
                name="compliance_doc_subject_idx",
            ),
        ]

    def __str__(self):
        return self.title

    @property
    def is_expired(self):
        """LV-84: past its expiry date.

        A document with no expiry is **not** expired -- it simply does not
        lapse (a procedure, a manual). Same reading as
        `Aircraft.insurance_is_overdue`: a null is "does not apply", never
        "overdue".
        """
        from django.utils import timezone

        return self.expiry_date is not None and self.expiry_date < timezone.localdate()

    def clean(self):
        super().clean()
        if (
            changed_fields(self, "issue_date", "expiry_date")
            and self.issue_date
            and self.expiry_date
            and self.expiry_date < self.issue_date
        ):
            raise ValidationError(
                {"expiry_date": _("The expiry date cannot be before the issue date.")}
            )

    def resolve_related_alerts(self, reason="", kind="", source=None):
        """Resolve open alerts pointing at this document (B1.7).

        Invoked when a newer version supersedes this one: the "expiring soon"
        alert is now addressed. Each alert is resolved via Alert.resolve(), so
        any linked Kanban task is closed too. Returns the number resolved.
        """
        doc_ct = ContentType.objects.get_for_model(Document)
        open_alerts = Alert.objects.filter(
            content_type=doc_ct,
            object_id=self.pk,
            is_resolved=False,
            is_active=True,
        )
        reason = reason or gettext("Document replaced or archived (automatic closure)")
        resolved = 0
        for alert in open_alerts:
            alert.resolve(
                reason=reason, kind=kind or Alert.KIND_SUPERSEDED, source=source
            )
            resolved += 1
        return resolved


class MonthlyComplianceReview(BaseModel):
    """LV-30: the end-of-month sign-off that a cost center's operational records
    (flight logs, checklists, inspections) are on file for the flights it flew.

    One row per (cost_center, period). `check_monthly_records` creates it in
    `pending` on the last day of the month and mails the reviewer (Dirección);
    the reviewer then marks it `completed` or `non_compliant`. The alert rule
    watching `status` keeps a pending review as a live alert (generate_alerts
    treats completed/non_compliant as terminal); marking it resolves that alert
    via `resolve_open_alerts_for`.

    Tenancy: derives through `cost_center` (ADR-0001 -- only roots carry a
    tenant), so no own tenant FK.
    """

    STATUS_PENDING = "pending"
    STATUS_COMPLETED = "completed"
    STATUS_NON_COMPLIANT = "non_compliant"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending review")),
        (STATUS_COMPLETED, _("Compliant")),
        (STATUS_NON_COMPLIANT, _("Non-compliant")),
    ]
    # generate_alerts stops alerting once the status is one of these (the
    # reviewer has acted); mirrors its ("completed", "denied") terminal set.
    RESOLVED_STATUSES = frozenset({STATUS_COMPLETED, STATUS_NON_COMPLIANT})
    # LV-90: the same set under the name the alert engine reads. Declared here,
    # next to the choices, instead of in a literal list inside generate_alerts
    # that mixed three models' vocabularies -- see AlertRule/watchables.
    TERMINAL_STATUSES = RESOLVED_STATUSES

    cost_center = models.ForeignKey(
        "registry.CostCenter",
        on_delete=models.PROTECT,
        related_name="monthly_reviews",
    )
    # First day of the month under review, the canonical key for the period.
    period = models.DateField(verbose_name=_("Period (month)"))
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("monthly compliance review")
        verbose_name_plural = _("monthly compliance reviews")
        ordering = ["-period", "cost_center__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["cost_center", "period"],
                name="compliance_monthlyreview_cc_period_uniq",
            )
        ]

    def __str__(self):
        return f"{self.cost_center} · {self.period:%Y-%m}"

    @transaction.atomic
    def mark(self, status, user, notes=""):
        """Record the reviewer's decision and clear the pending alert.

        Marking either terminal status resolves the open alert (the review is
        done); a status back to pending is not offered in the UI.
        """
        from .alerts import resolve_open_alerts_for

        self.status = status
        self.reviewed_by = user if getattr(user, "is_authenticated", False) else None
        self.reviewed_at = timezone.now()
        if notes:
            self.notes = notes
        self.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "notes",
                "updated_at",
            ]
        )
        if status in self.RESOLVED_STATUSES:
            resolve_open_alerts_for(
                self, reason=gettext("Monthly review signed (automatic closure)")
            )
        # LV-262: «no conforme» abre la no conformidad **desde donde se vio**.
        # Antes eran dos pasos en dos pantallas —marcar acá, crear allá— y el
        # segundo era el que se olvidaba: la revisión quedaba roja y la brecha sin
        # causa ni acción, que es lo que ISO 10.2 pide registrar.
        if status == self.STATUS_NON_COMPLIANT:
            self.open_non_conformity()
        return self

    @classmethod
    def for_month(cls, cost_center, period):
        """La revisión de esa faena y ese mes, creándola si no existe.

        LV-262: `check_monthly_records` sólo la crea para faenas **con vuelos
        registrados**, y en producción no había ninguno (las bitácoras llegan en
        PDF). El cierre mensual deja revisar cualquier faena que opera, así que la
        revisión nace cuando alguien decide, no sólo cuando corre el trabajo.
        """
        review, _created = cls.objects.get_or_create(
            cost_center=cost_center, period=period.replace(day=1)
        )
        return review

    def open_non_conformity(self):
        """La no conformidad de esta revisión: la abierta que ya haya, o una nueva.

        Idempotente a propósito: volver a marcar «no conforme» —para corregir la
        nota, por ejemplo— no puede abrir una segunda por el mismo mes. El origen
        queda enlazado a la revisión, así que la no conformidad sabe de qué faena
        y de qué mes habla.
        """
        from django.contrib.contenttypes.models import ContentType

        content_type = ContentType.objects.get_for_model(self)
        existing = NonConformity.objects.filter(
            content_type=content_type,
            object_id=self.pk,
            is_active=True,
            status=NonConformity.STATUS_OPEN,
        ).first()
        if existing:
            return existing
        return NonConformity.objects.create(
            title=gettext("Operational records incomplete: %(center)s %(period)s")
            % {"center": self.cost_center.code, "period": f"{self.period:%Y-%m}"},
            source=NonConformity.SOURCE_EXPIRED_DOCUMENT,
            cost_center=self.cost_center,
            content_type=content_type,
            object_id=self.pk,
            description=self.notes
            or gettext("Marked non-compliant in the monthly close."),
        )


class MissionReviewQuerySet(models.QuerySet):
    def on_time(self):
        """Revisadas a más tardar el último día del plazo (`due_on`, hora local)."""
        return self.filter(
            status__in=MissionReview.TERMINAL_STATUSES,
            reviewed_at__date__lte=models.F("due_on"),
        )


class MissionReview(BaseModel):
    """LV-447 (Manual Act. 19): la revisión de **cada** REG-016 dentro de 24 h.

    El Registro Único de Misión se carga por misión en el centro de costo dentro de
    24 h y lo revisa el Gerente de Operaciones, o quien designe por escrito, dentro
    de otras 24 h (con muestreo mensual). Una fila por registro: nace sola al cargar
    el documento (`compliance.signals.open_mission_review`) o, cuando exista la
    bitácora digital (B5b), al crear el `FlightRecord`.

    **El plazo es por día calendario, hora local**: `due_on` es el día siguiente a la
    misión y se revisó «en plazo» si `reviewed_at` cae a más tardar ese día
    (23:59 sí, 00:01 del día siguiente no). Es la misma lectura de «24 h» del informe
    de cargas (`reporting.manual._classify`), y se eligió por sobre las 24 horas
    corridas desde la carga porque el REG-016 se evalúa por jornada.

    Tenancy: por `cost_center` (siempre presente, también cuando el origen es un
    documento o un vuelo), así que el camino de empresa es uno solo y el motor de
    alertas lo puede vigilar (`FORM_CHOICE_TENANT_PATHS`).
    """

    STATUS_PENDING = "pending"
    STATUS_REVIEWED = "reviewed"
    STATUS_OBSERVED = "observed"
    STATUS_CHOICES = [
        (STATUS_PENDING, _("Pending review")),
        (STATUS_REVIEWED, _("Reviewed")),
        (STATUS_OBSERVED, _("Reviewed with observations")),
    ]
    TERMINAL_STATUSES = frozenset({STATUS_REVIEWED, STATUS_OBSERVED})
    REVIEW_DAYS = 1

    cost_center = models.ForeignKey(
        "registry.CostCenter",
        on_delete=models.PROTECT,
        related_name="mission_reviews",
    )
    document = models.OneToOneField(
        Document,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mission_review",
    )
    flight_record = models.OneToOneField(
        "operations.FlightRecord",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mission_review",
    )
    mission_date = models.DateField(verbose_name=_("Mission date"))
    due_on = models.DateField(verbose_name=_("Review due on"))
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING
    )
    # SET_NULL a propósito (excepción a PROTECT): borrar a un usuario no puede
    # bloquearse por revisiones que firmó, y la revisión conserva reviewed_at y el
    # registro de auditoría (mission_review_*) como evidencia. Es el mismo criterio
    # de MonthlyComplianceReview.reviewed_by.
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    objects = MissionReviewQuerySet.as_manager()

    class Meta:
        verbose_name = _("mission review")
        verbose_name_plural = _("mission reviews")
        ordering = ["due_on", "cost_center__code"]
        # El permiso de revisar **no va a ningún rol** de `bootstrap_roles`: lo asigna
        # a mano quien corresponde (el Gerente de Operaciones o su designado por
        # escrito), igual que `issue_early_reportrun`. Administrator lo recibe todo.
        permissions = [
            ("review_missionreview", _("Can review a mission record (REG-016)")),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(document__isnull=False, flight_record__isnull=True)
                    | models.Q(document__isnull=True, flight_record__isnull=False)
                ),
                name="compliance_missionreview_one_origin",
            ),
        ]

    def __str__(self):
        return f"{self.cost_center} · {self.mission_date:%Y-%m-%d}"

    def clean(self):
        super().clean()
        if (self.document_id is None) == (self.flight_record_id is None):
            raise ValidationError(
                _("A mission review comes from a document or from a flight record.")
            )

    @property
    def is_terminal(self):
        return self.status in self.TERMINAL_STATUSES

    @property
    def reviewed_on_time(self):
        """`True`/`False` si ya se revisó; `None` mientras está pendiente."""
        if not self.is_terminal or self.reviewed_at is None:
            return None
        return timezone.localtime(self.reviewed_at).date() <= self.due_on

    def is_overdue(self, today=None):
        """Pendiente y con el plazo ya pasado (el día de `due_on` aún está en plazo)."""
        today = today or timezone.localdate()
        return not self.is_terminal and self.due_on < today

    @classmethod
    def due_date_for(cls, mission_date):
        return mission_date + timedelta(days=cls.REVIEW_DAYS)

    @classmethod
    def open_for_document(cls, document):
        """La revisión de un REG-016 cargado como documento, creándola una sola vez."""
        if document.issue_date is None:
            return None
        review, _created = cls.objects.get_or_create(
            document=document,
            defaults={
                "cost_center_id": document.object_id,
                "mission_date": document.issue_date,
                "due_on": cls.due_date_for(document.issue_date),
            },
        )
        return review

    @transaction.atomic
    def mark(self, status, user, notes="", when=None):
        """Registra la decisión de quien revisa y cierra la alerta de plazo."""
        from .alerts import resolve_open_alerts_for

        if status not in self.TERMINAL_STATUSES:
            raise ValueError(f"not a review outcome: {status}")
        self.status = status
        self.reviewed_by = user if getattr(user, "is_authenticated", False) else None
        self.reviewed_at = when or timezone.now()
        if notes:
            self.notes = notes
        self.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "notes",
                "updated_at",
            ]
        )
        resolve_open_alerts_for(
            self, reason=gettext("Mission record reviewed (automatic closure)")
        )
        return self


class ComplianceSnapshot(BaseModel):
    """R7.7 (ISO 9.1.1): the documentary totals as they stood on one date.

    Exists to make **trend** possible. `build_compliance_report` evaluates
    `valid`/`expired`/`due_*` always "as of today" regardless of the period
    asked for (only the resolution stats honour `start`/`end`), so comparing
    "this period" against "the previous one" reads *no change* on those
    counters by construction -- two photographs of the same instant. ISO 9.1.1
    asks for a KPI with a target **and a trend**; without stored history there
    is no trend to show. Found and documented while doing R6.4, resolved here.

    Written by the `snapshot_compliance` command, one row per (date, cost
    center) plus one consolidated row with `cost_center=None`. Append-only in
    spirit: a rerun for the same date overwrites that date rather than
    accumulating duplicates, so a job that runs twice does not corrupt a trend.

    Tenancy: carries its own `tenant` FK. The consolidated row has no cost
    center to derive it from (ADR-0001: only roots carry a tenant), the same
    reason `AlertRule` and `Document` carry theirs.
    """

    tenant = models.ForeignKey(
        OperationalTenant,
        on_delete=models.PROTECT,
        default=get_default_tenant,
        related_name="compliance_snapshots",
    )
    date = models.DateField(verbose_name=_("Snapshot date"))
    # NULL = the consolidated row across every cost center of this tenant.
    cost_center = models.ForeignKey(
        "registry.CostCenter",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="compliance_snapshots",
    )
    total = models.PositiveIntegerField(default=0)
    valid = models.PositiveIntegerField(default=0)
    expired = models.PositiveIntegerField(default=0)
    due_7 = models.PositiveIntegerField(default=0)
    due_15 = models.PositiveIntegerField(default=0)
    due_30 = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = _("compliance snapshot")
        verbose_name_plural = _("compliance snapshots")
        ordering = ["-date"]
        constraints = [
            # Two constraints, not one: SQLite (and Postgres) treat NULLs as
            # distinct in a unique index, so a single constraint over
            # (tenant, date, cost_center) would happily store the consolidated
            # row twice for the same date. Split by whether cost_center is set.
            models.UniqueConstraint(
                fields=["tenant", "date", "cost_center"],
                condition=models.Q(cost_center__isnull=False),
                name="compliance_snapshot_cc_date_uniq",
            ),
            models.UniqueConstraint(
                fields=["tenant", "date"],
                condition=models.Q(cost_center__isnull=True),
                name="compliance_snapshot_total_date_uniq",
            ),
        ]
        indexes = [
            # The trend lookup is "the most recent snapshot before date X".
            models.Index(
                fields=["cost_center", "-date"], name="compliance_snap_trend_idx"
            )
        ]

    def __str__(self):
        scope = self.cost_center.code if self.cost_center else _("All cost centers")
        return f"{self.date:%Y-%m-%d} · {scope}"

    @property
    def valid_pct(self):
        """Recomputed, never stored: a stored percentage can silently disagree
        with the counters it came from once either is edited."""
        return round(self.valid * 100 / self.total, 1) if self.total else 0.0


class AlertRule(BaseModel):
    # T3.2 Fase 0b: own tenant FK. A rule is per-tenant configuration with no
    # single parent to derive from. The alerts it generates derive their tenant
    # from the rule (or the watched record).
    tenant = models.ForeignKey(
        OperationalTenant,
        on_delete=models.PROTECT,
        default=get_default_tenant,
        related_name="alert_rules",
    )
    name = models.CharField(max_length=150)
    entity_type = models.CharField(max_length=100)
    field_to_watch = models.CharField(max_length=100)
    days_before_expiry = models.PositiveIntegerField(default=30)
    enabled = models.BooleanField(default=True)
    create_kanban_task = models.BooleanField(default=False)
    target_board = models.ForeignKey(
        KanbanBoard,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="alert_rules",
    )
    target_stage = models.ForeignKey(
        KanbanStage,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="alert_rules",
    )

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        errors = {}

        # A rule pointing at a model or field that does not exist used to be
        # accepted and then skipped every night without anyone noticing.
        model = resolve_model(self.entity_type)
        if model is None:
            errors["entity_type"] = _(
                "Unknown entity type. Choose one of the watchable models."
            )
        else:
            allowed = watchable_fields(model)
            if self.field_to_watch not in allowed:
                errors["field_to_watch"] = _(
                    "%(field)s is not a watchable field of %(model)s. "
                    "Available: %(allowed)s"
                ) % {
                    "field": self.field_to_watch,
                    "model": model._meta.verbose_name,
                    "allowed": ", ".join(allowed) or "-",
                }

        if self.create_kanban_task:
            if not self.target_board_id or not self.target_stage_id:
                errors["target_board"] = _(
                    "A board and a stage are required to create Kanban tasks."
                )
            elif self.target_stage.board_id != self.target_board_id:
                errors["target_stage"] = _("The stage must belong to the board.")

        if errors:
            raise ValidationError(errors)

    @property
    def watched_model(self):
        return resolve_model(self.entity_type)

    class Meta:
        # LV-80: same gap as DocumentType and Alert.
        verbose_name = _("alert rule")
        verbose_name_plural = _("alert rules")


class EffectivenessVerificationMixin(models.Model):
    """R7.6 (ISO 10.2): "was the corrective action effective?", shared.

    Extracted when `NonConformity` became the second user of the pattern that
    `Alert` introduced -- the repo's rule is to extract on the second use, not
    to anticipate it (AGENTS.md). The fields and the clock are identical; what
    differs per model is *when* the subject counts as closed, which subclasses
    answer through `effectiveness_subject_is_closed`.
    """

    # 30 days: one monthly cycle, matching the cadence the compliance review
    # already runs on (R6.5), so verification lands in a rhythm the operation
    # keeps rather than a new one. Decided with the user 2026-08-12.
    EFFECTIVENESS_DAYS = 30

    # Nullable, so records closed before this existed are not retroactively
    # overdue -- there is no honest due date to invent for them.
    effectiveness_due_date = models.DateField(null=True, blank=True)
    effectiveness_verified_at = models.DateTimeField(null=True, blank=True)
    effectiveness_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    effectiveness_note = models.TextField(blank=True)

    class Meta:
        abstract = True

    def effectiveness_subject_is_closed(self):
        """Whether the corrective action has been taken at all."""
        raise NotImplementedError

    def start_effectiveness_clock(self):
        self.effectiveness_due_date = timezone.localdate() + timedelta(
            days=self.EFFECTIVENESS_DAYS
        )

    def clear_effectiveness(self):
        """Used when the closure is undone: any verification recorded attested
        to a closure that no longer stands."""
        self.effectiveness_due_date = None
        self.effectiveness_verified_at = None
        self.effectiveness_verified_by = None
        self.effectiveness_note = ""

    @property
    def effectiveness_is_due(self):
        """Closed, past its due date, and nobody has confirmed it worked."""
        return (
            self.effectiveness_subject_is_closed()
            and self.effectiveness_due_date is not None
            and self.effectiveness_verified_at is None
            and self.effectiveness_due_date <= timezone.localdate()
        )

    def verify_effectiveness(self, *, user=None, note=""):
        """Record that the corrective action was checked and held.

        Deliberately *not* the inverse of undoing the closure: it leaves the
        record closed and its reason untouched, and adds a second, later
        statement -- "and it worked" -- which is what ISO 10.2 asks for beyond
        the fix itself.
        """
        if not self.effectiveness_subject_is_closed():
            return False
        self.effectiveness_verified_at = timezone.now()
        self.effectiveness_verified_by = user
        self.effectiveness_note = note
        self.save(
            update_fields=[
                "effectiveness_verified_at",
                "effectiveness_verified_by",
                "effectiveness_note",
                "updated_at",
            ]
        )
        return True


class Alert(EffectivenessVerificationMixin, BaseModel):
    triggered_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    alert_rule = models.ForeignKey(AlertRule, on_delete=models.PROTECT)
    content_type = models.ForeignKey(ContentType, on_delete=models.PROTECT)
    object_id = models.UUIDField()
    content_object = GenericForeignKey("content_type", "object_id")
    message = models.TextField()
    # LV-111: **de qué valor hablaba esta alerta**, congelado al crearla.
    #
    # Sin esto, `generate_alerts` sólo podía evitar duplicados mirando alertas
    # **abiertas**, así que resolver una la hacía volver esa misma noche: el
    # dato seguía vencido y la regla la creaba de nuevo. Una bandeja donde lo
    # resuelto reaparece enseña a no resolver.
    #
    # No se puede calcular después: `watched_date` lee el campo del registro
    # *hoy*, así que una alerta resuelta hace tres meses informa el valor
    # actual, no el que la disparó. Guardarlo es lo que permite distinguir los
    # dos casos que el usuario nombró: "esto ya lo resolví" (mismo valor, no se
    # vuelve a crear) y "esto es nuevo tras una renovación" (valor distinto,
    # alerta nueva y correcta).
    #
    # Texto y no fecha porque una regla puede vigilar un `status` además de una
    # fecha; el valor se guarda con `str()`, que para una fecha es ISO y por lo
    # tanto comparable.
    watched_value = models.CharField(max_length=100, blank=True)
    is_resolved = models.BooleanField(default=False)
    # LV-479: nivel de la alerta. Decisión del usuario (2026-12-09): "simplificar las alertas:
    # dejar los críticos, no las cartas de los mandantes". CRÍTICA es lo que pide acción ya
    # (`apps.compliance.alerts.classify_subject` es la **única** definición); INFORMATIVA se sigue
    # generando y se ve, pero no cuenta en el contador rojo ni abre la bandeja. El valor por
    # defecto es CRÍTICA a propósito: ante la duda (una alerta manual, una fila que nadie
    # clasificó todavía) es preferible de más que de menos. `reclassify_open_alerts` lo recalcula
    # cada noche porque depende de hoy (el permiso entra a la ventana de 30 días) y de lo demás
    # (otro permiso pasa a cubrir la faena).
    LEVEL_CRITICAL = "critical"
    LEVEL_INFO = "info"
    LEVEL_CHOICES = [
        (LEVEL_CRITICAL, _("Critical")),
        (LEVEL_INFO, _("Informational")),
    ]
    level = models.CharField(
        max_length=10,
        choices=LEVEL_CHOICES,
        default=LEVEL_CRITICAL,
        verbose_name=_("Level"),
    )
    # Where the linked Kanban task stood before resolving moved it to the
    # completed stage. Without it, undoing could only guess a destination.
    # SET_NULL rather than PROTECT: an archived stage must not block the undo,
    # it just costs the exact restore.
    resolved_from_stage = models.ForeignKey(
        "workboard.KanbanStage",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )
    # R6.2: ISO 10.2 asks for the root cause on record, not just "handled" --
    # the manual "Resolve" button required nothing before this. Blank at the
    # model level (automatic resolutions -- resolve_open_alerts_for,
    # resolve_related_alerts, R6.1's task-completion signal -- have no human
    # to ask, and stay reason-less); AlertResolveForm is what actually makes
    # it required for the one place a human clicks "Resolve".
    resolution_reason = models.TextField(blank=True)
    # LV-675: constancia estructurada de cómo se cerró. Permite decir «resuelta por X» y
    # reabrir cuando lo que la cerró se revierte (archivo, renovación denegada). Vacíos en
    # las filas cerradas antes y en las abiertas: no se rellena el pasado.
    KIND_MANUAL = "manual"
    KIND_RENEWED = "renewed"
    KIND_REVALUED = "revalued"
    KIND_SUPERSEDED = "superseded"
    KIND_SERIES = "series"
    KIND_COMPLETED = "completed"
    KIND_FINISHED = "finished"
    KIND_ARCHIVED = "archived"
    KIND_RENEWAL = "renewal"
    KIND_DEPARTED = "departed"
    KIND_TASK = "task"
    KIND_CHOICES = [
        (KIND_MANUAL, _("Resolved by hand")),
        (KIND_RENEWED, _("Validity renewed")),
        (KIND_REVALUED, _("Watched value changed")),
        (KIND_SUPERSEDED, _("Replaced document")),
        (KIND_SERIES, _("Newer document of the same series")),
        (KIND_COMPLETED, _("Work completed")),
        (KIND_FINISHED, _("Record finished")),
        (KIND_ARCHIVED, _("Record archived")),
        (KIND_RENEWAL, _("Renewal started")),
        (KIND_DEPARTED, _("Left the company")),
        (KIND_TASK, _("Follow-up task completed")),
    ]
    resolution_kind = models.CharField(
        max_length=20, choices=KIND_CHOICES, blank=True, editable=False
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )
    resolution_source_type = models.ForeignKey(
        ContentType,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        editable=False,
    )
    resolution_source_id = models.UUIDField(null=True, blank=True, editable=False)
    resolution_source = GenericForeignKey(
        "resolution_source_type", "resolution_source_id"
    )
    # `UX-14`: quién responde por esta alerta. Es lo que convierte una lista en
    # trabajo — sin dueño, una bandeja de veinte filas es de todos y de nadie.
    #
    # ⚠️ **A un `User` y no a un `Operator`, y la alternativa era real.** La
    # tarea de seguimiento que la alerta ya creaba deriva un `Operator`
    # (`_derive_assigned_operator`), y podría haberse reusado. Pero esa pregunta
    # es otra: *de quién es la credencial que vence*. Ésta es *quién se hace
    # cargo de resolverla*, y quien resuelve es alguien con permiso en la
    # aplicación — típicamente Cumplimiento, que **no vuela y por tanto no tiene
    # ficha de operador**. Con `Operator`, "Mis pendientes" habría quedado vacío
    # justo para el rol que trabaja la bandeja.
    #
    # `SET_NULL`: dar de baja una cuenta no puede borrar la alerta ni su
    # historia. Queda sin dueño, que es visible y reasignable.
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_alerts",
        verbose_name=_("Owner"),
    )
    # R7.6 (ISO 10.2): the effectiveness fields and the 30-day clock come from
    # EffectivenessVerificationMixin, shared with NonConformity. Resolving used
    # to be terminal -- nobody ever went back to ask whether the action worked,
    # so a reason on record could describe a fix that never held.
    # `check_alert_effectiveness` escalates whatever is due and unverified.

    class Meta:
        ordering = ["sort_order", "name"]
        # LV-80: without these the screen title falls back to Django's English
        # derivation of the class name.
        verbose_name = _("alert")
        verbose_name_plural = _("alerts")
        # LV-112: la bandeja no tenía orden declarado, así que salía en el que
        # devolviera la base -- cronológico **por casualidad**. Dos problemas, y
        # el segundo no es de producto sino de corrección: el triage quedaba al
        # azar (nada garantizaba que lo vencido hace meses saliera antes que lo
        # que vence en 30 días), y un `LIMIT/OFFSET` sin `ORDER BY` puede
        # **repetir o saltarse filas entre páginas**. Con 8 alertas no se nota;
        # con 50 sí.
        #
        # Lo abierto primero, y dentro de eso lo más antiguo: una alerta que
        # lleva meses esperando es peor noticia que la de ayer. No se ordena por
        # el vencimiento aunque sea lo más informativo, porque `watched_date` se
        # calcula en Python leyendo el registro apuntado por una GenericForeign
        # Key -- la base no puede ordenar por eso sin resolverlas todas, que es
        # justo el N+1 que `LV-106` acaba de sacar de esta pantalla.
        ordering = ["is_resolved", "triggered_at"]
        indexes = [
            models.Index(
                fields=["is_resolved", "is_active"], name="compliance_alert_open_idx"
            ),
            # check_alert_effectiveness runs daily over exactly this pair.
            models.Index(
                fields=["effectiveness_due_date", "effectiveness_verified_at"],
                name="compliance_alert_effect_idx",
            ),
            # generate_alerts dedupes and resolve_related_alerts filters on the
            # watched (type, id) pair.
            models.Index(
                fields=["content_type", "object_id"],
                name="compliance_alert_subject_idx",
            ),
        ]

    def __str__(self):
        entity = self.content_object
        return f"{self.alert_rule.name} · {entity}" if entity else self.alert_rule.name

    def clean(self):
        """LV-372 (F-08): la empresa del objeto es la de la regla.

        Las reglas son **de cada empresa** y la bandeja acota las alertas por la de su regla
        (`alert_rule__tenant_id`): una alerta de la regla de A sobre un objeto de B la vería A con
        datos de B, y B nunca. `generate_alerts` ya sólo vigila los registros de la empresa de la
        regla; esto cierra el mismo hueco para la alta manual, el admin y cualquier import. Un
        modelo que no figura en `FORM_CHOICE_TENANT_PATHS` (global) o un objeto que ya no existe
        no se juzgan acá.
        """
        super().clean()
        if not (self.alert_rule_id and self.content_type_id and self.object_id):
            return
        from apps.core.tenancy import FORM_CHOICE_TENANT_PATHS

        model = self.content_type.model_class()
        if model is None:
            return
        entry = FORM_CHOICE_TENANT_PATHS.get(
            f"{model._meta.app_label}.{model._meta.model_name}"
        )
        if entry is None:
            return
        owner = (
            model._default_manager.filter(pk=self.object_id)
            .values_list(entry[0], flat=True)
            .first()
        )
        if owner is not None and owner != self.alert_rule.tenant_id:
            raise ValidationError(
                {
                    "object_id": _(
                        "The record belongs to a different organization than the alert rule."
                    )
                }
            )

    def _watched_value(self):
        field = self.alert_rule.field_to_watch
        return getattr(self.content_object, field, None)

    @property
    def entity_label(self):
        """Human-readable name of the watched model (not the raw model slug)."""
        model = self.content_type.model_class()
        label = model._meta.verbose_name if model else self.content_type.model
        return str(label).capitalize()

    @property
    def entity_tone_css(self):
        """LV-217: el color de la píldora del tipo de entidad.

        Pedido del usuario: *"lo mismo en alerta, el tipo de entidad"*. Toda la
        columna llevaba el mismo gris, así que había que leer cada píldora para
        saber de qué hablaba la fila.

        Sale de la **misma tabla** que la lista de vencimientos del panel
        (`digest.SUBJECT_TONE_CSS`), y eso es el punto: las dos pantallas nombran
        los mismos tipos, y con dos tablas una se habría desincronizado — es
        exactamente lo que `LV-148` corrigió con la escala de urgencia, que era
        ámbar en el panel y azul en la bandeja.

        Con fallback al gris a propósito: las reglas las configura el usuario, así
        que puede haber una sobre un modelo que la tabla no conozca, y una bandeja
        que revienta por un color sería peor que una píldora sin color.
        """
        from apps.compliance.digest import ENTITY_TONES, SUBJECT_TONE_CSS

        key = f"{self.content_type.app_label}.{self.content_type.model}"
        return SUBJECT_TONE_CSS.get(
            ENTITY_TONES.get(key, "document"), SUBJECT_TONE_CSS["document"]
        )

    @property
    def triggering_date(self):
        """LV-118: la fecha **de la que hablaba esta alerta**, no la de hoy.

        Reemplaza a `watched_date`, que leía el campo del registro en vivo. En
        una alerta abierta las dos coinciden, así que la diferencia sólo se ve
        justo donde importa: **una alerta resuelta informaba el valor actual y
        no el que la disparó**. En producción eso se veía como dos alertas de
        `RPA-5532` activadas el 2026-08-03 y el 2026-08-14 —porque la póliza
        vencía el 2026-08-08— mostrando las dos "vencimiento 2027-08-04", que es
        la fecha que dejó la renovación *después* de resolverlas. O sea que la
        evidencia ISO 10.2 afirmaba que la alerta se levantó por una vigencia
        del año siguiente, que es exactamente lo contrario de lo que pasó.

        El dato correcto ya estaba guardado: `LV-111` congeló `watched_value`
        para no duplicar, y esto es el segundo lector de ese mismo campo. Por
        eso no hizo falta ni migración ni columna nueva.

        `None` cuando la alerta no habla de una fecha, que son dos casos reales:
        una regla puede vigilar un `status` (texto que no parsea como fecha), y
        un valor ausente al crearla se guarda vacío.
        """
        if not self.watched_value:
            return None
        try:
            return date.fromisoformat(self.watched_value)
        except ValueError:
            return None

    # LV-118: la severidad **se deriva**, no se edita. El análisis de la bandeja
    # (docs/dev/analisis-alertas-2026-08-14.md §5) lo recomienda explícitamente:
    # un campo que alguien debe mantener se desactualiza y miente, y el dato ya
    # se conoce. Las clases son de Bootstrap y bajan de intensidad con el tramo:
    # lo vencido grita, lo de 2027 no.
    #
    # LV-148: la tabla se movió a `digest.py`, junto a `bucket_for`, que es el
    # dueño de los cortes. El panel pintaba el mismo tramo con otros colores —
    # `due_30` llegó a ser azul acá y ámbar allá—, y dos tablas para una escala es
    # cómo una de las dos se queda atrás. Se lee con import diferido dentro de
    # `urgency_css`, porque `digest` importa de este módulo.

    @property
    def urgency(self):
        """LV-118: el tramo de urgencia del vencimiento congelado.

        Los **mismos cortes que el digest diario** (`bucket_for`), a propósito:
        dos pantallas que cuentan lo mismo con tramos distintos son dos
        versiones de la verdad, y esta app ya paga bastante por mantener una.
        El import es local porque `digest` importa de este módulo.

        `later` es el tramo que el digest no necesita y esta pantalla sí: el
        digest sólo mira 30 días hacia adelante, mientras que acá vive también
        el historial, y una alerta resuelta puede apuntar a una vigencia de
        2027. Sin él, `bucket_for` devuelve `None` y esa fila quedaría sin
        insignia justo después de haber sido resuelta con éxito.
        """
        from apps.compliance.digest import bucket_for

        expiry = self.triggering_date
        if expiry is None:
            return None
        return bucket_for(expiry, timezone.localdate()) or "later"

    @property
    def urgency_css(self):
        from apps.compliance.digest import BUCKET_BADGE_CSS

        return BUCKET_BADGE_CSS.get(self.urgency, "bg-secondary-subtle")

    @property
    def urgency_level(self):
        """UX-07: el nivel de severidad a secas, para el borde de la fila.

        Se **deriva** del mismo mapa que la insignia en vez de declarar un
        segundo: dos mapas es cómo el borde y la píldora de la misma fila
        terminan diciendo cosas distintas el día que alguien mueve un corte.

        Devuelve cadena vacía cuando el tramo no está mapeado, y el borde
        entonces no se dibuja -- que es lo correcto: sin fecha congelada no hay
        urgencia que mostrar.
        """
        from apps.compliance.digest import BUCKET_BADGE_CSS

        return BUCKET_BADGE_CSS.get(self.urgency, "").removeprefix("sev-")

    def _derive_assigned_operator(self):
        """Best-effort responsible operator for the follow-up task.

        The schema only lets us resolve an Operator when the watched entity
        *is* an Operator or exposes one (e.g. Qualification.operator). The
        cost-center path the roadmap mentions is not usable here because
        CostCenter.responsible is free text, not an FK, so those cases stay
        unassigned on purpose.
        """
        from apps.registry.models import Operator

        obj = self.content_object
        if isinstance(obj, Operator):
            return obj
        candidate = getattr(obj, "operator", None)
        return candidate if isinstance(candidate, Operator) else None

    def _follow_up_priority(self):
        value = self._watched_value()
        if not isinstance(value, date):
            return "medium"
        # Prioridad = tramo de urgencia: vencido es critico, el tramo mas
        # urgente es alto, el resto medio (LV-428: sin corte propio).
        bucket = urgency_bucket((value - timezone.localdate()).days)
        if bucket == "overdue":
            return "critical"
        if bucket == URGENCY_BUCKETS[0][0]:
            return "high"
        return "medium"

    def linked_task(self):
        """Return the active Kanban task spawned from this alert, if any."""
        alert_ct = ContentType.objects.get_for_model(Alert)
        return KanbanTask.objects.filter(
            source_content_type=alert_ct, source_object_id=self.pk, is_active=True
        ).first()

    def _default_board_and_stage(self):
        """Fallback destination when the rule has no explicit target.

        Used by the manual "create follow-up task" action so the operator gets
        a one-click flow instead of a board/stage picker: the compliance board
        seeded by `init_dgac_board` is the intended home for these tasks.
        Returns (board, stage) or (None, None) when no usable board exists.
        """
        board = (
            KanbanBoard.objects.filter(name=DGAC_BOARD_NAME, is_active=True).first()
            or KanbanBoard.objects.filter(is_active=True).order_by("created_at").first()
        )
        if board is None:
            return None, None
        stage = board.stages.filter(is_active=True).order_by("order").first()
        return (board, stage) if stage is not None else (None, None)

    def ensure_follow_up_task(self, allow_default_board=False):
        """Create (idempotently) the Kanban task linked to this alert.

        Returns the task, or None if no destination can be resolved. Safe to
        call repeatedly: a second call returns the existing task instead of
        creating a duplicate (B1.8).

        `allow_default_board=True` (the manual action) falls back to the
        compliance board when the rule has no target configured; automatic
        generation stays opt-in via the rule's create_kanban_task flag.
        """
        rule = self.alert_rule
        board, stage = rule.target_board, rule.target_stage
        if not (
            rule.create_kanban_task and rule.target_board_id and rule.target_stage_id
        ):
            if not allow_default_board:
                return None
            board, stage = self._default_board_and_stage()
            if board is None:
                return None
        existing = self.linked_task()
        if existing is not None:
            return existing
        watched = self._watched_value()
        due_date = watched if isinstance(watched, date) else None
        return KanbanTask.objects.create(
            board=board,
            stage=stage,
            title=f"{rule.name}: {self.content_object}",
            description=self.message,
            due_date=due_date,
            priority=self._follow_up_priority(),
            assigned_to=self._derive_assigned_operator(),
            source_object=self,
        )

    @transaction.atomic
    def resolve(self, reason="", track_effectiveness=True, kind="", source=None):
        """Mark the alert resolved and close its linked task (B1.6).

        Moves the linked task (if any, and not already there) to the board's
        first stage whose status_type is 'completed'. Returns the moved task
        so the caller can record it in the audit trail, or None if nothing
        moved.

        Atomic: the alert flag and the task move are one fact. A crash between
        the two saves left a resolved alert with its task still open -- the
        exact desynchronisation the alert-task link exists to prevent.

        `reason` (R6.2, ISO 10.2's root cause on record) is optional here --
        the automatic callers (resolve_open_alerts_for, resolve_related_alerts,
        R6.1's task-completion signal) have no human to ask. AlertResolveForm
        is what actually requires it for the one manual "Resolve" button.
        """
        self.is_resolved = True
        self.resolved_at = timezone.now()
        self.resolution_reason = reason
        # LV-675: quién (si hay petición), cómo y con qué registro se cerró.
        self.resolution_kind = kind
        self.resolved_by = current_actor()
        self.resolution_source = source
        # R7.6: the clock for "did this actually work?" starts here, for every
        # caller including the automatic ones. An automatic close (a renewed
        # expiry date, a completed maintenance) is still a corrective action
        # whose effect the norm expects someone to confirm.
        #
        # LV-369: `track_effectiveness=False` para el cierre de quien salió de la
        # empresa: no hay acción correctiva cuya eficacia verificar, y el reloj
        # abriría una verificación pendiente por cada alerta de esa persona.
        if track_effectiveness:
            self.start_effectiveness_clock()
        task = self.linked_task()
        completed_stage = None
        if task is not None:
            completed_stage = (
                task.board.stages.filter(status_type="completed", is_active=True)
                .order_by("order")
                .first()
            )
        moved = (
            task is not None
            and completed_stage is not None
            and task.stage_id != completed_stage.pk
        )
        # Recorded before the move, so reopen() can put the task back exactly
        # where it was instead of guessing a stage.
        self.resolved_from_stage = task.stage if moved else None
        self.save(
            update_fields=[
                "is_resolved",
                "resolved_at",
                "resolution_reason",
                "resolution_kind",
                "resolved_by",
                "resolution_source_type",
                "resolution_source_id",
                "resolved_from_stage",
                "effectiveness_due_date",
                "updated_at",
            ]
        )
        if not moved:
            return None
        task.stage = completed_stage
        task.save(update_fields=["stage", "updated_at"])
        return task

    @transaction.atomic
    def reopen(self):
        """Undo a resolution and send the linked task back (B1.6, inverse).

        Resolving is one click and easy to hit by mistake, so it has to be
        reversible. Returns the task that moved back, or None when nothing did.

        The task returns to the stage recorded at resolve time. When that stage
        is gone -- or the alert was resolved before this was tracked -- it falls
        back to the first stage that is not a completed one, which is the
        closest honest guess.
        """
        if not self.is_resolved:
            return None

        self.is_resolved = False
        self.resolved_at = None
        self.resolution_reason = ""
        self.resolution_kind = ""
        self.resolved_by = None
        self.resolution_source = None
        # R7.6: reopening *is* the answer to "did it work?" -- no. The pending
        # verification goes with it; the alert is open again and will get its
        # own new due date when it is next resolved.
        self.clear_effectiveness()
        origin = self.resolved_from_stage
        self.resolved_from_stage = None
        self.save(
            update_fields=[
                "is_resolved",
                "resolved_at",
                "resolution_reason",
                "resolution_kind",
                "resolved_by",
                "resolution_source_type",
                "resolution_source_id",
                "resolved_from_stage",
                "effectiveness_due_date",
                "effectiveness_verified_at",
                "effectiveness_verified_by",
                "effectiveness_note",
                "updated_at",
            ]
        )

        task = self.linked_task()
        if task is None:
            return None
        target = origin if origin is not None and origin.is_active else None
        if target is None:
            target = (
                task.board.stages.filter(is_active=True)
                .exclude(status_type="completed")
                .order_by("order")
                .first()
            )
        if target is None or task.stage_id == target.pk:
            return None
        task.stage = target
        task.save(update_fields=["stage", "updated_at"])
        return task

    def effectiveness_subject_is_closed(self):
        """For an alert, the corrective action is taken once it is resolved.
        Verifying an open one would attest to the effectiveness of an action
        nobody has taken."""
        return self.is_resolved


class NonConformity(EffectivenessVerificationMixin, BaseModel):
    """R7.6: a reflight, a rejected survey or an incident, on record (ISO 10.2).

    **Deliberately not an Alert.** `AlertRule` watches "this date expires in N
    days"; a reflight is not that, and forcing it through that engine would
    repeat the mistake R5.1 already avoided. What the two share is the
    effectiveness follow-up, which is why that lives in a mixin rather than in
    either model.

    The source object is a GFK (`Document` and `Alert` already use the pattern)
    because the origin can be a deliverable, a maintenance record, a flight --
    or nothing at all, for a finding that came out of an audit.

    Reporting to the DGAC is two plain fields rather than a workflow: for an
    incident that legally requires notification, "reported on this date with
    this reference" *is* the evidence an auditor asks for. Whether a given
    incident requires it is a regulatory question nobody has answered yet, so
    this records the fact and does not gate on it.
    """

    # El origen es **dónde apareció** la no conformidad, no por qué ocurrió: eso
    # es la causa raíz, que va aparte. Los cuatro primeros son los originales de
    # R7.6; los demás se agregaron el 2026-08-20 porque la lista corta obligaba a
    # meter en "Incidente" cosas que no lo son -- un documento que se dejó
    # vencer, un reclamo que no llegó a rechazo, una falla de equipo sin evento
    # de vuelo-- y con eso el campo dejaba de servir para agrupar nada.
    SOURCE_REFLIGHT = "reflight"
    SOURCE_REJECTED_DELIVERABLE = "rejected_deliverable"
    SOURCE_INCIDENT = "incident"
    SOURCE_AUDIT_FINDING = "audit_finding"
    SOURCE_CLIENT_COMPLAINT = "client_complaint"
    SOURCE_EXPIRED_DOCUMENT = "expired_document"
    SOURCE_EQUIPMENT_FAILURE = "equipment_failure"
    SOURCE_PROCEDURE_DEVIATION = "procedure_deviation"
    SOURCE_FIELD_OBSERVATION = "field_observation"
    SOURCE_EXTERNAL_CONDITION = "external_condition"
    SOURCE_CHOICES = [
        (SOURCE_REFLIGHT, _("Reflight")),
        (SOURCE_REJECTED_DELIVERABLE, _("Rejected deliverable")),
        (SOURCE_CLIENT_COMPLAINT, _("Client complaint")),
        (SOURCE_INCIDENT, _("Incident or accident")),
        (SOURCE_EQUIPMENT_FAILURE, _("Equipment failure")),
        (SOURCE_PROCEDURE_DEVIATION, _("Procedure deviation")),
        (SOURCE_EXPIRED_DOCUMENT, _("Expired or missing document")),
        (SOURCE_FIELD_OBSERVATION, _("Field observation")),
        (SOURCE_AUDIT_FINDING, _("Audit finding")),
        (SOURCE_EXTERNAL_CONDITION, _("External condition")),
    ]

    # **La causa raíz, en categorías y en prosa.** El texto libre ya estaba y se
    # queda: es lo que un auditor lee. La categoría se agrega para lo que el
    # texto libre no permite -- contar. Sin ella, "¿de qué se repiten nuestras no
    # conformidades?" solo se responde leyendo todas, una por una, y por eso no
    # se responde nunca.
    #
    # Las categorías son las seis clásicas del análisis causal, dichas como se
    # dicen en una operación aérea, más "sin determinar", que es un estado real:
    # una no conformidad recién abierta no tiene causa todavía, y obligar a
    # elegir una produce categorías inventadas.
    CAUSE_UNDETERMINED = "undetermined"
    CAUSE_PERSON = "person"
    CAUSE_PROCEDURE = "procedure"
    CAUSE_EQUIPMENT = "equipment"
    CAUSE_MATERIAL = "material"
    CAUSE_ENVIRONMENT = "environment"
    CAUSE_PLANNING = "planning"
    CAUSE_INFORMATION = "information"
    ROOT_CAUSE_CATEGORY_CHOICES = [
        (CAUSE_UNDETERMINED, _("Not yet determined")),
        (CAUSE_PERSON, _("Person or competence")),
        (CAUSE_PROCEDURE, _("Procedure or instruction")),
        (CAUSE_EQUIPMENT, _("Equipment or tooling")),
        (CAUSE_MATERIAL, _("Material or supply")),
        (CAUSE_ENVIRONMENT, _("Environment or conditions")),
        (CAUSE_PLANNING, _("Planning or management")),
        (CAUSE_INFORMATION, _("Information or data")),
    ]

    STATUS_OPEN = "open"
    STATUS_CLOSED = "closed"
    # Under a context: the bare "Closed" msgid is already the contract status
    # ("Cerrado", masculine, agreeing with *contrato*), and reusing it renders
    # "Cerrado" next to *no conformidad*, which is feminine in Spanish. Same
    # mechanism LV-61 needed for "Registry".
    STATUS_CHOICES = [
        (STATUS_OPEN, pgettext_lazy("non-conformity status", "Open")),
        (STATUS_CLOSED, pgettext_lazy("non-conformity status", "Closed")),
    ]

    title = models.CharField(max_length=200)
    source = models.CharField(max_length=30, choices=SOURCE_CHOICES)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN
    )
    cost_center = models.ForeignKey(
        "registry.CostCenter",
        on_delete=models.PROTECT,
        related_name="non_conformities",
        null=True,
        blank=True,
    )
    # The origin object, when there is one. SET_NULL semantics by hand: a GFK
    # has no on_delete, so both parts are nullable and a vanished origin leaves
    # the finding standing rather than deleting the evidence with it.
    content_type = models.ForeignKey(
        ContentType, on_delete=models.SET_NULL, null=True, blank=True
    )
    object_id = models.UUIDField(null=True, blank=True)
    content_object = GenericForeignKey("content_type", "object_id")

    description = models.TextField()
    # Empty until someone investigates. ISO 10.2 wants the root cause on
    # record, but demanding it at creation would push people to write "pending"
    # -- which is worse than an empty field, because it looks answered.
    root_cause = models.TextField(blank=True)
    # Arranca "sin determinar" a propósito: una no conformidad recién abierta no
    # tiene causa, y un valor por defecto que aparente análisis es peor que uno
    # que admite no haberlo hecho todavía.
    root_cause_category = models.CharField(
        max_length=20,
        choices=ROOT_CAUSE_CATEGORY_CHOICES,
        default=CAUSE_UNDETERMINED,
    )
    corrective_action = models.TextField(blank=True)
    detected_on = models.DateField(default=date.today)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reported_to_dgac_at = models.DateField(null=True, blank=True)
    dgac_report_reference = models.CharField(max_length=100, blank=True)
    # `UX-14`: mismo campo y mismo criterio que en `Alert` — a un `User`, porque
    # quien analiza una no conformidad y escribe su causa raíz es alguien con
    # permiso en la aplicación, no necesariamente alguien que vuela.
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_nonconformities",
        verbose_name=_("Owner"),
    )

    # LV-461: hechos del incidente. Todos opcionales y solo con
    # `source=incident`. `injuries`/`property_damage` nulos significan
    # «Pendiente» (no se sabe), distinto de «No». El equipo y el piloto son una
    # fila de la flota/padrón **o** un texto libre cuando son externos: no se
    # crea una `Aircraft` ni un `Operator` para algo que no es de la flota.
    occurred_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)
    injuries = models.BooleanField(null=True, blank=True)
    property_damage = models.BooleanField(null=True, blank=True)
    aircraft = models.ForeignKey(
        "registry.Aircraft",
        on_delete=models.PROTECT,
        related_name="incidents",
        null=True,
        blank=True,
    )
    external_aircraft = models.CharField(max_length=150, blank=True)
    pilot = models.ForeignKey(
        "registry.Operator",
        on_delete=models.PROTECT,
        related_name="incidents",
        null=True,
        blank=True,
    )
    external_pilot = models.CharField(max_length=150, blank=True)
    written_report_on = models.DateField(null=True, blank=True)

    INCIDENT_ONLY_FIELDS = (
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

    class Meta:
        verbose_name = _("non-conformity")
        verbose_name_plural = _("non-conformities")
        ordering = ["-detected_on", "-created_at"]
        indexes = [
            models.Index(fields=["status", "source"], name="compliance_nc_status_idx"),
            models.Index(
                fields=["content_type", "object_id"], name="compliance_nc_origin_idx"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~(
                    models.Q(aircraft__isnull=False) & ~models.Q(external_aircraft="")
                ),
                name="compliance_nc_aircraft_xor_external",
            ),
            models.CheckConstraint(
                condition=~(
                    models.Q(pilot__isnull=False) & ~models.Q(external_pilot="")
                ),
                name="compliance_nc_pilot_xor_external",
            ),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        errors = {}
        if self.source != self.SOURCE_INCIDENT:
            for name in self.INCIDENT_ONLY_FIELDS:
                attr = name + "_id" if name in ("aircraft", "pilot") else name
                if getattr(self, attr) not in (None, ""):
                    errors[name] = _(
                        "Only an incident or accident can carry incident facts."
                    )
        if self.aircraft_id and self.external_aircraft:
            errors["external_aircraft"] = _(
                "Choose an aircraft from the fleet or describe an external one, not both."
            )
        if self.pilot_id and self.external_pilot:
            errors["external_pilot"] = _(
                "Choose a pilot from the roster or write an external one, not both."
            )
        tenant_id = self.cost_center.tenant_id if self.cost_center_id else None
        if tenant_id is not None:
            if self.aircraft_id and self.aircraft.tenant_id != tenant_id:
                errors["aircraft"] = _(
                    "The aircraft belongs to another company than the cost center."
                )
            if self.pilot_id and self.pilot.tenant_id != tenant_id:
                errors["pilot"] = _(
                    "The pilot belongs to another company than the cost center."
                )
        self._check_dates(errors)
        self._check_closed_analysis(errors)
        if errors:
            raise ValidationError(errors)

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("nonconformity-detail", kwargs={"pk": self.pk})

    def _check_dates(self, errors):
        changed = changed_fields(self, "detected_on", "reported_to_dgac_at")
        if (
            "detected_on" in changed
            and self.detected_on
            and self.detected_on > timezone.localdate()
        ):
            errors["detected_on"] = _("The detection date cannot be in the future.")
        if (
            changed
            and self.detected_on
            and self.reported_to_dgac_at
            and self.reported_to_dgac_at < self.detected_on
        ):
            errors["reported_to_dgac_at"] = _(
                "The report to the DGAC cannot be before the detection."
            )

    def _check_closed_analysis(self, errors):
        """A closed finding keeps the cause and the action that closed it."""
        if self._state.adding or self.status != self.STATUS_CLOSED:
            return
        for name in changed_fields(self, "root_cause", "corrective_action"):
            if not getattr(self, name).strip():
                errors[name] = _(
                    "A closed finding cannot lose its root cause or corrective action."
                )

    def effectiveness_subject_is_closed(self):
        return self.status == self.STATUS_CLOSED

    @property
    def can_close(self):
        """ISO 10.2 asks for the root cause *and* the action taken. Closing
        without them would file a finding as handled while recording neither
        what caused it nor what was done -- the exact gap R6.2 closed for
        alerts."""
        return bool(self.root_cause.strip() and self.corrective_action.strip())

    def close(self, *, user=None):
        if not self.can_close:
            return False
        self.status = self.STATUS_CLOSED
        self.closed_at = timezone.now()
        self.closed_by = user
        self.start_effectiveness_clock()
        self.save(
            update_fields=[
                "status",
                "closed_at",
                "closed_by",
                "effectiveness_due_date",
                "updated_at",
            ]
        )
        return True

    def reopen(self):
        """Reopening is the answer to "did it work?" -- no."""
        self.status = self.STATUS_OPEN
        self.closed_at = None
        self.closed_by = None
        self.clear_effectiveness()
        self.save(
            update_fields=[
                "status",
                "closed_at",
                "closed_by",
                "effectiveness_due_date",
                "effectiveness_verified_at",
                "effectiveness_verified_by",
                "effectiveness_note",
                "updated_at",
            ]
        )


class Deliverable(BaseModel):
    """R7.4: quality control of what the survey produced (ISO 9001 8.5.1/8.6).

    AeroControl covers *permission to fly* and *the record that it flew*; this
    is the missing third thing -- **whether what was delivered is fit for use**.

    It does **not** store the product. Point clouds and orthophotos live in the
    processing pipeline and on `Z:`; what an auditor asks to see is the metrics
    and the validation signature, so that is what this holds.

    Anchored to `CostCenter` (the contract, always present) with an optional
    M2M to `FlightPermission`: a real deliverable can span several flights and
    several permits, and a permit may produce none, so a single FK to the
    permit would misrepresent both cases.

    **Acceptance is derived, never declared.** The thresholds live on the
    contract (`CostCenter.required_gsd_cm` and friends); this compares against
    them. A contract with no thresholds set has no gate, and the deliverable
    records its metrics without claiming a verdict -- which is what lets this
    ship before the negotiated numbers are known.

    Tenancy derives through `cost_center` (ADR-0001), so no own tenant FK.
    """

    STATUS_DRAFT = "draft"
    STATUS_VALIDATED = "validated"
    STATUS_RELEASED = "released"
    STATUS_REJECTED = "rejected"
    STATUS_CHOICES = [
        (STATUS_DRAFT, _("Draft")),
        (STATUS_VALIDATED, _("Validated")),
        (STATUS_RELEASED, _("Released")),
        (STATUS_REJECTED, _("Rejected")),
    ]

    title = models.CharField(max_length=200)
    cost_center = models.ForeignKey(
        "registry.CostCenter",
        on_delete=models.PROTECT,
        related_name="deliverables",
    )
    flight_permissions = models.ManyToManyField(
        "operations.FlightPermission",
        blank=True,
        related_name="deliverables",
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT
    )

    # Achieved metrics. All optional: a deliverable is created when the survey
    # is processed and the numbers arrive from the pipeline afterwards.
    gsd_achieved_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    # Horizontal and vertical are accepted against different thresholds -- a
    # single combined RMSE cannot support the decision.
    rmse_xy_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    rmse_z_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    # An RMSE computed over the same points used to fit the model is not an
    # independent check. Keeping control points and check points apart is what
    # makes the number defensible in front of an auditor.
    gcp_count = models.PositiveIntegerField(null=True, blank=True)
    checkpoint_count = models.PositiveIntegerField(null=True, blank=True)
    coverage_pct = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )
    overlap_pct = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True
    )

    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    validated_at = models.DateTimeField(null=True, blank=True)
    # The thresholds in force when this was validated, copied here on purpose.
    # Renegotiating a contract must not silently rewrite the verdict of work
    # already accepted -- same criterion as `purpose_legacy` in R3.1.
    applied_required_gsd_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, editable=False
    )
    applied_max_rmse_xy_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, editable=False
    )
    applied_max_rmse_z_cm = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, editable=False
    )
    # A release that goes out below the agreed criteria has to be a decision
    # someone signed, not a silent override -- see `can_release` below.
    release_waiver_reason = models.TextField(blank=True)

    class Meta:
        verbose_name = _("deliverable")
        verbose_name_plural = _("deliverables")
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["cost_center", "status"], name="compliance_deliv_cc_idx"
            )
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        from django.urls import reverse

        return reverse("deliverable-detail", kwargs={"pk": self.pk})

    #: Once validated or released, the signature covers what is written.
    EDITABLE_STATUSES = frozenset({STATUS_DRAFT, STATUS_REJECTED})
    SIGNED_FIELDS = (
        "title",
        "cost_center",
        "gsd_achieved_cm",
        "rmse_xy_cm",
        "rmse_z_cm",
        "gcp_count",
        "checkpoint_count",
        "coverage_pct",
        "overlap_pct",
        "notes",
    )

    @property
    def is_editable(self):
        return self.status in self.EDITABLE_STATUSES

    def clean(self):
        super().clean()
        changed = changed_fields(self, *self.SIGNED_FIELDS, "status")
        errors = {}
        for name in ("gsd_achieved_cm", "rmse_xy_cm", "rmse_z_cm"):
            value = getattr(self, name)
            if name in changed and value is not None and value < 0:
                errors[name] = _("This value cannot be negative.")
        for name in ("coverage_pct", "overlap_pct"):
            value = getattr(self, name)
            if name in changed and value is not None and not 0 <= value <= 100:
                errors[name] = _("Enter a percentage between 0 and 100.")
        if (
            not self._state.adding
            and not self.is_editable
            and "status" not in changed
            and changed
        ):
            errors[NON_FIELD_ERRORS] = _(
                "A validated or released deliverable cannot be edited."
            )
        if errors:
            raise ValidationError(errors)

    def _thresholds(self):
        """The thresholds to judge against: the frozen ones once validated,
        the contract's current ones before that."""
        if self.validated_at is not None:
            return (
                self.applied_required_gsd_cm,
                self.applied_max_rmse_xy_cm,
                self.applied_max_rmse_z_cm,
            )
        return (
            self.cost_center.required_gsd_cm,
            self.cost_center.max_rmse_xy_cm,
            self.cost_center.max_rmse_z_cm,
        )

    def acceptance_checks(self):
        """[(label, achieved, threshold, passed), ...] for each criterion the
        contract defines and this deliverable has a measurement for.

        A criterion with no threshold, or no measurement, is left out entirely
        rather than counted as passed: "not assessed" and "meets" are different
        statements, and merging them is how a gate quietly stops gating.
        """
        required_gsd, max_xy, max_z = self._thresholds()
        candidates = [
            # GSD is a resolution: *smaller is better*, so achieving less than
            # or equal to what was required is the pass condition -- the same
            # direction as the RMSE limits, which is why one comparison works
            # for all three.
            (_("GSD (cm)"), self.gsd_achieved_cm, required_gsd),
            (_("Horizontal RMSE (cm)"), self.rmse_xy_cm, max_xy),
            (_("Vertical RMSE (cm)"), self.rmse_z_cm, max_z),
        ]
        return [
            (label, achieved, threshold, achieved <= threshold)
            for label, achieved, threshold in candidates
            if achieved is not None and threshold is not None
        ]

    @property
    def meets_acceptance_criteria(self):
        """True/False, or **None when nothing could be assessed**.

        None is not a failure: it means the contract set no thresholds, or the
        metrics have not arrived yet. Rendering it as a failure would flag
        every deliverable of every contract that has not negotiated criteria.
        """
        checks = self.acceptance_checks()
        if not checks:
            return None
        return all(passed for *_rest, passed in checks)

    @property
    def can_release(self):
        """Whether releasing is allowed as things stand.

        Blocked only on a *measured* failure. An unassessed deliverable
        (`None`) releases freely: with no agreed criteria there is nothing to
        enforce, and inventing one here would be a gate nobody agreed to.
        Overriding a real failure needs `release_waiver_reason` -- the same
        shape as R2.4's document gate, one step from a hard block to a signed
        exception.
        """
        if self.meets_acceptance_criteria is False:
            return bool(self.release_waiver_reason.strip())
        return True

    def validate_quality(self, *, user=None):
        """Sign the internal validation and freeze the thresholds applied."""
        self.status = self.STATUS_VALIDATED
        self.validated_by = user
        self.validated_at = timezone.now()
        self.applied_required_gsd_cm = self.cost_center.required_gsd_cm
        self.applied_max_rmse_xy_cm = self.cost_center.max_rmse_xy_cm
        self.applied_max_rmse_z_cm = self.cost_center.max_rmse_z_cm
        self.save(
            update_fields=[
                "status",
                "validated_by",
                "validated_at",
                "applied_required_gsd_cm",
                "applied_max_rmse_xy_cm",
                "applied_max_rmse_z_cm",
                "updated_at",
            ]
        )
