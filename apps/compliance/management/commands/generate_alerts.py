import logging
from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext

from apps.compliance.alerts import (
    archived_ids,
    classify_subject,
    close_alerts_of_finished_subjects,
    covered_series_document_ids,
    documents_of_archived_records,
    finished_permit_ids,
    reclassify_open_alerts,
    redundant_document_ids,
    reopen_if_still_due,
)
from apps.compliance.models import Alert, AlertRule, Document
from apps.compliance.watchables import (
    canonical_entity_type,
    resolve_model,
    terminal_statuses,
    watchable_fields,
)
from apps.core.jobs import record_job_run
from apps.core.tenancy import FORM_CHOICE_TENANT_PATHS
from apps.operations.models import FlightPermission
from apps.registry.selectors import operating_cost_centers, without_departed

logger = logging.getLogger("compliance.alerts")


class Command(BaseCommand):
    help = "Generate unresolved compliance alerts for configured rules."

    def handle(self, *args, **options):
        with record_job_run("generate_alerts") as run:
            # LV-476: primero se cierra lo que ya no es trabajo (permisos terminados o
            # reemplazados, documentos redundantes), para que la bandeja de la mañana
            # no los cuente; el motor tampoco vuelve a crearlos.
            closed = close_alerts_of_finished_subjects()
            generated, duplicates, tasks_created = self._generate()
            # LV-479: el nivel depende de hoy y de los demás registros; se recalcula de noche.
            reclassified = reclassify_open_alerts()
            repeated = self._report_repeated()
            run["summary"] = (
                f"{generated} alerts, {duplicates} duplicates skipped, "
                f"{tasks_created} follow-up tasks"
            )
            if closed:
                run["summary"] += f", {closed} closed (finished subject)"
            if reclassified:
                run["summary"] += f", {reclassified} reclassified (level)"
            # LV-118: sólo cuando hay algo que decir. Un resumen que dice "0
            # repetidas" todos los días enseña a no leerlo, y este resumen es lo
            # que el centro de administración muestra del último run.
            if repeated:
                run["summary"] += f", {repeated} repeated groups"
        self.stdout.write(
            f"Generated {generated} alerts, skipped {duplicates} duplicates, "
            f"created {tasks_created} follow-up tasks"
        )

    @staticmethod
    def _retire_older(alert):
        """LV-676: una sola alerta abierta por regla y registro, la del valor de hoy.

        Se hace aquí y no en la señal de guardado para no dejar horas sin aviso
        entre que cambia la fecha y corre el motor.
        """
        older = Alert.objects.filter(
            alert_rule=alert.alert_rule,
            content_type=alert.content_type,
            object_id=alert.object_id,
            is_resolved=False,
            is_active=True,
        ).exclude(pk=alert.pk)
        for previous in older:
            previous.resolve(
                reason=gettext("Replaced by the alert of the new value (%(value)s)")
                % {"value": alert.watched_value or "-"},
                kind=Alert.KIND_REVALUED,
                track_effectiveness=False,
            )

    def _restore_value(self, rule, content_type, record, watched_value):
        """La fecha volvió a un valor que ya se había avisado: reabre esa alerta."""
        previous = Alert.objects.filter(
            alert_rule=rule,
            content_type=content_type,
            object_id=record.pk,
            watched_value=watched_value,
            resolution_kind=Alert.KIND_REVALUED,
            is_resolved=True,
            is_active=True,
        )[:1]
        for alert in previous:
            if reopen_if_still_due([alert]):
                self._retire_older(alert)

    def _report_repeated(self):
        """LV-118: delatar las alertas repetidas que ya están escritas.

        `LV-111` cerró la causa —la clave anti-duplicados incluye el valor
        vigilado, así que el motor no vuelve a crear dos filas del mismo caso—
        pero **no dice nada de las que quedaron escritas antes**. En producción
        quedaron cuatro (`RPA-5532` y `Camilo Peñaloza`, duplicadas), y la
        única forma de enterarse fue que el usuario las viera en pantalla el
        2026-08-20, tres días después de desplegar el arreglo.

        Esto no borra ni resuelve nada: un residuo resuelto es evidencia ISO
        10.2, y limpiarlo automáticamente sería decidir por la persona. Lo que
        hace es que **deje de depender de que alguien mire**. Mismo patrón que
        el aviso de `LV-78` unas líneas más abajo: el trabajo diario nombra la
        situación en su salida en vez de que se descubra por casualidad.

        Cuenta sobre la misma clave que usa la deduplicación —(regla, registro,
        valor)— a propósito: si contara otra cosa, podría delatar como repetido
        lo que el motor considera legítimo, o callar lo que sí duplicó.
        """
        repeated = (
            Alert.objects.filter(is_active=True)
            .values("alert_rule_id", "alert_rule__name", "object_id", "watched_value")
            .annotate(total=models.Count("id"))
            .filter(total__gt=1)
            .order_by("alert_rule__name")
        )
        count = 0
        for row in repeated:
            count += 1
            value = row["watched_value"] or "(sin valor)"
            self.stdout.write(
                self.style.WARNING(
                    f"Repeated alerts (LV-118): {row['alert_rule__name']} · "
                    f"{value} — {row['total']} rows for the same record"
                )
            )
            logger.warning(
                "repeated_alerts_detected",
                extra={
                    "rule_id": str(row["alert_rule_id"]),
                    "rule_name": row["alert_rule__name"],
                    "object_id": str(row["object_id"]),
                    "watched_value": row["watched_value"],
                    "rows": row["total"],
                },
            )
        return count

    def _generate(self):
        generated = 0
        duplicates = 0
        tasks_created = 0
        today = timezone.localdate()
        level_cache = {}  # LV-479: lo comparten todas las altas de esta corrida
        # One query instead of an EXISTS per candidate record: the nightly run
        # grew linearly with history, holding SQLite's write lock the while.
        #
        # LV-111: la clave incluye **el valor vigilado**, y mira *todas* las
        # alertas, no sólo las abiertas. Antes sólo miraba las abiertas, así que
        # una alerta resuelta volvía a crearse esa misma noche —el dato seguía
        # vencido— y la bandeja mostraba dos filas del mismo caso. Con el valor
        # en la clave, los dos casos que hay que distinguir se distinguen solos:
        # mismo valor ya alertado (resuelto o no) no genera nada; un valor nuevo
        # tras una renovación sí, que es una alerta legítima.
        alerted_keys = set(
            Alert.objects.filter(is_active=True).values_list(
                "alert_rule_id", "object_id", "watched_value"
            )
        )
        # LV-676: las que un valor nuevo dio por sustituidas; si el valor vuelve, reabren.
        revalued_keys = set(
            Alert.objects.filter(
                is_active=True, is_resolved=True, resolution_kind=Alert.KIND_REVALUED
            ).values_list("alert_rule_id", "object_id", "watched_value")
        )
        # LV-78 step 3a: the board is frozen, and a rule that still has card
        # creation switched on keeps filing work into it. Nothing is changed
        # here -- changing somebody's configuration behind their back would be
        # worse -- but it stops being silent: the daily job names the rules, so
        # the situation is visible before the board is deleted rather than
        # discovered by its absence afterwards.
        for rule in AlertRule.objects.filter(
            enabled=True, is_active=True, create_kanban_task=True
        ):
            self.stdout.write(
                self.style.WARNING(
                    f"Rule still creates Kanban tasks (LV-78): {rule.name}"
                )
            )
            logger.warning(
                "alert_rule_still_targets_retired_board",
                extra={"rule_id": str(rule.pk), "rule_name": rule.name},
            )

        for rule in AlertRule.objects.filter(enabled=True, is_active=True):
            model = resolve_model(rule.entity_type)
            if model is None:
                reason = "unknown_entity_type"
            elif rule.field_to_watch not in watchable_fields(model):
                reason = "unknown_field_to_watch"
            else:
                reason = None
            if reason is not None:
                self.stdout.write(
                    self.style.WARNING(f"Skipped invalid rule: {rule.name}")
                )
                logger.warning(
                    "invalid_alert_rule_skipped",
                    extra={
                        "rule_id": str(rule.pk),
                        "rule_name": rule.name,
                        "entity_type": rule.entity_type,
                        "field_to_watch": rule.field_to_watch,
                        "reason": reason,
                    },
                )
                continue
            # LV-372 (F-08): las reglas son **de cada empresa**. Sin este filtro la regla de A
            # vigilaba también los registros de B (con dos empresas, el seguro vencido de una
            # aeronave de B generaba una alerta bajo la regla de A, que A veía con la matrícula de
            # B y B nunca). Falla cerrado: un modelo vigilable sin camino a su empresa no se vigila
            # (y `test_every_watchable_model_has_a_tenant_path` lo atrapa antes).
            tenant_entry = FORM_CHOICE_TENANT_PATHS.get(
                canonical_entity_type(rule.entity_type)
            )
            if tenant_entry is None:
                self.stdout.write(
                    self.style.WARNING(f"Skipped rule without tenant path: {rule.name}")
                )
                logger.warning(
                    "alert_rule_without_tenant_path_skipped",
                    extra={"rule_id": str(rule.pk), "entity_type": rule.entity_type},
                )
                continue
            content_type = ContentType.objects.get_for_model(model)
            field = rule.field_to_watch
            # LV-369: lo que cuelga de alguien que salió de la empresa (su ficha,
            # sus habilitaciones, sus pruebas, sus documentos) no se vigila: el
            # vencimiento de quien ya no trabaja aquí no es trabajo de nadie.
            records = without_departed(
                model.objects.filter(
                    is_active=True, **{tenant_entry[0]: rule.tenant_id}
                )
            )
            # LV-113: fuera los registros que ya no operan, **en las dos ramas**.
            #
            # `LV-90` documentó este defecto y lo corrigió sólo en la rama de
            # `status`: "una regla que vigilara `status` alertaba sobre aeronaves
            # dadas de baja para siempre". Pero las reglas de **fecha** —seguros,
            # credenciales, habilitaciones, o sea casi todas las reales— nunca
            # aplicaron esa exclusión, así que la mitad más usada del motor se
            # quedó con el defecto original: una aeronave `retired` con el seguro
            # vencido sostiene su alerta para siempre, y nadie puede hacer nada
            # con ella porque ya no está en la flota.
            #
            # Se lee de `TERMINAL_STATUSES`, que cada modelo declara junto a sus
            # `STATUS_CHOICES`: un literal acá sería el mismo defecto que `LV-90`
            # vino a sacar. Un modelo sin estados terminales no se filtra.
            retired = terminal_statuses(model)
            if retired and any(f.name == "status" for f in model._meta.fields):
                records = records.exclude(status__in=retired)
            # LV-378 fase 4: un permiso de una faena sin operación (cerrada, que
            # no vuela o archivada) no se renueva, así que no genera el aviso de
            # renovación 45/30/15. La definición de «con operación» es la de
            # `operating_cost_centers`, la misma de cobertura e informe.
            if model is FlightPermission:
                records = records.filter(cost_center__in=operating_cost_centers())
                # LV-476: ni uno cuya vigencia ya pasó y que otro permiso vigente de
                # la misma faena reemplaza.
                records = records.exclude(pk__in=finished_permit_ids(today))
            elif model is Document:
                # LV-476: ni el documento que repite el vencimiento de su permiso
                # (el aviso es el del permiso) ni el de un permiso/registro terminado.
                records = records.exclude(pk__in=redundant_document_ids(today))
                # LV-676: ni una versión ya reemplazada, ni el documento de serie que
                # otro más nuevo cubre.
                records = records.filter(is_current_version=True).exclude(
                    pk__in=covered_series_document_ids(today)
                )
                # LV-677: ni los de un registro archivado.
                records = records.exclude(pk__in=documents_of_archived_records())
            if model is not Document:
                # LV-677: ni lo que cuelga de un registro archivado.
                records = records.exclude(pk__in=archived_ids(model))
            # The field is known to be watchable at this point, so branch on its
            # actual type rather than guessing from the name.
            if isinstance(model._meta.get_field(field), models.DateField):
                records = records.filter(
                    **{
                        f"{field}__isnull": False,
                        f"{field}__lte": today
                        + timedelta(days=rule.days_before_expiry),
                    }
                )
            else:  # a `status` field with choices
                # Bounded: without a floor this rescanned every open record
                # since the beginning of time, forever. A record stuck in an
                # open status alerted while young and that alert stays open
                # (alerts never auto-expire), so only a rule created more than
                # a year after the record would miss it.
                #
                # LV-90: which statuses are terminal now comes from **the model
                # that owns them** (`TERMINAL_STATUSES`, declared beside its
                # STATUS_CHOICES). This used to be a literal list here mixing
                # three models' vocabularies, which meant every new terminal
                # status needed somebody to remember this line -- and forgetting
                # fails silently, as alerts for something already closed. It had
                # already bitten twice: `expired` (LV-83) had to be added by
                # hand, and `retired` was never there at all, so a rule watching
                # an aircraft's status alerted on retired airframes forever.
                #
                # LV-113: la exclusión en sí subió a las dos ramas; acá queda
                # sólo el acotado por antigüedad, que es propio de esta.
                records = records.filter(
                    created_at__gte=timezone.now() - timedelta(days=365)
                )
            for record in records:
                value = getattr(record, field, "")
                # `str()` acá y al guardar, para que la comparación sea entre
                # las mismas cosas: una fecha sale en ISO y un estado tal cual.
                watched_value = "" if value is None else str(value)
                key = (rule.pk, record.pk, watched_value)
                if key in alerted_keys:
                    if key in revalued_keys:
                        self._restore_value(rule, content_type, record, watched_value)
                    duplicates += 1
                    continue
                # Atomic per alert: if the process dies between creating the
                # alert and its follow-up task, the dedupe above would count
                # the orphan alert as a duplicate on the next run and the task
                # would never be created.
                with transaction.atomic():
                    alert = Alert.objects.create(
                        alert_rule=rule,
                        content_type=content_type,
                        object_id=record.pk,
                        watched_value=watched_value,
                        level=classify_subject(rule, record, today, level_cache),
                        message=f"{rule.name}: {record} ({field}: {value})",
                    )
                    task = alert.ensure_follow_up_task()
                    self._retire_older(alert)
                generated += 1
                if task is not None:
                    tasks_created += 1
        return generated, duplicates, tasks_created
