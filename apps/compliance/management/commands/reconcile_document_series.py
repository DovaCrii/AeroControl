"""`LV-668` · Deja un solo documento vigente por serie y aeronave.

Simula por defecto; `--apply` marca los anteriores como historial y cierra sus alertas,
con una entrada de auditoría por documento. Las resoluciones JAC con más de una vigente
**solo se listan**: pueden ser ampliaciones de cobertura y las decide una persona.
"""

from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.translation import gettext

from apps.compliance.models import Alert, Document, DocumentType
from apps.compliance.series import AIRCRAFT_SERIES_CODES, pick_current
from apps.core.models import AuditEvent
from apps.registry.insurance import JAC_APPROVAL_CODE
from apps.registry.models import Aircraft

COMMAND = "manage.py reconcile_document_series"


class Command(BaseCommand):
    help = (
        "Keep one current document per aircraft series (dry run by default). "
        "JAC resolutions are only listed, never changed."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Mark the older documents as history and close their alerts.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        apply = options["apply"]
        if not DocumentType.objects.filter(code__in=AIRCRAFT_SERIES_CODES).exists():
            raise CommandError(
                "No aircraft series document type exists; run seed_document_types."
            )
        groups = {}
        for document in (
            Document.objects.filter(
                is_active=True,
                is_current_version=True,
                content_type=ContentType.objects.get_for_model(Aircraft),
                doc_type__code__in=AIRCRAFT_SERIES_CODES,
            )
            .select_related("doc_type")
            .order_by("object_id", "doc_type__code", "created_at")
        ):
            key = (document.object_id, document.doc_type.code)
            groups.setdefault(key, []).append(document)

        names = dict(
            Aircraft.objects.filter(pk__in=[key[0] for key in groups]).values_list(
                "pk", "registration"
            )
        )
        changed = listed = 0
        for (aircraft_pk, code), documents in groups.items():
            if len(documents) < 2:
                continue
            subject = f"{names.get(aircraft_pk, aircraft_pk)} · {code}"
            if code == JAC_APPROVAL_CODE:
                listed += 1
                self.stdout.write(f"REVIEW BY HAND {subject}:")
                for document in documents:
                    self.stdout.write(f"  {self._describe(document)}")
                continue
            kept = pick_current(documents)
            self.stdout.write(f"{subject}: keep {self._describe(kept)}")
            for document in documents:
                if document.pk == kept.pk:
                    continue
                changed += 1
                self.stdout.write(f"  history: {self._describe(document)}")
                if apply:
                    self._retire(document, kept)

        verb = "Marked" if apply else "Would mark"
        self.stdout.write(
            f"{verb} {changed} document(s) as history; "
            f"{listed} JAC series left for review."
        )

    @staticmethod
    def _describe(document):
        expiry = document.expiry_date.isoformat() if document.expiry_date else "-"
        return f"{document.pk} (expires {expiry})"

    @staticmethod
    def _retire(document, kept):
        document.is_current_version = False
        document.save(update_fields=["is_current_version", "updated_at"])
        closed = document.resolve_related_alerts(
            reason=gettext("Newer document of the same series (automatic closure)"),
            kind=Alert.KIND_SERIES,
            source=kept,
        )
        AuditEvent.objects.create(
            action="document_series_reconciled",
            method="CLI",
            path=COMMAND,
            status_code=200,
            model_label=document._meta.label,
            object_id=str(document.pk),
            metadata={"kept_document_id": str(kept.pk), "alerts_closed": closed},
        )
