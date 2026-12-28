"""LV-630: recompute every resource's current cost center from its assignments.

Assignments start and end by date, and nothing is saved on those days: without
this, a finished term or a move planned ahead never reaches `cost_center`. Safe
to run again. `--dry-run` lists the changes without writing them; it prints only
record identifiers and cost-center codes, never names.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.core.jobs import record_job_run
from apps.registry.models import CostCenter
from apps.registry.services import pending_cost_center_changes
from apps.registry.signals import apply_cost_center_change


class Command(BaseCommand):
    help = "Recompute the current cost center of operators and aircraft."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing anything.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        prefix = "[dry-run] " if dry_run else ""
        with record_job_run("sync_current_assignments") as run:
            codes = dict(CostCenter.objects.values_list("pk", "code"))
            total = 0
            with transaction.atomic():
                for kind, resource, change in pending_cost_center_changes():
                    old_id, new_cc, assignment = change
                    self.stdout.write(
                        f"{prefix}{kind} {resource.pk}: "
                        f"{codes.get(old_id, '-')} -> {new_cc.code if new_cc else '-'}"
                    )
                    total += 1
                    if not dry_run:
                        apply_cost_center_change(
                            kind,
                            resource,
                            change,
                            detail=assignment.notes if assignment else "",
                        )
            run["summary"] = f"{prefix}{total} change(s)"
        self.stdout.write(self.style.SUCCESS(f"{prefix}{total} change(s)."))
