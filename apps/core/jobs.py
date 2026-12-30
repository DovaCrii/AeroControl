"""Execution bookkeeping for scheduled management commands."""

import contextlib
import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.mail import (
    UNDELIVERED_SUMMARY_PREFIX,
    mail_is_delivered,
    undelivered_reason,
)

logger = logging.getLogger("aerocontrol.jobs")

SUMMARY_MAX_LENGTH = 300

# LV-114: qué trabajos se vigilan y con qué antigüedad se consideran atrasados.
#
# Vivían dentro de `AdministrationView` como atributos de clase. Se extraen acá
# —junto al resto de la contabilidad de trabajos— cuando aparece el segundo
# lector: el vigilante que avisa por correo. El repo extrae **en el segundo
# uso**, y dejarlos en la vista habría significado que un comando importara una
# vista para saber qué vigilar, o peor, que llevara su propia copia de la lista
# y las dos se desincronizaran en silencio.
#
# Las horas son deliberadamente holgadas: 48 para un trabajo diario deja pasar
# una corrida fallida sin gritar, y avisa recién cuando falló dos veces
# seguidas. Un vigilante que avisa al primer tropiezo se termina ignorando, que
# es el modo de fallo que este proyecto ya conoce de las alertas.
#
# LV-267: `check_client_letters` entra con 48 h. Es el escalamiento que el informe
# promete a la DGAC y existía sin timer ni registro; el vigilante lo da por
# «nunca corrió» hasta que alguien instale su timer, que es justo lo que debe decir.
#
# LV-294: `sync_batteries` entra con 48 h. Es el único trabajo cuya falla viene de
# *otro sistema*: el 2026-08-26 AeroLink empezó a responder 500 en `p340` y **nadie
# lo supo durante ocho semanas**, porque no existía timer ni registro que lo
# mirara. Con 48 h, una corrida fallida no grita (falló una vez, no dos) y una
# caída sostenida sí. Como `check_client_letters`, se lee «nunca corrió» hasta que
# su timer exista, que es justo lo que debe decir.
DAILY_JOBS = {
    "generate_alerts": 48,
    "send_alert_digest": 48,
    "backup": 48,
    "backup_documents": 48,
    "check_client_letters": 48,
    "sync_batteries": 48,
    # LV-494: el espejo del mapa de espacio aéreo. Diario; 36 h deja pasar una corrida perdida sin
    # gritar y avisa a la segunda. [NEEDS CLARIFICATION: horas máximas; propuesta 36 h]
    "import_airspace_zones": 36,
}
# LV-658: el borrador del informe mensual se mide **por mes calendario** y no por
# antigüedad: desde este día del mes (hora local) tiene que haber una corrida correcta
# y real del mes. Con la holgura anterior de 35 días, un día 1 fallido recién se
# avisaba el día 5 del mes siguiente. Las corridas `--dry-run` no congelan nada y no
# cuentan.
MONTHLY_JOBS = {"generate_monthly_report": 2}
DRY_RUN_PREFIX = "[dry-run]"

WATCHED_JOBS = [
    "generate_alerts",
    "send_alert_digest",
    "backup",
    "backup_documents",
    "check_client_letters",
    "sync_batteries",
    "send_executive_report",
    # LV-250: sin esto, que el borrador del informe no se congelara el día 1 se
    # descubría el día 5, cuando alguien abría la pantalla para firmarlo.
    "generate_monthly_report",
    # LV-494: sin esto, «nadie consultó la fuente en 40 días» y «la fuente no cambió» se veían igual.
    "import_airspace_zones",
]


def job_health():
    """[{command, result, when, stale, never_ran}] para cada trabajo vigilado.

    Una sola consulta por comando, que es el mismo costo que tenía dentro de la
    vista. `stale` sólo se calcula para los que tienen antigüedad máxima
    declarada: `send_executive_report` es semanal y medirlo con la vara de un
    diario lo daría por atrasado casi siempre.

    Un trabajo que **nunca corrió** se informa como atrasado y además se marca,
    porque las dos situaciones se arreglan distinto: uno es un timer caído, el
    otro es un timer que nunca se instaló -- y esta app ya pagó esa confusión
    (`AGENTS.md`: "un trabajo programado nunca se registró").
    """
    from apps.core.models import JobRun

    now = timezone.now()
    rows = []
    for command in WATCHED_JOBS:
        runs = JobRun.objects.filter(command=command)
        if command in MONTHLY_JOBS:
            runs = runs.exclude(summary__startswith=DRY_RUN_PREFIX)
        run = runs.order_by("-started_at").first()
        max_age = DAILY_JOBS.get(command)
        if run is None:
            rows.append(
                {
                    "command": command,
                    "result": None,
                    "when": None,
                    "stale": True,
                    "never_ran": True,
                }
            )
            continue
        reference = run.finished_at or run.started_at
        if command in MONTHLY_JOBS:
            stale = _missing_this_month(runs, MONTHLY_JOBS[command], now)
        else:
            stale = max_age is not None and (now - reference) > timedelta(hours=max_age)
        rows.append(
            {
                "command": command,
                "result": run.result,
                "when": run.started_at,
                "stale": stale,
                "never_ran": False,
            }
        )
    return rows


def _missing_this_month(runs, from_day, now):
    """True si ya es `from_day` o más y el mes no tiene una corrida correcta."""
    from apps.core.models import JobRun

    today = timezone.localtime(now)
    if today.day < from_day:
        return False
    month_start = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return not runs.filter(
        result=JobRun.RESULT_OK, started_at__gte=month_start
    ).exists()


def failing_jobs():
    """Los trabajos vigilados que están atrasados o terminaron en error.

    "Atrasado o en error" es lo que hay que contarle a alguien: un trabajo que
    corrió y falló es tan invisible como uno que no corrió, y hasta ahora los
    dos sólo se veían entrando al centro de administración a mirar.
    """
    from apps.core.models import JobRun

    return [
        row
        for row in job_health()
        if row["stale"] or row["result"] == JobRun.RESULT_ERROR
    ]


@contextlib.contextmanager
def record_job_run(command):
    """Record a JobRun around a command, capturing failures.

    Yields a mutable dict; set `summary` on it to describe the outcome, e.g.

        with record_job_run("generate_alerts") as run:
            run["summary"] = f"{created} alerts"

    LV-119: un trabajo que **compuso correo** pone además `run["mailed"] = True`,
    y si el backend configurado no entrega —`EMAIL_HOST` vacío, que es como
    corrió `p340` durante meses— el resumen guardado lo dice **adelante**. Con
    eso el centro de administración y el historial de trabajos dejan de mostrar
    en verde una notificación que nadie recibió.

    La comprobación vive acá, y no en cada comando, porque los nueve que mandan
    correo pasan por esta función: nueve copias se habrían desincronizado, y
    basta olvidarla en uno para que ese trabajo vuelva a mentir solo. Y depende
    de `mailed` en vez de una bandera del llamador porque **la mayoría de estos
    trabajos callan cuando no hay nada que decir**: marcar "no enviado" un día
    en que no había qué enviar sería una segunda forma de mentir, y gastaría el
    aviso justo antes del día en que importa.

    A raised exception is recorded as result="error" (with the exception text as
    the summary) and then re-raised, so the command still fails loudly for the
    scheduler while leaving a durable trace.

    The row is created as "running" and only flipped to ok/error at the end: a
    process that dies without raising (scheduler kill, power loss) leaves a row
    stuck in "running" with no finished_at, which is detectable, instead of a
    permanent false success.
    """
    from apps.core.models import JobRun

    started = timezone.now()
    state = {"summary": ""}
    job = JobRun.objects.create(
        command=command, started_at=started, result=JobRun.RESULT_RUNNING
    )
    try:
        yield state
    except Exception as exc:
        logger.exception(
            "job_failed", extra={"job_command": command, "job_result": "error"}
        )
        # If the failure was a database error inside an atomic block, that
        # transaction is doomed: saving through it raises
        # TransactionManagementError, which would mask the real exception -
        # and the write would be rolled back with the transaction anyway.
        # The log line above is the durable trace in that case.
        connection = transaction.get_connection()
        if not (connection.in_atomic_block and connection.needs_rollback):
            job.result = JobRun.RESULT_ERROR
            job.summary = f"{type(exc).__name__}: {exc}"[:SUMMARY_MAX_LENGTH]
            job.finished_at = timezone.now()
            job.save(update_fields=["result", "summary", "finished_at", "updated_at"])
        raise
    job.result = JobRun.RESULT_OK
    summary = str(state.get("summary", ""))
    if state.get("mailed") and not mail_is_delivered():
        summary = f"{UNDELIVERED_SUMMARY_PREFIX}{summary}"
        logger.warning(
            "job_mail_not_delivered",
            extra={"job_command": command, "reason": undelivered_reason()},
        )
    job.summary = summary[:SUMMARY_MAX_LENGTH]
    job.finished_at = timezone.now()
    job.save(update_fields=["result", "summary", "finished_at", "updated_at"])
    logger.info(
        "job_completed",
        extra={
            "job_command": command,
            "job_result": "ok",
            "job_duration_ms": round(
                (job.finished_at - started).total_seconds() * 1000, 2
            ),
        },
    )
    return
