from django.contrib import admin

from .models import (
    Aircraft,
    AircraftAssignment,
    Assignment,
    CostCenter,
    Operator,
    OperatorAssignment,
    Qualification,
    QualificationType,
    ResourceMovementLog,
)


@admin.register(Aircraft, Operator)
class ResourceAdmin(admin.ModelAdmin):
    """LV-630: the cost center of an existing record changes only by moving it."""

    def get_readonly_fields(self, request, obj=None):
        return ("cost_center",) if obj else ()


admin.site.register(
    [
        CostCenter,
        Assignment,
        OperatorAssignment,
        AircraftAssignment,
        Qualification,
        QualificationType,
    ]
)


@admin.register(ResourceMovementLog)
class ResourceMovementLogAdmin(admin.ModelAdmin):
    """Read-only: the movement log is append-only (writes come from the signal)."""

    list_display = ("resource_kind", "resource_id", "movement", "created_at")
    list_filter = ("resource_kind", "movement")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
