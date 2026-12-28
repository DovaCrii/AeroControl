"""Keep the resource→cost-center denormalization in sync, and log every move.

`Operator.cost_center` / `Aircraft.cost_center` are the field the calendar,
digests and reports read. From OPS-1 they are a *derived* value: whenever a
resource's assignments change, this recomputes the current cost center and,
when it actually changed, appends a ResourceMovementLog row. The signal is the
single writer of that field.
"""

from django.db.models import Q
from django.utils import timezone

from .models import (
    AircraftAssignment,
    OperatorAssignment,
    ResourceMovementLog,
)


def current_assignment(model, resource_field, resource_id, today=None):
    """The assignment in force today, or None.

    In force = active or planned, not archived, already started and not past its
    term (open-ended counts). The most recently started one wins.
    """
    today = today or timezone.localdate()
    return (
        model.objects.filter(
            is_active=True,
            status__in=model.ACTIVE_STATUSES,
            start_date__lte=today,
            **{f"{resource_field}_id": resource_id},
        )
        .filter(Q(end_date__isnull=True) | Q(end_date__gte=today))
        .select_related("cost_center")
        .order_by("-start_date", "-created_at")
        .first()
    )


def cost_center_change(model, resource_field, resource, today=None):
    """`(old_id, new_center, assignment)` when the resource is out of date, else None.

    A center is only released when an assignment put it there (one that already
    started, whatever its status now). A value that no assignment backs -- data
    imported before the assignments existed -- is never erased, only replaced by
    an assignment in force.
    """
    today = today or timezone.localdate()
    assignment = current_assignment(model, resource_field, resource.pk, today)
    old_id = resource.cost_center_id
    new_cc = assignment.cost_center if assignment else None
    if old_id == (new_cc.pk if new_cc else None):
        return None
    if (
        new_cc is None
        and not model.objects.filter(
            cost_center_id=old_id,
            start_date__lte=today,
            **{f"{resource_field}_id": resource.pk},
        ).exists()
    ):
        return None
    return old_id, new_cc, assignment


def apply_cost_center_change(kind, resource, change, *, user=None, detail=""):
    """Log the movement and write the denormalized field. The only writer."""
    old_id, new_cc, _assignment = change
    if new_cc is None:
        movement = "released"
    elif old_id is None:
        movement = "assigned"
    else:
        movement = "reassigned"
    ResourceMovementLog.objects.create(
        resource_kind=kind,
        resource_id=resource.pk,
        movement=movement,
        from_cost_center_id=old_id,
        to_cost_center=new_cc,
        changed_by_user=user,
        detail=detail,
    )
    resource.cost_center = new_cc
    resource.save(update_fields=["cost_center", "updated_at"])


def _sync(model, resource_field, kind, instance):
    resource = getattr(instance, resource_field)
    # The cached object may predate other writes: compare with the stored value.
    resource.refresh_from_db(fields=["cost_center"])
    change = cost_center_change(model, resource_field, resource)
    if change is None:
        return
    apply_cost_center_change(
        kind,
        resource,
        change,
        # The view sets these on the assignment instance when it has a request.
        user=getattr(instance, "_changed_by_user", None),
        detail=getattr(instance, "_movement_detail", ""),
    )


def sync_operator_assignment(sender, instance, **kwargs):
    _sync(OperatorAssignment, "operator", "operator", instance)


def sync_aircraft_assignment(sender, instance, **kwargs):
    _sync(AircraftAssignment, "aircraft", "aircraft", instance)


def track_aircraft_location(sender, instance, **kwargs):
    """OPS-3: log a move whenever Aircraft.current_location/current_site changes.

    pre_save (not post_save): needs the *previous* row to compare against. It
    writes to the generic ResourceMovementLog instead of a per-model history table
    -- location isn't a workflow status, and the log already models "resource
    moved" independently of cost-center assignment.

    T1.3: runs inside `Model.save`, so it joins the transaction that
    `StatusHistoryMixin.save` opens around the save: if the save fails, the log
    row is rolled back with it.
    """
    if not instance.pk:
        return  # first save: nothing to compare against, no transition to log
    try:
        old = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        return
    if (
        old.current_location == instance.current_location
        and old.current_site_id == instance.current_site_id
    ):
        return
    ResourceMovementLog.objects.create(
        resource_kind="aircraft",
        resource_id=instance.pk,
        movement="location_changed",
        from_cost_center_id=old.current_site_id
        if old.current_location == "on_site"
        else None,
        to_cost_center_id=(
            instance.current_site_id if instance.current_location == "on_site" else None
        ),
        detail=f"{old.get_current_location_display()} → {instance.get_current_location_display()}",
        changed_by_user=getattr(instance, "_changed_by_user", None),
    )


def sync_insurance_when_jac_resolution_lands(sender, instance, **kwargs):
    """LV-159: la Resolucion Exenta de la JAC pone la vigencia en la aeronave.

    Receptor de `post_save` sobre `compliance.Document`, conectado en
    `RegistryConfig.ready`. Toda la decision vive en `insurance.py`; esto es solo
    el cable, y por eso no filtra nada por su cuenta: un filtro repetido aca y
    alla es como los dos dejan de coincidir.

    `post_save` y no `pre_save` porque el receptor **escribe otra fila** (la
    aeronave), y con `pre_save` esa escritura corre contra un guardado que
    todavia no aterrizo: la leccion de `R6.1`, que esta en AGENTS.md.
    """
    from .insurance import sync_insurance_from_document

    sync_insurance_from_document(instance)
