"""LV-427: reprocesa los logs de vuelo adjuntos (los que no tienen análisis o quedaron pendientes)."""

from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError

from apps.compliance.models import Document
from apps.operations.flightlog.service import (
    FLIGHT_LOG_TYPE,
    COMPLIANCE_FIELDS,
    PARSER_VERSION,
    analyze_document,
    set_compliance,
)
from apps.operations.models import FlightLogAnalysis, FlightPermission, FlightRecord
from apps.registry.models import Aircraft


class Command(BaseCommand):
    help = (
        "Analyse flight log attachments that have no analysis yet (or are pending). "
        "--retry-errors also re-runs the ones that failed; --record limits the run to the "
        "analyses linked to one operation; --recheck-compliance recalculates the stored "
        "area and height verdict of the analysed logs."
    )

    def add_arguments(self, parser):
        parser.add_argument("--record", help="FlightRecord pk to limit the run to.")
        parser.add_argument(
            "--retry-errors", action="store_true", help="Also re-run failed analyses."
        )
        parser.add_argument(
            "--outdated",
            action="store_true",
            help="Also re-run finished analyses made with an older parser version.",
        )
        parser.add_argument(
            "--recheck-compliance",
            action="store_true",
            help="Recalculate the area and height verdict of the analysed logs.",
        )

    def handle(self, *args, **options):
        retry = options["retry_errors"]
        statuses = [FlightLogAnalysis.STATUS_PENDING]
        if retry:
            statuses.append(FlightLogAnalysis.STATUS_ERROR)
        if options["outdated"]:
            # LV-434: lo ya analizado con otro `PARSER_VERSION` se rehace (las llaves del log
            # quedaron guardadas, así que no hace falta la API de DJI).
            stale = (
                FlightLogAnalysis.objects.filter(
                    status=FlightLogAnalysis.STATUS_OK, is_active=True
                )
                .exclude(parser_version=PARSER_VERSION)
                .select_related("document")
            )
            if options["record"]:
                stale = stale.filter(flight_record_id=options["record"])
            for analysis in stale:
                analyze_document(analysis.document, analysis)
            self.stdout.write(f"Outdated re-analysed: {len(stale)}.")
        if options["record"]:
            if not FlightRecord.objects.filter(pk=options["record"]).exists():
                raise CommandError(f"No flight record {options['record']}.")
        if options["recheck_compliance"]:
            # LV-548: después de cambiar un plan o un permiso, o para las filas anteriores.
            analysed_ok = FlightLogAnalysis.objects.filter(
                status=FlightLogAnalysis.STATUS_OK, is_active=True
            ).select_related("permission")
            if options["record"]:
                analysed_ok = analysed_ok.filter(flight_record_id=options["record"])
            checked = 0
            for analysis in analysed_ok.iterator():
                set_compliance(analysis)
                analysis.save(update_fields=[*COMPLIANCE_FIELDS, "updated_at"])
                checked += 1
            self.stdout.write(f"Compliance rechecked: {checked}.")
        if options["record"]:
            targets = list(
                FlightLogAnalysis.objects.filter(
                    flight_record_id=options["record"],
                    status__in=statuses,
                    is_active=True,
                ).select_related("document")
            )
            documents = [(a.document, a) for a in targets]
        else:
            existing = FlightLogAnalysis.objects.filter(
                status__in=statuses, is_active=True
            ).select_related("document")
            documents = [(a.document, a) for a in existing]
            analysed = FlightLogAnalysis.objects.values_list("document_id", flat=True)
            missing = Document.objects.filter(
                content_type__in=[
                    ContentType.objects.get_for_model(FlightPermission),
                    ContentType.objects.get_for_model(Aircraft),
                ],
                doc_type__code=FLIGHT_LOG_TYPE,
                is_active=True,
                is_current_version=True,
            ).exclude(pk__in=analysed)
            documents += [(d, None) for d in missing]
        done = failed = 0
        for document, analysis in documents:
            result = analyze_document(document, analysis)
            if result.status == FlightLogAnalysis.STATUS_OK:
                done += 1
            else:
                failed += 1
        self.stdout.write(f"Analysed: {done}. With error: {failed}.")
