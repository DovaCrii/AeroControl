"""Write services for the registry: operations that change assignments.

Kept apart from selectors.py (which is read-only) so the one place that moves
resources between cost centers in bulk stays easy to find and test.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Aircraft, AircraftAssignment, Operator, OperatorAssignment
from .signals import cost_center_change


def move_resources(
    *,
    model,
    resource_field,
    resources,
    cost_center,
    date=None,
    status=None,
    reason="",
    purpose="",
    purpose_detail="",
    user=None,
):
    """Move resources to `cost_center` from `date`, keeping the history.

    Every other open assignment is superseded first: one that would start on or
    after `date` is cancelled (ending on its own start, never before it); one
    already running ends the day before a future move, or on the date otherwise.
    A resource already assigned there for that date is left alone. Returns the
    number of resources actually moved.
    """
    today = timezone.localdate()
    date = date or today
    status = status or ("planned" if date > today else "active")
    moved = 0
    for resource in resources:
        open_rows = list(
            model.objects.select_for_update().filter(
                Q(end_date__isnull=True) | Q(end_date__gte=min(date, today)),
                is_active=True,
                status__in=model.ACTIVE_STATUSES,
                **{resource_field: resource},
            )
        )
        if any(
            row.cost_center_id == cost_center.pk
            and row.start_date <= date
            and (row.end_date is None or row.end_date >= date)
            for row in open_rows
        ):
            continue  # already there
        for row in open_rows:
            if row.start_date >= date:
                changes = {
                    "status": "cancelled" if row.start_date > today else "ended",
                    "end_date": row.start_date,
                }
            elif date > today:
                last_day = date - timedelta(days=1)
                changes = {"end_date": min(row.end_date or last_day, last_day)}
            else:
                changes = {"status": "ended", "end_date": date}
            # `.update`: no signal here, so the new row logs one clean move.
            model.objects.filter(pk=row.pk).update(updated_at=timezone.now(), **changes)
        assignment = model(
            cost_center=cost_center,
            start_date=date,
            status=status,
            purpose=purpose,
            purpose_detail=purpose_detail,
            notes=reason,
            **{resource_field: resource},
        )
        assignment._changed_by_user = user
        assignment._movement_detail = reason
        assignment.full_clean()
        assignment.save()
        moved += 1
    return moved


@transaction.atomic
def release_assignment(assignment, *, user=None):
    """End an open assignment today; one that had not started is cancelled.

    It never ends before its own start.
    """
    today = timezone.localdate()
    if assignment.start_date > today:
        assignment.status, assignment.end_date = "cancelled", assignment.start_date
    else:
        assignment.status, assignment.end_date = "ended", today
    assignment._changed_by_user = user
    assignment.save(update_fields=["status", "end_date", "updated_at"])


def create_initial_assignment(resource, cost_center, user=None):
    """The first assignment of a record that is being registered or imported.

    The resource must be saved **without** cost center: the signal writes it and
    logs the movement. A retired aircraft cannot be assigned, so for it the value
    is kept as plain data.
    """
    if isinstance(resource, Aircraft):
        model, resource_field = AircraftAssignment, "aircraft"
        if resource.status == "retired":
            resource.cost_center = cost_center
            resource.save(update_fields=["cost_center", "updated_at"])
            return None
    else:
        model, resource_field = OperatorAssignment, "operator"
    assignment = model(
        cost_center=cost_center,
        start_date=timezone.localdate(),
        status="active",
        **{resource_field: resource},
    )
    assignment._changed_by_user = user
    assignment.save()
    return assignment


def pending_cost_center_changes(today=None):
    """`(kind, resource, change)` for every resource whose center is out of date."""
    for kind, resource_model, assignment_model in (
        ("operator", Operator, OperatorAssignment),
        ("aircraft", Aircraft, AircraftAssignment),
    ):
        with_history = assignment_model.objects.values(f"{kind}_id")
        for resource in resource_model.objects.filter(
            is_active=True, pk__in=with_history
        ).order_by("created_at"):
            change = cost_center_change(assignment_model, kind, resource, today)
            if change is not None:
                yield kind, resource, change


@transaction.atomic
def bulk_assign_operators(
    *, operators, cost_center, status, purpose, purpose_detail, user
):
    """Assign several operators to one cost center in a single action (LV-18).

    An operator belongs to a single cost center, so one already active on a
    *different* cost center is moved: its open assignment is ended today and a
    fresh one is opened on the target. Ending the old row first means the new
    one never trips the per-operator overlap guard, so 5 or 10 operators can be
    reassigned at once instead of one by one. An operator already on the target
    is left untouched (no churn, no duplicate movement-log entry).

    The new assignment is saved (not bulk-created) so the post_save signal keeps
    ``Operator.cost_center`` and the ``ResourceMovementLog`` in sync; each move
    is attributed to ``user``. Returns the number of operators actually moved.
    """
    return move_resources(
        model=OperatorAssignment,
        resource_field="operator",
        resources=operators,
        cost_center=cost_center,
        status=status,
        purpose=purpose,
        purpose_detail=purpose_detail,
        user=user,
    )


@transaction.atomic
def bulk_assign_aircraft(
    *, aircraft, cost_center, status, purpose, purpose_detail, user
):
    """R5.6: the same bulk-move pattern as bulk_assign_operators (LV-18), for
    aircraft -- OperatorBulkAssign existed, AircraftAssignment had no
    equivalent and still required moving aircraft one at a time."""
    return move_resources(
        model=AircraftAssignment,
        resource_field="aircraft",
        resources=aircraft,
        cost_center=cost_center,
        status=status,
        purpose=purpose,
        purpose_detail=purpose_detail,
        user=user,
    )
