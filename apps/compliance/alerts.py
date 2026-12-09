"""Resolve open alerts pointing at an arbitrary watched record.

`Document.resolve_related_alerts` closes a document's alerts when a new version
supersedes it; the same shape is needed when a maintenance record is completed
(LV-26) so its "open maintenance" alert clears without a manual step. This is
that logic, generic over the watched object.
"""

from django.contrib.contenttypes.models import ContentType
from django.db.models import Exists, OuterRef, Q, Subquery
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Alert, Document


def resolve_open_alerts_for(obj):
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
        alert.resolve()
        resolved += 1
    return resolved


def resolve_expiry_alerts_for(obj, reason=""):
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
        alert.resolve(reason=reason)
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

    closed = 0
    reasons = (
        (
            open_alerts.filter(
                content_type=permit_ct, object_id__in=finished_permit_ids(today)
            ),
            _("Record already finished or replaced (automatic closure)"),
        ),
        (
            open_alerts.filter(
                content_type=document_ct, object_id__in=redundant_document_ids(today)
            ),
            _(
                "Document covered by a finished record or by its permit (automatic closure)"
            ),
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
            ),
        )
    for queryset, reason in reasons:
        for alert in list(queryset):
            alert.resolve(reason=reason, track_effectiveness=False)
            closed += 1
    return closed
