from django.apps import AppConfig


class ComplianceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.compliance"
    verbose_name = "Compliance"

    def ready(self):
        """LV-71: renewing a watched date closes its own alert.

        Connected to every watchable model that exposes a date rule
        (`watchables.WATCHABLE_MODELS`); MonthlyComplianceReview only offers
        `status` and closes through `resolve_open_alerts_for`. LV-676 added
        maintenance (`scheduled_date`), mission reviews and assessments.

        Resolved by label rather than importing the models, because this runs
        inside `ready()` and importing another app's models at that point is
        how AppRegistryNotReady happens.
        """
        from django.apps import apps as django_apps
        from django.db.models.signals import post_save

        from .signals import resolve_alerts_when_watched_date_is_renewed

        for label in (
            "registry.Aircraft",
            "registry.Operator",
            "registry.Qualification",
            "operations.FlightPermission",
            "compliance.Document",
            "compliance.MissionReview",
            "maintenance.MaintenanceRecord",
            "registry.KnowledgeAssessment",
        ):
            post_save.connect(
                resolve_alerts_when_watched_date_is_renewed,
                sender=django_apps.get_model(label),
                dispatch_uid=f"compliance.autoclose.{label}",
            )

        from .signals import apply_series_rule, open_mission_review

        post_save.connect(
            apply_series_rule,
            sender=django_apps.get_model("compliance.Document"),
            dispatch_uid="compliance.series_rule",
        )

        post_save.connect(
            open_mission_review,
            sender=django_apps.get_model("compliance.Document"),
            dispatch_uid="compliance.open_mission_review",
        )
