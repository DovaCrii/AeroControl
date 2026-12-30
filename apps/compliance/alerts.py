"""Resolve open alerts pointing at an arbitrary watched record.

`Document.resolve_related_alerts` closes a document's alerts when a new version
supersedes it; the same shape is needed when a maintenance record is completed
(LV-26) so its "open maintenance" alert clears without a manual step. This is
that logic, generic over the watched object.
"""

from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.db.models import Exists, OuterRef, Q, Subquery
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Alert, AlertRule, Document
from .series import AIRCRAFT_SERIES_CODES, pick_current
from .watchables import canonical_entity_type


def resolve_open_alerts_for(obj, reason, kind=Alert.KIND_COMPLETED):
    """Resolve every open alert whose subject is `obj`. Returns the count.

    Each is closed via Alert.resolve(), so any linked Kanban task closes too.
    """
    content_type = ContentType.objects.get_for_model(obj)
    open_alerts = Alert.objects.filter(
        content_type=content_type,
        object_id=obj.pk,
        is_resolved=False,
        is_active=True,
    )
    resolved = 0
    for alert in open_alerts:
        alert.resolve(reason=reason, kind=kind, source=obj)
        resolved += 1
    return resolved


def resolve_expiry_alerts_for(obj, reason, source=None):
    """LV-325: cierra los avisos de vencimiento abiertos de `obj`, con motivo.

    Son los de las reglas que vigilan `valid_until` del permiso -- la de 30 días
    y la cadena de renovación de 45 (`LV-226`). Se cierran por el campo vigilado
    y no por el nombre ni por los días: el nombre de una regla se edita en la
    interfaz y los días también, pero lo que la hace «aviso de vencimiento» es
    el campo. Cualquier otra alerta del mismo permiso queda como estaba.

    Usa `Alert.resolve()`, el mismo cierre de siempre, así que la tarjeta del
    tablero enlazada se cierra también. Devuelve la cantidad cerrada.
    """
    content_type = ContentType.objects.get_for_model(obj)
    open_alerts = Alert.objects.filter(
        content_type=content_type,
        object_id=obj.pk,
        is_resolved=False,
        is_active=True,
        alert_rule__field_to_watch="valid_until",
    ).select_related("alert_rule")
    resolved = 0
    for alert in open_alerts:
        alert.resolve(reason=reason, kind=Alert.KIND_RENEWAL, source=source)
        resolved += 1
    return resolved


def finished_permit_ids(today=None):
    """LV-476: permisos que ya no son trabajo pendiente de nadie (subconsulta de pks).

    Tres caminos al mismo hecho, y por eso una sola definición que comparten el
    motor, el cierre nocturno y la lista de vencimientos del panel:

    * **estado terminal** (`TERMINAL_STATUSES`: rechazado, completado, caducado);
    * **de una faena sin operación** (cerrada, que no vuela o archivada), la misma
      definición que la cobertura y el informe (`operating_cost_centers`, LV-266);
    * **reemplazado**: su vigencia ya pasó y **otro** permiso aprobado de la misma
      faena cubre hoy. El viejo sigue `approved` hasta que `expire_permissions` lo
      cierre de noche, y en ese intervalo (o si ese trabajo no corrió) aparecía
      «Atrasado» al lado del vigente.

    No mira `is_active`: un permiso archivado también deja de ser trabajo.
    """
    from apps.operations.models import FlightPermission
    from apps.registry.selectors import operating_cost_centers

    today = today or timezone.localdate()
    covering = FlightPermission.objects.filter(
        is_active=True,
        status=FlightPermission.STATUS_APPROVED,
        cost_center_id=OuterRef("cost_center_id"),
        valid_from__lte=today,
        valid_until__gte=today,
    ).exclude(pk=OuterRef("pk"))
    return FlightPermission.objects.filter(
        Q(status__in=FlightPermission.TERMINAL_STATUSES)
        | ~Q(cost_center__in=operating_cost_centers())
        | Q(Q(valid_until__lt=today) & Q(Exists(covering)))
    ).values("pk")


def redundant_document_ids(today=None):
    """LV-476: documentos cuyo aviso no aporta nada (subconsulta de pks).

    * **Cuelgan de un permiso ya terminado o reemplazado** (`finished_permit_ids`),
      o de otro registro en estado terminal (una aeronave dada de baja).
    * **Repiten el vencimiento de su permiso.** Al subir una carta del mandante o
      la autorización a un permiso, la fecha se toma del propio permiso
      (`LV-297`/`LV-299`), así que cada permiso producía **tres filas** para un
      solo hecho: el permiso y sus dos cartas, con la misma fecha. El aviso es el
      del permiso. Un documento de permiso con una fecha **distinta** (un seguro
      propio, por ejemplo) sí conserva el suyo.
    """
    from apps.compliance.reports import ALERT_COST_CENTER_PATHS
    from apps.compliance.watchables import resolve_model, terminal_statuses
    from apps.operations.models import FlightPermission

    permit_ct = ContentType.objects.get_for_model(FlightPermission)
    scope = Q(content_type=permit_ct, object_id__in=finished_permit_ids(today))
    scope |= Q(
        content_type=permit_ct,
        expiry_date=Subquery(
            FlightPermission.objects.filter(pk=OuterRef("object_id")).values(
                "valid_until"
            )[:1]
        ),
    )
    for label in ALERT_COST_CENTER_PATHS:
        model = resolve_model(label)
        statuses = terminal_statuses(model) if model is not None else None
        if not statuses or model is FlightPermission:
            continue
        if not any(f.name == "status" for f in model._meta.fields):
            continue
        scope |= Q(
            content_type=ContentType.objects.get_for_model(model),
            object_id__in=model.objects.filter(status__in=statuses).values("pk"),
        )
    return Document.objects.filter(scope).values("pk")


def _current_series_documents():
    """Los documentos vigentes de las series de aeronave (`series.py`)."""
    from apps.registry.models import Aircraft

    return Document.objects.filter(
        content_type=ContentType.objects.get_for_model(Aircraft),
        doc_type__code__in=AIRCRAFT_SERIES_CODES,
        is_active=True,
        is_current_version=True,
    )


def _siblings():
    """Otros documentos de la misma serie y aeronave que el de la consulta exterior."""
    return _current_series_documents().filter(
        object_id=OuterRef("object_id"),
        doc_type__code=OuterRef("doc_type__code"),
    )


def renewed_series_document_ids(today=None):
    """LV-676: vencidos que su serie ya renovó; `series.without_renewed` en subconsulta."""
    today = today or timezone.localdate()
    in_force = _siblings().filter(
        Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
    )
    return (
        _current_series_documents()
        .filter(Exists(in_force), expiry_date__lt=today)
        .values("pk")
    )


def superseded_series_document_ids(today=None):
    """LV-676: aún vigentes, pero otro de la serie llega más lejos.

    La resolución de la JAC queda fuera: dos vigentes a la vez pueden ser una
    ampliación de cobertura (la que de verdad reemplaza se marca como historial al
    confirmarla), así que su aviso sólo se cierra cuando vence.
    """
    from apps.registry.insurance import JAC_APPROVAL_CODE

    today = today or timezone.localdate()
    further = _siblings().filter(
        Q(expiry_date__isnull=True) | Q(expiry_date__gt=OuterRef("expiry_date"))
    )
    return (
        _current_series_documents()
        .filter(Exists(further), expiry_date__gte=today)
        .exclude(doc_type__code=JAC_APPROVAL_CODE)
        .values("pk")
    )


def covered_series_document_ids(today=None):
    """LV-676: documentos de serie cuyo aviso ya cubre otro (subconsulta de pks)."""
    return Document.objects.filter(
        Q(pk__in=renewed_series_document_ids(today))
        | Q(pk__in=superseded_series_document_ids(today))
    ).values("pk")


def close_covered_series_alerts(alerts, track_effectiveness=True):
    """Cierra alertas de documentos cubiertos, nombrando el vigente de su serie."""
    closed = 0
    for alert in list(alerts):
        document = alert.content_object
        source = pick_current(
            list(
                _current_series_documents().filter(
                    object_id=document.object_id, doc_type_id=document.doc_type_id
                )
            )
        )
        alert.resolve(
            reason=_("Newer document of the same series (automatic closure)"),
            kind=Alert.KIND_SERIES,
            source=source,
            track_effectiveness=track_effectiveness,
        )
        closed += 1
    return closed


# LV-677: de quién cuelga cada registro vigilado; archivar al padre lo deja sin trabajo.
ARCHIVE_PARENTS = {
    "registry.qualification": "operator",
    "registry.knowledgeassessment": "operator",
    "maintenance.maintenancerecord": "aircraft",
    "compliance.missionreview": "cost_center",
    "compliance.monthlycompliancereview": "cost_center",
}


def _record_models():
    """Los modelos vigilables y la faena, que son lo que lleva documentos."""
    from apps.registry.models import CostCenter

    from .watchables import WATCHABLE_MODELS, resolve_model

    models = [resolve_model(key) for key in WATCHABLE_MODELS]
    return [m for m in models if m is not None and m is not Document] + [CostCenter]


def archived_ids(model):
    """Pks de `model` archivados, o cuyo padre lo está (subconsulta)."""
    condition = Q(is_active=False)
    parent = ARCHIVE_PARENTS.get(model._meta.label_lower)
    if parent:
        condition |= Q(**{f"{parent}__is_active": False})
    return model._default_manager.filter(condition).values("pk")


def documents_of_archived_records():
    """Documentos que cuelgan de un registro archivado (subconsulta de pks)."""
    scope = Q(pk__in=[])
    for model in _record_models():
        scope |= Q(
            content_type=ContentType.objects.get_for_model(model),
            object_id__in=archived_ids(model),
        )
    return Document.objects.filter(scope).values("pk")


def archived_owner(subject):
    """El registro archivado que deja a `subject` sin trabajo, o `None`."""
    if subject is None:
        return None
    if isinstance(subject, Document):
        if not subject.is_active:
            return subject
        return archived_owner(subject.content_object)
    parent_name = ARCHIVE_PARENTS.get(subject._meta.label_lower)
    parent = getattr(subject, parent_name) if parent_name else None
    if parent is not None and not parent.is_active:
        return parent
    return None if subject.is_active else subject


def _subjects_of(record):
    """El registro y lo que cuelga de él, como filtro de alertas."""
    from apps.compliance.models import MissionReview, MonthlyComplianceReview
    from apps.maintenance.models import MaintenanceRecord
    from apps.registry.models import (
        Aircraft,
        CostCenter,
        KnowledgeAssessment,
        Operator,
        Qualification,
    )

    groups = [(type(record), [record.pk])]
    children = {
        Aircraft: ((MaintenanceRecord, "aircraft"),),
        Operator: ((Qualification, "operator"), (KnowledgeAssessment, "operator")),
        CostCenter: (
            (MissionReview, "cost_center"),
            (MonthlyComplianceReview, "cost_center"),
        ),
    }
    for model, field in children.get(type(record), ()):
        groups.append(
            (model, model._default_manager.filter(**{field: record}).values("pk"))
        )
    documents = Q(pk__in=[])
    scope = Q(pk__in=[])
    for model, pks in groups:
        content_type = ContentType.objects.get_for_model(model)
        documents |= Q(content_type=content_type, object_id__in=pks)
        scope |= Q(content_type=content_type, object_id__in=pks)
    return scope | Q(
        content_type=ContentType.objects.get_for_model(Document),
        object_id__in=Document.objects.filter(documents).values("pk"),
    )


def _permit_alerts(permit_ids):
    """Alertas de esos permisos y de sus documentos."""
    from apps.operations.models import FlightPermission

    permit_ct = ContentType.objects.get_for_model(FlightPermission)
    return Alert.objects.filter(
        Q(content_type=permit_ct, object_id__in=permit_ids)
        | Q(
            content_type=ContentType.objects.get_for_model(Document),
            object_id__in=Document.objects.filter(
                content_type=permit_ct, object_id__in=permit_ids
            ).values("pk"),
        ),
        is_active=True,
    )


def sync_permit_alerts(permit, revived=False):
    """LV-678: llevar los avisos al estado del permiso sin esperar al trabajo nocturno.

    Cierra lo que dejó de ser trabajo en su faena (él mismo, o el vencido que él
    ahora cubre), reabre lo que se cerró así y ya no lo es, atiende a su
    antecesor y recalcula los niveles. `revived` es una corrección de estado o una
    restauración: una renovación que revive vuelve a cerrar los avisos del anterior.
    """
    from apps.operations.models import FlightPermission

    of_the_centre = FlightPermission.objects.filter(
        cost_center_id=permit.cost_center_id
    )
    finished = of_the_centre.filter(pk__in=finished_permit_ids()).values("pk")
    for alert in list(_permit_alerts(finished).filter(is_resolved=False)):
        alert.resolve(
            reason=_("Record already finished or replaced (automatic closure)"),
            kind=Alert.KIND_FINISHED,
            track_effectiveness=False,
        )
    reopen_if_still_due(
        _permit_alerts(of_the_centre.values("pk")).filter(
            is_resolved=True, resolution_kind=Alert.KIND_FINISHED
        )
    )
    if permit.renews_id:
        dead = permit.status == FlightPermission.STATUS_DENIED or not permit.is_active
        if dead:
            reopen_alerts_resolved_by(permit, (Alert.KIND_RENEWAL,))
        elif revived:
            resolve_expiry_alerts_for(
                permit.renews,
                reason=_("Renewal started: %(folio)s")
                % {"folio": permit.internal_folio},
                source=permit,
            )
    reclassify_open_alerts()


def _resolve_archived(alert, source):
    alert.resolve(
        reason=_("Record archived (automatic closure)"),
        kind=Alert.KIND_ARCHIVED,
        source=source,
        track_effectiveness=False,
    )


def close_alerts_of_archived(record):
    """LV-677: archivar un registro cierra sus alertas y las de sus documentos."""
    closed = 0
    for alert in Alert.objects.filter(
        _subjects_of(record), is_resolved=False, is_active=True
    ):
        _resolve_archived(alert, record)
        closed += 1
    return closed


def reopen_alerts_archived_with(record):
    """Restaurar reabre lo que el archivo cerró, si sigue teniendo razón de ser."""
    return reopen_alerts_resolved_by(record, (Alert.KIND_ARCHIVED,))


def _close_left_open_on_archived():
    """La red nocturna: archivos hechos por el admin o por un import (`update()`)."""
    scope = Q(
        content_type=ContentType.objects.get_for_model(Document),
        object_id__in=Document.objects.filter(
            Q(is_active=False) | Q(pk__in=documents_of_archived_records())
        ).values("pk"),
    )
    for model in _record_models():
        scope |= Q(
            content_type=ContentType.objects.get_for_model(model),
            object_id__in=archived_ids(model),
        )
    closed = 0
    for alert in Alert.objects.filter(scope, is_resolved=False, is_active=True):
        _resolve_archived(alert, archived_owner(alert.content_object))
        closed += 1
    return closed


def is_still_due(alert, today=None):
    """¿Sigue teniendo razón de ser una alerta que se cerró sola?

    El registro existe y no está archivado, el valor vigilado es el mismo (si
    cambió, el motor crea la alerta correcta) y, en un documento, sigue vigente y
    nadie más lo cubre.
    """
    from apps.compliance.watchables import terminal_statuses
    from apps.operations.models import FlightPermission

    subject = alert.content_object
    if subject is None or archived_owner(subject) is not None:
        return False
    terminal = terminal_statuses(type(subject))
    if terminal and getattr(subject, "status", None) in terminal:
        return False
    if (
        isinstance(subject, FlightPermission)
        and finished_permit_ids(today).filter(pk=subject.pk).exists()
    ):
        return False
    value = getattr(subject, alert.alert_rule.field_to_watch, None)
    if ("" if value is None else str(value)) != alert.watched_value:
        return False
    if isinstance(subject, Document):
        if not subject.is_current_version:
            return False
        if redundant_document_ids(today).filter(pk=subject.pk).exists():
            return False
        if covered_series_document_ids(today).filter(pk=subject.pk).exists():
            return False
    return True


def reopen_if_still_due(alerts, today=None):
    """Reabre las de `alerts` que siguen debidas. Devuelve cuántas."""
    reopened = 0
    for alert in list(alerts):
        if not is_still_due(alert, today):
            continue
        alert.reopen()
        alert.level = classify(alert, today)
        alert.save(update_fields=["level", "updated_at"])
        reopened += 1
    return reopened


def reopen_alerts_resolved_by(source, kinds, today=None):
    """Lo que `source` cerró con esos tipos vuelve a avisar, si aún corresponde."""
    return reopen_if_still_due(
        Alert.objects.filter(
            is_resolved=True,
            is_active=True,
            resolution_kind__in=kinds,
            resolution_source_type=ContentType.objects.get_for_model(source),
            resolution_source_id=source.pk,
        ),
        today,
    )


def close_alerts_of_finished_subjects(today=None):
    """LV-476: resuelve (no borra) las alertas abiertas cuyo sujeto ya no es trabajo.

    `generate_alerts` dejó de **crear** alertas de lo terminal desde `LV-90`/`LV-113`,
    pero las que ya estaban abiertas seguían ahí: la bandeja, el contador de la barra
    y la tarjeta del panel las contaban como pendientes y «Atrasadas» para siempre.
    Esto las cierra por el camino de siempre (`Alert.resolve`, con motivo máquina,
    como `LV-71`/`LV-325`/`LV-369`), sin clave de efectividad: no hay acción
    correctiva que verificar sobre algo que terminó. Una alerta resuelta queda como
    historial y `generate_alerts` la deduplica (mismo valor), así que no vuelve.

    Devuelve cuántas cerró. Idempotente.
    """
    from apps.compliance.watchables import (
        WATCHABLE_MODELS,
        resolve_model,
        terminal_statuses,
    )
    from apps.operations.models import FlightPermission

    today = today or timezone.localdate()
    open_alerts = Alert.objects.filter(is_resolved=False, is_active=True)
    document_ct = ContentType.objects.get_for_model(Document)
    permit_ct = ContentType.objects.get_for_model(FlightPermission)

    # LV-677: primero lo archivado, para que su cierre diga que fue por el archivo.
    closed = _close_left_open_on_archived()
    reasons = (
        (
            open_alerts.filter(
                content_type=permit_ct, object_id__in=finished_permit_ids(today)
            ),
            _("Record already finished or replaced (automatic closure)"),
            Alert.KIND_FINISHED,
        ),
        (
            open_alerts.filter(
                content_type=document_ct, object_id__in=redundant_document_ids(today)
            ),
            _(
                "Document covered by a finished record or by its permit (automatic closure)"
            ),
            Alert.KIND_FINISHED,
        ),
        (
            open_alerts.filter(
                content_type=document_ct,
                object_id__in=Document.objects.filter(is_current_version=False).values(
                    "pk"
                ),
            ),
            _("Replaced by a newer version (automatic closure)"),
            Alert.KIND_SUPERSEDED,
        ),
    )
    for key in WATCHABLE_MODELS:
        model = resolve_model(key)
        statuses = terminal_statuses(model) if model is not None else None
        if (
            not statuses
            or model is FlightPermission
            or not any(f.name == "status" for f in model._meta.fields)
        ):
            continue
        reasons += (
            (
                open_alerts.filter(
                    content_type=ContentType.objects.get_for_model(model),
                    object_id__in=model.objects.filter(status__in=statuses).values(
                        "pk"
                    ),
                ),
                _("Record already finished or replaced (automatic closure)"),
                Alert.KIND_FINISHED,
            ),
        )
    for queryset, reason, kind in reasons:
        for alert in list(queryset):
            alert.resolve(reason=reason, track_effectiveness=False, kind=kind)
            closed += 1
    closed += close_covered_series_alerts(
        open_alerts.filter(
            content_type=document_ct, object_id__in=covered_series_document_ids(today)
        ),
        track_effectiveness=False,
    )
    return closed


# ---------------------------------------------------------------------------
# LV-479: nivel de la alerta (crítica / informativa)
# ---------------------------------------------------------------------------
# Decisión del usuario (2026-12-09): «simplificar las alertas: dejar los críticos, no las cartas
# de los mandantes». Una sola definición, acá, y no repartida por las vistas.
#
# CRÍTICA (pide acción ya), y **sólo** estas dos:
#   * el permiso de vuelo vencido o que vence en <= 30 días **sin** otro permiso aprobado que hoy
#     cubra la faena, y sólo el aviso más cercano de la cadena (el de 30 días; el de 45 queda
#     informativo mientras exista el de 30);
#   * el seguro JAC vencido o que vence en <= 30 días de una aeronave **operativa o nombrada** en
#     un permiso en curso (una aeronave en mantención o dañada que ningún permiso nombra no frena
#     a nadie).
# Todo lo demás —cartas del mandante y demás documentos, habilitaciones, credenciales, mantenciones,
# revisiones— es INFORMATIVO: se sigue generando y se ve, pero no suena.
#
# Las no conformidades con plazo vencido y los incidentes con equipo o piloto no inscrito no pasan
# por acá: una `NonConformity` es **deliberadamente no una Alert** (ver su docstring), así que no hay
# fila que clasificar.

# Los 30 días que ya existían (T-30); no se inventa otro umbral.
CRITICAL_WINDOW_DAYS = 30

# (app_label, model, campo vigilado) que pueden ser críticas.
CRITICAL_SUBJECT_FIELDS = frozenset(
    {
        ("operations", "flightpermission", "valid_until"),
        ("registry", "aircraft", "insurance_expiry"),
    }
)


def _permit_is_critical(permit, rule, today, cache):
    """Permiso: dentro de la ventana, sin cobertura y como aviso principal de la cadena."""
    until = permit.valid_until
    if until is None or until > today + timedelta(days=CRITICAL_WINDOW_DAYS):
        return False
    # El aviso principal es el de la regla más cercana al vencimiento: con T-45 y T-30 activas,
    # el de 45 queda informativo y no duplica el rojo del de 30. Si una sola está activa, esa es.
    tenant_id = rule.tenant_id
    if tenant_id not in cache:
        cache[tenant_id] = min(
            (
                days
                for entity_type, days in AlertRule.objects.filter(
                    tenant_id=tenant_id,
                    enabled=True,
                    is_active=True,
                    field_to_watch="valid_until",
                ).values_list("entity_type", "days_before_expiry")
                if canonical_entity_type(entity_type) == "operations.flightpermission"
            ),
            default=None,
        )
    nearest = cache[tenant_id]
    if nearest is not None and rule.days_before_expiry > nearest:
        return False
    from apps.operations.models import FlightPermission

    covered = (
        FlightPermission.objects.filter(
            is_active=True,
            status=FlightPermission.STATUS_APPROVED,
            cost_center_id=permit.cost_center_id,
            valid_from__lte=today,
            valid_until__gte=today,
        )
        .exclude(pk=permit.pk)
        .exists()
    )
    return not covered


def _aircraft_is_critical(aircraft, today):
    """Seguro JAC: dentro de la ventana y de una aeronave que vuela o que un permiso nombra."""
    expiry = aircraft.insurance_expiry
    if expiry is None or expiry > today + timedelta(days=CRITICAL_WINDOW_DAYS):
        return False
    if aircraft.status in type(aircraft).TERMINAL_STATUSES:
        return False
    if aircraft.status == "active":
        return True
    from apps.operations.models import FlightPermission

    return (
        aircraft.flight_permissions.filter(is_active=True)
        .exclude(status__in=FlightPermission.TERMINAL_STATUSES)
        .exists()
    )


def classify_subject(rule, subject, today=None, cache=None):
    """LV-479: el nivel de una alerta de `rule` sobre `subject` (`Alert.LEVEL_*`).

    Se separa de `classify(alert)` para que el motor pueda clasificar **antes** de crear la fila.
    `cache` es un dict opcional que el llamador comparte entre llamadas para no repetir la consulta
    de reglas por empresa.
    """
    from apps.operations.models import FlightPermission
    from apps.registry.models import Aircraft

    today = today or timezone.localdate()
    cache = {} if cache is None else cache
    critical = False
    if isinstance(subject, FlightPermission) and rule.field_to_watch == "valid_until":
        critical = _permit_is_critical(subject, rule, today, cache)
    elif isinstance(subject, Aircraft) and rule.field_to_watch == "insurance_expiry":
        critical = _aircraft_is_critical(subject, today)
    return Alert.LEVEL_CRITICAL if critical else Alert.LEVEL_INFO


def classify(alert, today=None, cache=None):
    """LV-479: el nivel de una alerta ya creada, leído del estado de hoy de su sujeto.

    Un sujeto que ya no existe no se puede clasificar ni atender: informativa.
    """
    subject = alert.content_object
    if subject is None:
        return Alert.LEVEL_INFO
    return classify_subject(alert.alert_rule, subject, today, cache)


def reclassify_open_alerts(today=None):
    """LV-479: recalcula el nivel de las alertas abiertas. Devuelve cuántas cambiaron.

    Corre cada noche (`generate_alerts`) porque el nivel depende de hoy y de los demás registros.
    Sólo las dos clases que pueden ser críticas cargan su sujeto; el resto es informativa sin leer
    nada. Escribe con `update()` sólo las filas que cambian (no toca `updated_at`: es un derivado).
    """
    from apps.operations.models import FlightPermission
    from apps.registry.models import Aircraft

    today = today or timezone.localdate()
    cache = {}
    open_alerts = list(
        Alert.objects.filter(is_resolved=False, is_active=True).select_related(
            "alert_rule", "content_type"
        )
    )
    candidates = {}
    for alert in open_alerts:
        model = alert.content_type.model_class()
        key = (
            (
                model._meta.app_label,
                model._meta.model_name,
                alert.alert_rule.field_to_watch,
            )
            if model is not None
            else None
        )
        if key in CRITICAL_SUBJECT_FIELDS:
            candidates.setdefault(model, []).append(alert)
    subjects = {
        model: model.objects.in_bulk({a.object_id for a in alerts})
        for model, alerts in candidates.items()
        if model in (FlightPermission, Aircraft)
    }

    changes = {Alert.LEVEL_CRITICAL: [], Alert.LEVEL_INFO: []}
    for alert in open_alerts:
        model = alert.content_type.model_class()
        subject = subjects.get(model, {}).get(alert.object_id)
        if subject is None:
            wanted = Alert.LEVEL_INFO
        else:
            wanted = classify_subject(alert.alert_rule, subject, today, cache)
        if wanted != alert.level:
            changes[wanted].append(alert.pk)
    for level, pks in changes.items():
        if pks:
            Alert.objects.filter(pk__in=pks).update(level=level)
    return sum(len(pks) for pks in changes.values())
