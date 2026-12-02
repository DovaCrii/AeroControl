"""LV-445: la sección 5 del informe mensual, «Cumplimiento del Manual (Act. 19)».

El Manual de Operaciones AOC N° 1485, Actualización N° 19 (aprobada por la DGAC el
2026-11-10), reemplaza los registros de misión y agrega otros. El informe mensual
deja de ser exigencia del Manual y pasa a ser control interno (INS-096), pero sigue
siendo **la** pieza donde la gerencia ve si lo que el Manual pide se está cumpliendo.

**Sólo lee el dominio**, como el resto de `apps.reporting`: cuenta lo que ya existe y
lo congela en el payload (`payload["manual"]`). Si el corte es anterior a la vigencia
la función devuelve `None` y **el payload no lleva la llave**: los informes de octubre
y anteriores no cambian ni un byte (el mismo mecanismo de `meta.early_cutoff`).

⚠️ **La regla que manda: sin dato es «Pendiente», nunca 0.** Un tipo de documento que
no existe todavía en la base (el LV-442 no se desplegó, o alguien lo borró) deja la
hoja en `None`, y la plantilla la dibuja ámbar punteada. «Cero REG-016» y «no sé
cuántos REG-016 hay» son afirmaciones distintas, y sólo la primera es un número.

Constantes con nombre y su fuente (Manual, Anexo B): REG-016 se carga «en un plazo no
mayor a 24 horas desde que se realizó el trabajo aéreo». La hora del vuelo no está en
el documento, así que «24 h» se mide en **días**: cargado a más tardar el día
siguiente a la misión. Se declara en el pie de la hoja.
"""

from datetime import date

from django.utils import timezone

from apps.reporting.builder import leaf, month_bounds

#: Aprobación de la DGAC: desde acá se mide. Antes de este día no hay sección.
ACT19_EFFECTIVE = date(2026, 11, 10)
ACT19_EDITION = {"code": "Act. 19", "approved_on": ACT19_EFFECTIVE.isoformat()}
#: «24 h» medido en días: cargado a más tardar el día siguiente al trabajo aéreo.
ON_TIME_DAYS = 1
#: Los tipos de documento que la sección cuenta (LV-442). Por código, no por nombre.
TYPE_CODES = {
    "mission": "flight-log",  # REG-016 Rev. 2
    "inspection": "drone-inspection",  # LVE-002 Rev. 1 (de la aeronave, vence)
    "reg018": "operator-qualification-intake",
    "reg019": "operator-theory-evaluations",
    "reg020": "rpa-service-life",
}


#: Evaluaciones del Manual por tipo (B6), en el orden en que la hoja las dibuja.
BY_KIND_ORDER = ("general", "limitations", "annual")
BY_KIND_LABELS = {
    "general": "Examen general",
    "limitations": "Limitaciones y emergencias",
    "annual": "Cuestionario anual",
}
#: Niveles de mantención (Anexo F). Rótulo fijo en español: es el documento.
LEVEL_LABELS = {"basic": "Básica", "medium": "Media", "advanced": "Avanzada"}


def manual_section_enabled():
    """LV-467: ¿se arma la sección 5 en los informes nuevos? Se lee al armar, no al
    importar, para que `override_settings` y el entorno valgan en cada llamada."""
    from django.conf import settings

    return bool(getattr(settings, "REPORT_MANUAL_SECTION_ENABLED", False))


def collect_manual(period, cutoff, centres, early=False):
    """La sección completa, o `None` si el corte es anterior a la vigencia o si el
    interruptor `REPORT_MANUAL_SECTION_ENABLED` (LV-467) está apagado."""
    if not manual_section_enabled() or cutoff < ACT19_EFFECTIVE:
        return None
    start, _end = month_bounds(period)
    window = (max(start, ACT19_EFFECTIVE), cutoff)
    type_ids = _type_ids()
    fleet = _fleet(cutoff)
    roster = _roster(cutoff)
    return {
        "edition": dict(ACT19_EDITION),
        "window": {"from": window[0].isoformat(), "to": cutoff.isoformat()},
        "missions": collect_mission_records(
            period, window, centres, type_ids["mission"], early
        ),
        "inspections": collect_inspections(
            fleet, cutoff, type_ids["inspection"], type_ids["reg020"], early
        ),
        "evaluations": collect_evaluations(
            roster, cutoff, type_ids["reg018"], type_ids["reg019"], early
        ),
        "maintenance": collect_maintenance(window, cutoff, fleet, early),
    }


def _type_ids():
    """`{clave: pk o None}`. **Sin filtrar `is_active`**: un tipo archivado existe."""
    from apps.compliance.models import DocumentType

    found = dict(
        DocumentType.objects.filter(code__in=TYPE_CODES.values()).values_list(
            "code", "pk"
        )
    )
    return {key: found.get(code) for key, code in TYPE_CODES.items()}


def fleet_queryset(cutoff):
    """La flota al corte como queryset: el universo de `panel_readiness`.

    LV-463: `fleet.py` (estado de la flota) parte de **esta misma definición**, no de
    una copia: dos recortes de «la flota al corte» son dos totales que discrepan.
    """
    from apps.registry.selectors import operational_fleet

    return (
        operational_fleet()
        .filter(created_at__date__lte=cutoff)
        .order_by("registration")
    )


def _fleet(cutoff):
    """La flota al corte: `[(pk, matrícula)]`, el universo de `panel_readiness`."""
    return list(fleet_queryset(cutoff).values_list("pk", "registration"))


def _roster(cutoff):
    """El padrón al corte: `[pk]` de operadores."""
    from apps.registry.selectors import operational_roster

    return list(
        operational_roster(cutoff)
        .filter(created_at__date__lte=cutoff)
        .values_list("pk", flat=True)
    )


def _documents(content_model, ids, type_ids, cutoff, early):
    """Documentos vigentes de esos sujetos y tipos, una sola consulta."""
    from django.contrib.contenttypes.models import ContentType

    from apps.compliance.models import Document

    queryset = Document.objects.filter(
        is_active=True,
        is_current_version=True,
        content_type=ContentType.objects.get_for_model(content_model),
        object_id__in=ids,
        doc_type_id__in=[pk for pk in type_ids if pk is not None],
    )
    if early:
        # «Lo cargado después de congelar no se cuenta»: en un corte anticipado el
        # documento creado después del corte todavía no existía.
        queryset = queryset.filter(created_at__date__lte=cutoff)
    return queryset


# -- REG-016 por centro de costo ---------------------------------------------------


def _classify(issue_date, created_at, source_reference):
    """`on_time`, `late` o `not_assessable` para un REG-016.

    Sin fecha de misión, o importado en lote (su `created_at` es la fecha de la
    importación, no la de carga real), no se puede medir el plazo: **sin evaluar**,
    nunca «a tiempo» ni «fuera de plazo».
    """
    if issue_date is None or source_reference:
        return "not_assessable"
    loaded = timezone.localtime(created_at).date()
    return "on_time" if (loaded - issue_date).days <= ON_TIME_DAYS else "late"


def _reviewed_within_24h(centre_ids, window, cutoff, early):
    """`(revisados en plazo, total de revisiones)` o `(None, 0)` si no hay que medir.

    LV-459 (M2): el total es el **denominador** de «revisados en 24 h»: sin él, «2»
    no dice si de 2 o de 40.

    REG-016 revisados dentro del plazo, o `None` si no hay revisiones que medir.

    Una revisión cuenta por su fecha de misión (la ventana del informe). En un corte
    anticipado lo revisado después del corte todavía no estaba revisado. Una sola
    consulta: el total decide entre «Pendiente» (ninguna revisión abierta) y un número.
    """
    from django.db.models import Count, F, Q

    from apps.compliance.models import MissionReview

    on_time = Q(
        status__in=MissionReview.TERMINAL_STATUSES,
        reviewed_at__date__lte=F("due_on"),
    )
    if early:
        on_time &= Q(reviewed_at__date__lte=cutoff)
    totals = MissionReview.objects.filter(
        is_active=True, cost_center_id__in=centre_ids, mission_date__range=window
    ).aggregate(total=Count("pk"), on_time=Count("pk", filter=on_time))
    return (totals["on_time"] if totals["total"] else None), totals["total"]


def collect_mission_records(period, window, centres, type_id, early):
    from django.contrib.contenttypes.models import ContentType
    from apps.compliance.models import Document, MonthlyComplianceReview
    from apps.compliance.monthly import filed_on
    from apps.operations.models import FlightRecord
    from apps.registry.models import CostCenter

    cutoff = window[1]
    ids = [centre.pk for centre in centres]
    centre_ids = set(ids)

    def kpi(value):
        return leaf(value, "compliance", cutoff)

    # Misiones voladas: pares (faena, día) distintos de la bitácora digital. Si la
    # bitácora no se usa no hay ninguna fila, y «cero vuelos cargados» no es «cero
    # misiones»: queda pendiente.
    # LV-459 (A7): la misión es de la **faena del permiso con que se voló**, no de la
    # de la aeronave: una aeronave de otra faena que vuela con el permiso de ésta es
    # una misión de ésta. Sin permiso (`permission` nulo) cae a la faena de la
    # aeronave, que es lo único que se sabe.
    from django.db.models.functions import Coalesce

    mission_centre = Coalesce("permission__cost_center_id", "aircraft__cost_center_id")
    missions = set(
        FlightRecord.objects.annotate(mission_centre=mission_centre)
        .filter(
            is_active=True,
            mission_centre__in=ids,
            actual_date__range=window,
        )
        .values_list("mission_centre", "actual_date")
        .distinct()
    )

    reviews = dict(
        MonthlyComplianceReview.objects.filter(
            is_active=True, cost_center_id__in=ids, period=month_bounds(period)[0]
        ).values_list("cost_center_id", "status")
    )

    counts = {pk: {"on_time": 0, "late": 0, "not_assessable": 0} for pk in ids}
    filed = set()
    if type_id is not None:
        documents = Document.objects.annotate(filed_on=filed_on()).filter(
            is_active=True,
            is_current_version=True,
            doc_type_id=type_id,
            content_type=ContentType.objects.get_for_model(CostCenter),
            object_id__in=ids,
            filed_on__range=window,
        )
        if early:
            documents = documents.filter(created_at__date__lte=cutoff)
        for object_id, issue_date, created_at, source, day in documents.values_list(
            "object_id", "issue_date", "created_at", "source_reference", "filed_on"
        ):
            if object_id not in centre_ids:  # pragma: no cover - filtrado arriba
                continue
            counts[object_id][_classify(issue_date, created_at, source)] += 1
            filed.add((object_id, day))

    rows = []
    for centre in centres:
        own = counts[centre.pk]
        rows.append(
            {
                "code": centre.code,
                "name": centre.name,
                "records": (sum(own.values()) if type_id is not None else None),
                "on_time": own["on_time"] if type_id is not None else None,
                "late": own["late"] if type_id is not None else None,
                "not_assessable": (
                    own["not_assessable"] if type_id is not None else None
                ),
                "review": reviews.get(centre.pk),
            }
        )

    def total(key):
        if type_id is None:
            return kpi(None)
        return kpi(sum(own[key] for own in counts.values()))

    records_total = (
        kpi(sum(sum(own.values()) for own in counts.values()))
        if type_id is not None
        else kpi(None)
    )
    reviews = _reviewed_within_24h(ids, window, cutoff, early)
    kpis = {
        "records_total": records_total,
        "records_on_time": total("on_time"),
        "records_late": total("late"),
        # Los que se pueden medir contra el plazo: el denominador de «en plazo».
        "records_assessable": (
            kpi(sum(own["on_time"] + own["late"] for own in counts.values()))
            if type_id is not None
            else kpi(None)
        ),
        "records_not_assessable": total("not_assessable"),
        "centres_with_records": kpi(
            sum(1 for own in counts.values() if sum(own.values()))
            if type_id is not None
            else None
        ),
        "centres_operating": kpi(len(centres)),
        "missions_flown": kpi(len(missions) if missions else None),
        "missions_without_record": kpi(
            sum(1 for pair in missions if pair not in filed)
            if missions and type_id is not None
            else None
        ),
        # El REG-016 se revisa dentro de 24 h (LV-447): las revisadas a más tardar el
        # día del plazo. Sin ninguna revisión abierta en la ventana no hay dato:
        # Pendiente, no cero. Sólo se recalcula al construir un informe nuevo.
        "reviewed_within_24h": kpi(reviews[0]),
        # LV-459 (M2): el denominador, aparte. Sin revisiones es Pendiente, no 0.
        "reviews_total": kpi(reviews[1] or None),
    }
    return {"rows": rows, "kpis": kpis}


# -- LVE-002 por aeronave ----------------------------------------------------------


def collect_inspections(fleet, cutoff, inspection_id, reg020_id, early):
    from apps.registry.models import Aircraft

    def kpi(value):
        return leaf(value, "compliance", cutoff)

    ids = [pk for pk, _registration in fleet]
    docs = {}
    if ids and (inspection_id is not None or reg020_id is not None):
        for object_id, type_pk, expiry in _documents(
            Aircraft, ids, (inspection_id, reg020_id), cutoff, early
        ).values_list("object_id", "doc_type_id", "expiry_date"):
            docs.setdefault((object_id, type_pk), []).append(expiry)

    states = {"in_force": 0, "lapsed": 0, "undated": 0, "missing": 0}
    gaps = []
    if inspection_id is not None:
        for pk, registration in fleet:
            expiries = docs.get((pk, inspection_id))
            if not expiries:
                state = "missing"
            else:
                dated = [day for day in expiries if day is not None]
                if not dated:
                    state = "undated"
                else:
                    state = "in_force" if max(dated) >= cutoff else "lapsed"
            states[state] += 1
            if state != "in_force":
                gaps.append(registration)

    if reg020_id is None:
        reg020 = kpi(None)
    else:
        reg020 = kpi(
            sum(
                1
                for pk, _registration in fleet
                if any(
                    day is None or day >= cutoff
                    for day in docs.get((pk, reg020_id), [])
                )
            )
        )
    known = inspection_id is not None
    return {
        "kpis": {
            "fleet": leaf(len(fleet), "registry", cutoff),
            "in_force": kpi(states["in_force"] if known else None),
            "lapsed": kpi(states["lapsed"] if known else None),
            "undated": kpi(states["undated"] if known else None),
            "missing": kpi(states["missing"] if known else None),
            "reg020_aircraft": reg020,
        },
        "gaps": sorted(gaps),
    }


# -- Evaluaciones teóricas y registros de operadores --------------------------------


def collect_evaluations(roster, cutoff, reg018_id, reg019_id, early):
    from apps.registry.models import KnowledgeAssessment, Operator

    def kpi(value):
        return leaf(value, "registry", cutoff)

    # Semántica LV-439: vigente es el último intento **aprobado** al corte; un
    # reprobado posterior no lo anula. `expires_on` nulo = no vence por calendario
    # (examen general y limitaciones, LV-444): cuenta como vigente, nunca falla.
    attempts = {}
    if roster:
        for (
            operator_id,
            passed,
            expires_on,
            taken_at,
            kind,
            family_id,
        ) in KnowledgeAssessment.objects.filter(
            is_active=True, operator_id__in=roster
        ).values_list(
            "operator_id",
            "passed",
            "expires_on",
            "taken_at",
            "kind",
            "aircraft_family_id",
        ):
            if timezone.localtime(taken_at).date() > cutoff:
                continue
            attempts.setdefault(operator_id, []).append(
                (taken_at, passed, expires_on, kind, family_id)
            )

    def in_force(expires_on):
        return expires_on is None or expires_on >= cutoff

    counts = {"in_force": 0, "lapsed": 0, "failed_only": 0, "never": 0}
    for operator_id in roster:
        own = attempts.get(operator_id, [])
        passed = sorted((a for a in own if a[1]), key=lambda a: a[0])
        if passed:
            counts["in_force" if in_force(passed[-1][2]) else "lapsed"] += 1
        elif own:
            counts["failed_only"] += 1
        else:
            counts["never"] += 1

    # Act. 19 (B6): con al menos un intento de un tipo nuevo en el padrón al corte, la
    # hoja habla por tipo. Sin ninguno, el informe sigue rotulando la prueba previa.
    act19 = any(
        a[3] != KnowledgeAssessment.KIND_LEGACY
        for own in attempts.values()
        for a in own
    )
    # En `lv158` la hoja no dibuja nada por tipo: lista vacía, no doce hojas
    # «Pendiente» que inflarían el aviso de indicadores pendientes.
    by_kind = (
        [_kind_row(kind, roster, attempts, in_force, kpi) for kind in BY_KIND_ORDER]
        if act19
        else []
    )

    held = {}
    wanted = (reg018_id, reg019_id)
    if roster and any(pk is not None for pk in wanted):
        for object_id, type_pk, expiry in _documents(
            Operator, roster, wanted, cutoff, early
        ).values_list("object_id", "doc_type_id", "expiry_date"):
            if expiry is None or expiry >= cutoff:
                held.setdefault(type_pk, set()).add(object_id)

    def with_record(type_pk):
        return kpi(None if type_pk is None else len(held.get(type_pk, ())))

    return {
        "format": "act19" if act19 else "lv158",
        "kpis": {
            "roster": kpi(len(roster)),
            "in_force": kpi(counts["in_force"]),
            "lapsed": kpi(counts["lapsed"]),
            "failed_only": kpi(counts["failed_only"]),
            "never": kpi(counts["never"]),
            "reg018_operators": with_record(reg018_id),
            "reg019_operators": with_record(reg019_id),
        },
        "by_kind": by_kind,
    }


def _kind_row(kind, roster, attempts, in_force, kpi):
    """Una línea por tipo de evaluación del Manual: vigentes, vencidas, sin rendir.

    Vigente: el último intento **aprobado** de ese tipo al corte sigue vigente. Para
    los tipos por familia de aeronave (limitaciones, anual) se mira el último aprobado
    **de cada familia**: vigente si alguna lo está, vencida si tiene aprobados pero
    ninguno vigente. `failed_only`: sólo reprobados de ese tipo. `never`: ningún
    intento de ese tipo. Sólo se llama en formato `act19`.
    """
    from apps.registry.models import KnowledgeAssessment

    row = {"kind": kind, "label": BY_KIND_LABELS[kind]}
    per_family = kind in KnowledgeAssessment.FAMILY_KINDS
    counts = {"in_force": 0, "lapsed": 0, "failed_only": 0, "never": 0}
    for operator_id in roster:
        own = [a for a in attempts.get(operator_id, []) if a[3] == kind]
        if not own:
            counts["never"] += 1
            continue
        latest = {}
        for taken_at, passed, expires_on, _kind, family_id in sorted(
            (a for a in own if a[1]), key=lambda a: a[0]
        ):
            latest[family_id if per_family else None] = expires_on
        if not latest:
            counts["failed_only"] += 1
        elif any(in_force(expires_on) for expires_on in latest.values()):
            counts["in_force"] += 1
        else:
            counts["lapsed"] += 1
    row.update({key: kpi(value) for key, value in counts.items()})
    return row


# -- Mantenciones ------------------------------------------------------------------


def collect_maintenance(window, cutoff, fleet=None, early=False):
    from django.db.models import Count, Q

    from apps.maintenance.models import LEVEL_RANK, MaintenanceRecord

    # `is_active=True` es el mismo criterio que `MaintenanceRecordList`: un registro
    # anulado queda archivado y no sale de la lista ni de acá.
    records = MaintenanceRecord.objects.filter(is_active=True)
    # LV-459 (M3): las mantenciones son **de la flota del informe** (`_fleet`, el
    # mismo universo que la LVE-002 y los niveles), no de toda la base: una aeronave
    # dada de baja o creada después del corte no cuenta. Y en un corte anticipado,
    # nada creado después del corte (lo cerrado después ya queda fuera por fecha).
    # `fleet=None` es el llamado antiguo, sin flota que acotar.
    if fleet is not None:
        records = records.filter(aircraft_id__in=[pk for pk, _registration in fleet])
    if early:
        records = records.filter(created_at__date__lte=cutoff)
    counted = records.aggregate(
        completed=Count("pk", filter=Q(completed_date__range=window)),
        open=Count(
            "pk",
            filter=Q(created_at__date__lte=cutoff)
            & (Q(completed_date__isnull=True) | Q(completed_date__gt=cutoff)),
        ),
    )

    def kpi(value):
        return leaf(value, "maintenance", cutoff)

    levels = _level_counts(fleet or (), cutoff)
    return {
        "kpis": {
            "completed_in_window": kpi(counted["completed"]),
            "open_at_cutoff": kpi(counted["open"]),
            "due_by_level": kpi(levels["overdue"]),
            "due_soon_by_level": kpi(levels["soon"]),
            "level_without_data": kpi(levels["without_data"]),
        },
        # Sin nada que medir no hay detalle por nivel (el total ya es Pendiente).
        "levels": []
        if levels["overdue"] is None
        else [
            {
                "level": code,
                "label": LEVEL_LABELS[code],
                "overdue": kpi(levels["by_level"][code]["overdue"]),
                "soon": kpi(levels["by_level"][code]["soon"]),
            }
            for code in LEVEL_RANK
        ],
    }


def _level_counts(fleet, cutoff):
    """Aeronaves con algún nivel vencido o próximo al corte (Anexo F).

    Una pasada, `level_statuses` una vez por aeronave. **Sin dato es `None`, nunca 0**:
    si ninguna aeronave tiene un nivel con dato (flota vacía, sin programa, o sin
    mantención de la cual contar) los totales van en `None`; lo mismo cada nivel que
    ninguna aeronave puede medir. Una aeronave vencida en dos niveles cuenta 1 en el
    total y 1 en cada nivel. «Próximas» son las que tienen algún nivel por vencer y
    ninguno vencido.

    ⚠️ Las horas son las **registradas al construir el informe** (`AircraftLogbook`):
    la bitácora no guarda las horas de un día pasado. Las fechas sí son las del corte.
    """
    from apps.maintenance.levels import NO_DATA, OVERDUE, SOON, level_statuses
    from apps.maintenance.models import LEVEL_RANK
    from apps.registry.models import Aircraft

    ids = [pk for pk, _registration in fleet]
    by_level = {code: {"overdue": 0, "soon": 0, "data": 0} for code in LEVEL_RANK}
    overdue = soon = without_data = with_data = 0
    for aircraft in Aircraft.objects.filter(pk__in=ids) if ids else ():
        statuses = level_statuses(aircraft, today=cutoff)
        measured = [s for s in statuses if s.state != NO_DATA]
        if not measured:
            without_data += 1
            continue
        with_data += 1
        for status in measured:
            by_level[status.level]["data"] += 1
            if status.state == OVERDUE:
                by_level[status.level]["overdue"] += 1
            elif status.state == SOON:
                by_level[status.level]["soon"] += 1
        states = {s.state for s in measured}
        if OVERDUE in states:
            overdue += 1
        elif SOON in states:
            soon += 1

    def known(value, has_data):
        return value if has_data else None

    return {
        "overdue": known(overdue, with_data),
        "soon": known(soon, with_data),
        "without_data": without_data,
        "by_level": {
            code: {
                "overdue": known(own["overdue"], own["data"]),
                "soon": known(own["soon"], own["data"]),
            }
            for code, own in by_level.items()
        },
    }
