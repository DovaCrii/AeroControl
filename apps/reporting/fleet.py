"""LV-463: la flota al corte y el registro de incidentes del informe mensual.

**Sólo lee el dominio y lo congela**, como el resto de `apps.reporting`. La definición
de «no operativo» es `apps.operations.grounding` (LV-462): la misma lista que usa
«¿Puedo volar?». Acá sólo se arma el insumo —cobertura de permisos, taller, documentos
y niveles **al corte**— y se traduce el resultado a hojas del payload.

## Todo al corte, aunque el informe se arme después

El informe de noviembre se arma el 01-12 con corte 30-11. Las cifras usan lo que existía
al corte: aeronaves y permisos con `created_at` ≤ corte (como `manual._fleet`), permisos
con `status_at_cutoff`, taller con el historial de mantención, documentos con la versión
vigente al corte y niveles ignorando lo terminado después. **Única excepción: el
incidente cuenta por la fecha del hecho** (`detected_on`) aunque se cargue en diciembre.

## Lo que no se puede reconstruir lleva `as_of="built_on"` («†»)

Cada motivo de la flota trae `{code, since, as_of}`. `as_of="built_on"` dice que el dato
vale **a la fecha en que se armó el informe** porque la aplicación no guarda su historial:
el estado de la aeronave (activa / dañada / en mantención), su faena y el seguro cuando no
hay un documento de póliza al corte (una renovación posterior tapa el vencimiento: límite
conocido). Se declara en `MAPPING.md` y la hoja lo marca con «†».

## Sin dato es Pendiente, nunca 0

Los indicadores de incidentes valen `None` cuando no se pueden afirmar (algún incidente
con daños o lesiones sin completar). El lector ve «Pendiente». Una flota vacía al corte,
en cambio, es un dato («se miró y no hay ninguna»): los indicadores de flota valen 0.
"""

from datetime import date, timedelta

from django.utils import timezone

from apps.reporting.builder import leaf, month_bounds

#: LV-468 — decisión del usuario (2026-12-02): en el INFORME un dron es «no operativo»
#: solo por estas familias de motivo, y no por inscripción, permiso, documentos
#: vencidos, nivel de mantención ni falta de faena: «acá solo deben estar los informes, o
#: cuando se lleva a servicio técnico, o cuando vence el seguro». (a) seguro vencido o
#: sin fecha; (b) en servicio técnico; (c) dañado o fuera de servicio. Lista blanca
#: aplicada solo en esta capa: `grounding` y «¿Puedo volar?» siguen con todos sus motivos.
REPORT_GROUNDING_CODES = frozenset(
    {
        "insurance_expired",
        "insurance_missing",
        "workshop",
        "airframe_maintenance",
        "airframe_damaged",
        "airframe_retired",
    }
)

#: «24 h» medido en días, igual que REG-016 (`manual.ON_TIME_DAYS`): el informe escrito
#: a más tardar el día siguiente al hecho.
REPORT_DAYS = 1
#: Plazo del análisis de causa del incidente.
ANALYSIS_DAYS = 5

#: Los estados de inscripción de la aeronave y del piloto de un incidente (`None` es
#: «Pendiente»: no se cargó ni el equipo ni la persona).
REGISTERED = "registered"
NOT_NAMED = "not_named"
NOT_REGISTERED = "not_registered"


def _local_date(stamp):
    return timezone.localtime(stamp).date()


def _iso(value):
    return value.isoformat() if value else None


# -- La flota al corte -----------------------------------------------------------


class Fleet:
    """Lo que `collect_fleet` calculó y los incidentes reutilizan (sin volver a consultar)."""

    def __init__(self, aircraft, docs, status, groups):
        self.aircraft = aircraft  # [Aircraft] al corte, por matrícula
        self.by_pk = {item.pk: item for item in aircraft}
        self.docs = docs  # {str(pk): [Document]} vigentes al corte
        self.status = status  # el bloque del payload: {"rows": [...]}
        self.groups = groups  # {código de faena: columnas de la cobertura}


def _coverage(permits, upcoming):
    """`(vigentes, pendientes)`: `{código de faena: {matrículas}}` nombradas por permisos.

    Cubre **sólo un permiso vigente** (`in_force`, ya reconstruido al corte). Lo que está
    en trámite o aprobado con vigencia futura se cuenta aparte: no habilita a volar.
    """
    in_force, pending = {}, {}
    for row in permits:
        target = in_force if row["in_force"] else pending
        if not row["in_force"] and row["status"] != "requested":
            continue  # aprobado vencido sin cerrar: ni habilita ni está en trámite
        target.setdefault(row["cost_centre"], set()).update(row["aircraft"])
    for row in upcoming:
        pending.setdefault(row["cost_centre"], set()).update(row["aircraft"])
    return in_force, pending


def _named_by(permits):
    """LV-472: `{matrícula: [(folio, faena, vence)]}` de los permisos VIGENTES que la nombran.

    Sale de las mismas filas de permisos que `_coverage`, sin consultas: es lo que
    permite decir de cada dron **qué permisos lo nombran** y hasta cuándo.
    """
    named = {}
    for row in permits:
        if not row["in_force"]:
            continue
        for registration in row["aircraft"]:
            named.setdefault(registration, []).append(
                (row["folio"], row["cost_centre"], row["valid_until"])
            )
    return named


def _naming(registration, code, named):
    """`(named_in, named_until, named_elsewhere)` de un dron (ver `collect_fleet`)."""
    own = [entry for entry in named.get(registration, ()) if entry[1] == code]
    other = [entry for entry in named.get(registration, ()) if entry[1] != code]
    return (
        sorted(entry[0] for entry in own),
        max((entry[2] for entry in own), default=None),
        sorted(entry[0] for entry in other),
    )


def _workshop_at(pks, cutoff):
    """`{str(pk): Hold}` de las aeronaves **en taller al corte** (2 consultas).

    Estado de la mantención al corte con `_status_at` sobre `MaintenanceHistory` y sólo
    con registros creados hasta el corte. El «desde» es la primera entrada a taller con
    historial hasta el corte; sin historial se usa `status_changed_at` si no es
    posterior al corte, y si no, `None` (Pendiente).
    """
    from django.db.models import Min, Q

    from apps.maintenance.models import MaintenanceHistory, MaintenanceRecord
    from apps.operations.grounding import Hold
    from apps.reporting.builder import _status_at

    workshop = MaintenanceRecord.WORKSHOP_STATUSES
    records = list(
        MaintenanceRecord.objects.filter(
            aircraft_id__in=pks, is_active=True, created_at__date__lte=cutoff
        ).annotate(
            entered=Min(
                "history__created_at",
                filter=Q(
                    history__new_status__in=workshop,
                    history__created_at__date__lte=cutoff,
                ),
            )
        )
    )
    if not records:
        return {}
    was = _status_at(records, MaintenanceHistory, "record", cutoff)
    held = [record for record in records if was[record.pk] in workshop]
    held.sort(
        key=lambda record: (
            record.scheduled_date is not None,
            record.scheduled_date or date.min,
        )
    )
    holds = {}
    for record in held:  # ascendente: la de fecha más reciente queda al final
        stamp = record.entered
        if stamp is None and record.status_changed_at:
            if _local_date(record.status_changed_at) <= cutoff:
                stamp = record.status_changed_at
        holds[str(record.aircraft_id)] = Hold(
            since=_local_date(stamp) if stamp else None
        )
    return holds


def _insurance_at_cutoff(reasons, docs, cutoff):
    """Ajusta los motivos de seguro con la póliza **al corte**, si existe.

    Con un documento de seguro con vencimiento creado hasta el corte, manda su fecha
    (`as_of="cutoff"`). Sin él, el seguro sale de `Aircraft.insurance_expiry` —que es el
    de hoy, no guarda historial— y el motivo lleva `as_of="built_on"`.
    """
    from apps.operations.grounding import Reason

    dated = [
        document.expiry_date
        for document in docs
        if document.doc_type.is_insurance and document.expiry_date is not None
    ]
    if not dated:
        return [
            reason._replace(as_of="built_on")
            if reason.code.startswith("insurance_")
            else reason
            for reason in reasons
        ]
    expiry = max(dated)
    adjusted = []
    placed = False
    for reason in reasons:
        if not reason.code.startswith("insurance_"):
            adjusted.append(reason)
        elif not placed and expiry < cutoff:
            adjusted.append(Reason("insurance_expired", expiry, "cutoff"))
            placed = True
    if expiry < cutoff and not placed:
        adjusted.insert(0, Reason("insurance_expired", expiry, "cutoff"))
    return adjusted


def _single_insurance_reason(reasons, docs, cutoff):
    """LV-466: una póliza vencida es un solo motivo, no dos.

    `grounding` cuenta el seguro (`insurance_*`) y además todo documento vencido, y la
    póliza JAC es un documento: vencida sale como `insurance_expired` **y**
    `document_expired`. En el informe se quita `document_expired` cuando todo lo vencido
    es de tipo seguro y ya hay motivo de seguro. `grounding` no se toca.
    """
    codes = {reason.code for reason in reasons}
    if "document_expired" not in codes or not codes & {
        "insurance_expired",
        "insurance_missing",
    }:
        return reasons
    expired = [
        document
        for document in docs
        if document.expiry_date is not None and document.expiry_date < cutoff
    ]
    if any(not document.doc_type.is_insurance for document in expired):
        return reasons
    return [reason for reason in reasons if reason.code != "document_expired"]


def collect_fleet(cutoff, permits, upcoming=()):
    """`Fleet`: el estado de cada aeronave al corte y las columnas por faena.

    Sin aeronaves al corte no hay nada que juzgar: no se hace ninguna consulta más.
    """
    from apps.operations.grounding import fleet_grounding, load_documents
    from apps.reporting.manual import fleet_queryset

    aircraft = list(fleet_queryset(cutoff).select_related("cost_center"))
    if not aircraft:
        return Fleet([], {}, {"rows": []}, {})

    in_force, pending = _coverage(permits, upcoming)
    named = _named_by(permits)

    def code_of(item):
        return item.cost_center.code if item.cost_center_id else None

    covered = {
        item.pk
        for item in aircraft
        if code_of(item) and item.registration in in_force.get(code_of(item), ())
    }
    pks = [item.pk for item in aircraft]
    reasons_by_pk = fleet_grounding(
        aircraft,
        cutoff,
        covered,
        as_of=cutoff,
        workshop_at=_workshop_at(pks, cutoff),
    )
    docs = load_documents(pks, at=cutoff)

    rows = []
    groups = {}
    for item in aircraft:
        code = code_of(item)
        reasons = _insurance_at_cutoff(
            reasons_by_pk[item.pk], docs[str(item.pk)], cutoff
        )
        reasons = _single_insurance_reason(reasons, docs[str(item.pk)], cutoff)
        reasons = [r for r in reasons if r.code in REPORT_GROUNDING_CODES]
        if item.pk in covered:
            permit = "in_force"
        elif code and item.registration in pending.get(code, ()):
            permit = "pending"
        else:
            permit = None
        named_in, named_until, named_elsewhere = _naming(item.registration, code, named)
        rows.append(
            {
                "registration": item.registration,
                "cost_centre": code,
                "operational": not reasons,
                "permit": permit,
                "reasons": [
                    {"code": r.code, "since": _iso(r.since), "as_of": r.as_of}
                    for r in reasons
                ],
                # LV-472 (layout 3): los folios VIGENTES de SU faena que nombran al dron,
                # la fecha más tardía entre ellos (`None` si ninguno) y los folios
                # vigentes de OTRA faena que lo nombran (no lo dejan operar acá, pero
                # el informe lo dice).
                "named_in": named_in,
                "named_until": named_until,
                "named_elsewhere": named_elsewhere,
            }
        )
        if code is None:
            continue
        group = groups.setdefault(
            code,
            {
                "fleet_total": 0,
                "fleet_covered": 0,
                "fleet_covered_pending": 0,
                "fleet_uncovered": [],
            },
        )
        group["fleet_total"] += 1
        # LV-468: «operativo con permiso» = operativo (con la definición reducida del
        # informe) Y nombrado por un permiso vigente de su faena.
        if not reasons and item.pk in covered:
            group["fleet_covered"] += 1
        if item.pk not in covered:
            group["fleet_uncovered"].append(item.registration)
            if permit == "pending":
                group["fleet_covered_pending"] += 1
    return Fleet(aircraft, docs, {"rows": rows}, groups)


def apply_to_cost_centres(cost_centres, fleet):
    """Suma a cada fila de la cobertura sus columnas de drones. Sin consultas por faena.

    Una faena sin aeronaves lleva ceros **reales** (la flota existe y ninguna es suya);
    con la flota entera vacía no se agrega nada (no se sabe, no es cero).
    """
    if not fleet.aircraft:
        return
    for row in cost_centres:
        group = fleet.groups.get(row["code"])
        row.update(
            group
            or {
                "fleet_total": 0,
                "fleet_covered": 0,
                "fleet_covered_pending": 0,
                "fleet_uncovered": [],
            }
        )


def fleet_kpis(fleet, cutoff):
    """Las tres hojas de flota. Una flota vacía al corte es un dato («se miró y no hay
    ninguna»): valen 0, no Pendiente."""
    rows = fleet.status["rows"]
    return {
        "aircraft_total": leaf(len(rows), "registry", cutoff),
        "aircraft_not_operational": leaf(
            sum(1 for row in rows if row["reasons"]), "operations", cutoff
        ),
        "aircraft_without_permit": leaf(
            sum(1 for row in rows if row["permit"] != "in_force"),
            "operations",
            cutoff,
        ),
    }


# -- Registro de incidentes -------------------------------------------------------


def _pilot_state(finding, fleet_permits, folios_of):
    """`registered` / `not_named` / `not_registered` / `None` (ver el módulo)."""
    from apps.registry.selectors import operational_roster

    if finding.external_pilot:
        return NOT_REGISTERED
    if finding.pilot_id is None:
        return None
    day = finding.detected_on
    pilot = finding.pilot
    if (
        pilot.credential_expiry is None
        or pilot.credential_expiry < day
        or not operational_roster(day)
        .filter(pk=pilot.pk, created_at__date__lte=day)
        .exists()
    ):
        return NOT_REGISTERED
    centre = finding.cost_center.code if finding.cost_center_id else None
    named = folios_of.get(pilot.pk, set())
    iso = day.isoformat()
    for row in fleet_permits:
        if (
            row["cost_centre"] == centre
            and row["status"] == "approved"
            and row["folio"] in named
            and row["valid_from"]
            and row["valid_until"]
            and row["valid_from"] <= iso <= row["valid_until"]
        ):
            return REGISTERED
    return NOT_NAMED


def _aircraft_state(finding, fleet, permits):
    """Lo mismo para el equipo: flota al corte, seguro a la fecha, certificado de
    inscripción y nombrada por un permiso vigente a la fecha de su faena.

    Devuelve `(estado, causa)`; `causa` es `"insurance"` cuando el equipo no figura
    inscrito sólo porque su seguro estaba vencido (LV-477), y `None` en el resto."""
    from apps.operations.grounding import registration_enforced, registration_gap

    if finding.external_aircraft:
        return NOT_REGISTERED, None
    if finding.aircraft_id is None:
        return None, None
    day = finding.detected_on
    item = fleet.by_pk.get(finding.aircraft_id)
    if item is None or _local_date(item.created_at) > day:
        return NOT_REGISTERED, None
    docs = fleet.docs.get(str(item.pk), [])
    dated = [
        d.expiry_date
        for d in docs
        if d.doc_type.is_insurance and d.expiry_date is not None
    ]
    expiry = max(dated) if dated else item.insurance_expiry
    if expiry is None or expiry < day:
        # LV-477 (7e): la causa propia («seguro vencido»), no «no inscrito en la flota».
        return NOT_REGISTERED, "insurance"
    # LV-468: solo si la exigencia está encendida (apagada, la falta no se juzga).
    if registration_enforced() and registration_gap(docs):
        return NOT_REGISTERED, None
    centre = finding.cost_center.code if finding.cost_center_id else None
    iso = day.isoformat()
    for row in permits:
        if (
            row["cost_centre"] == centre
            and row["status"] == "approved"
            and item.registration in row["aircraft"]
            and row["valid_from"]
            and row["valid_until"]
            and row["valid_from"] <= iso <= row["valid_until"]
        ):
            return REGISTERED, None
    return NOT_NAMED, None


def _deadlines(finding):
    """Los plazos del incidente. El aviso de 1 h no tiene dato en la app: Pendiente."""
    day = finding.detected_on
    report_due = day + timedelta(days=REPORT_DAYS)
    written = finding.written_report_on
    return {
        "notice_1h": None,
        "report_24h": {
            "due": report_due.isoformat(),
            "done_on": _iso(written),
            "on_time": None if written is None else written <= report_due,
        },
        "analysis_5d": {"due": (day + timedelta(days=ANALYSIS_DAYS)).isoformat()},
    }


def incident_open_at(item, cutoff):
    """LV-466: ¿seguía abierto el incidente al corte?

    Manda `closed_at` (fecha local): abierto si es nulo o posterior al corte. Sin
    `closed_at` —cierres antiguos, anteriores al campo— se usa `status`, que es lo único
    que hay.
    """
    from apps.compliance.models import NonConformity

    if item.closed_at is None:
        return item.status != NonConformity.STATUS_CLOSED
    return _local_date(item.closed_at) > cutoff


def _status_at_cutoff(item, cutoff):
    from apps.compliance.models import NonConformity

    state = (
        NonConformity.STATUS_OPEN
        if incident_open_at(item, cutoff)
        else NonConformity.STATUS_CLOSED
    )
    return state, str(dict(NonConformity.STATUS_CHOICES)[state])


def _permits_covering(findings, permits):
    """Los permisos vivos al corte más los que **cubrían el día de algún hecho** aunque
    hayan vencido después (o antes del corte). Una sola consulta; filas con la misma forma
    que las del payload (`cost_centre`, `status`, `folio`, `aircraft`, vigencia)."""
    from apps.operations.models import FlightPermission

    days = {item.detected_on for item in findings}
    if not days:
        return permits
    known = {row["folio"] for row in permits}
    extra = list(permits)
    covered = (
        FlightPermission.objects.filter(
            status__in=(
                FlightPermission.STATUS_APPROVED,
                FlightPermission.STATUS_COMPLETED,
                FlightPermission.STATUS_EXPIRED,
            ),
            valid_from__lte=max(days),
            valid_until__gte=min(days),
        )
        .exclude(internal_folio__in=known)
        .select_related("cost_center")
        .prefetch_related("aircraft_fleet")
    )
    for permit in covered:
        extra.append(
            {
                "folio": permit.internal_folio,
                "cost_centre": permit.cost_center.code,
                # Estuvo aprobado el día del hecho (hoy puede figurar caducado).
                "status": FlightPermission.STATUS_APPROVED,
                "aircraft": [a.registration for a in permit.aircraft_fleet.all()],
                "valid_from": permit.valid_from.isoformat(),
                "valid_until": permit.valid_until.isoformat(),
            }
        )
    return extra


def collect_incident_log(cutoff, fleet, permits):
    """`{"rows": [...], "late": [...]}`: los incidentes del período, **sin nombres**.

    Cuenta por la **fecha del hecho** (`detected_on`), no por la de carga: un incidente
    cargado el 05-12 con fecha 28-11 es de noviembre. Las personas no se nombran
    (el piloto sólo lleva su estado de inscripción).

    `late`: los incidentes de **meses anteriores** cargados durante este período, es
    decir después del cierre de su propio mes; cada uno aparece una vez, en el informe
    del mes en que se cargó.
    """
    from apps.compliance.models import NonConformity
    from apps.operations.models import FlightPermission
    from apps.reporting.models import ReportRun

    start = cutoff.replace(day=1)
    findings = list(
        NonConformity.objects.filter(
            is_active=True,
            source=NonConformity.SOURCE_INCIDENT,
            detected_on__gte=start,
            detected_on__lte=cutoff,
        )
        .select_related("cost_center", "pilot", "aircraft")
        .order_by("detected_on", "occurred_time", "created_at")
    )
    pilot_ids = {item.pilot_id for item in findings if item.pilot_id}
    folios_of = {}
    if pilot_ids:
        through = FlightPermission.operators.through
        for operator_id, folio in through.objects.filter(
            operator_id__in=pilot_ids
        ).values_list("operator_id", "flightpermission__internal_folio"):
            folios_of.setdefault(operator_id, set()).add(folio)

    # LV-477 (1): el estado «nombrado en el permiso vigente» se juzga contra los permisos
    # que cubrían **el día del hecho**, no contra los vivos al corte: uno que cubría el
    # día y venció antes del corte ya no está entre los vivos, y su equipo salía «No
    # nombrado». Se agregan a los vivos (que también valen) sin duplicar el folio.
    permits = _permits_covering(findings, permits)

    rows = []
    for item in findings:
        aircraft_state, aircraft_why = _aircraft_state(item, fleet, permits)
        rows.append(
            {
                "detected_on": item.detected_on.isoformat(),
                "occurred_time": (
                    item.occurred_time.strftime("%H:%M") if item.occurred_time else None
                ),
                "cost_centre": item.cost_center.code if item.cost_center_id else None,
                "location": item.location or None,
                "injuries": item.injuries,
                "property_damage": item.property_damage,
                "aircraft_registration": (
                    item.aircraft.registration if item.aircraft_id else None
                ),
                "aircraft_external": item.external_aircraft or None,
                "aircraft": aircraft_state,
                # Sólo si hay causa propia, para no tocar los payloads sin ella.
                **({"aircraft_why": aircraft_why} if aircraft_why else {}),
                "pilot": _pilot_state(item, permits, folios_of),
                "reported_to_dgac_at": _iso(item.reported_to_dgac_at),
                "status": _status_at_cutoff(item, cutoff)[0],
                "status_label": _status_at_cutoff(item, cutoff)[1],
                "title": item.title,
                "deadlines": _deadlines(item),
            }
        )

    late = []
    # LV-477 (7a): si el informe de su propio mes se congeló **después** de que se cargó,
    # ese informe ya lo trae en sus filas (cuenta por la fecha del hecho): listarlo acá
    # también lo contaría dos veces.
    frozen_at = {}

    def listed_in_its_month(item):
        month = item.detected_on.replace(day=1)
        if month not in frozen_at:
            following = (month + timedelta(days=32)).replace(day=1)
            run = ReportRun.previous_month_run(following)
            frozen_at[month] = run.created_at if run else None
        return frozen_at[month] is not None and frozen_at[month] >= item.created_at

    for item in (
        NonConformity.objects.filter(
            is_active=True,
            source=NonConformity.SOURCE_INCIDENT,
            detected_on__lt=start,
            created_at__date__gte=start,
            created_at__date__lte=cutoff,
        )
        .select_related("cost_center")
        .order_by("detected_on", "created_at")
    ):
        loaded = _local_date(item.created_at)
        if loaded <= month_bounds(item.detected_on)[1]:
            continue  # se cargó dentro de su propio mes: no es tardío
        if listed_in_its_month(item):
            continue
        late.append(
            {
                "detected_on": item.detected_on.isoformat(),
                "loaded_on": loaded.isoformat(),
                "cost_centre": item.cost_center.code if item.cost_center_id else None,
                "status": _status_at_cutoff(item, cutoff)[0],
                "status_label": _status_at_cutoff(item, cutoff)[1],
                "title": item.title,
            }
        )
    return {"rows": rows, "late": late}


def incident_kpis(log, cutoff):
    """Incidentes con daño y con lesiones. `None` si algún incidente no lo declara."""
    rows = log["rows"]

    def count(key):
        if any(row[key] is None for row in rows):
            return None
        return sum(1 for row in rows if row[key])

    return {
        "incidents_with_damage": leaf(count("property_damage"), "compliance", cutoff),
        "incidents_with_injuries": leaf(count("injuries"), "compliance", cutoff),
    }
