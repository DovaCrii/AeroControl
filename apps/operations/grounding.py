"""`LV-462` · Una sola definición de «no operativo» para una aeronave.

Antes había dos: «¿Puedo volar?» (`readiness._check_aircraft`) y, por otro lado, lo
que el informe pudiera contar a su manera. Dos listas que se parecen son dos
respuestas que, tarde o temprano, discrepan sobre la misma matrícula. Este módulo es
la lista: `grounding_reasons` devuelve, para UNA aeronave, `[Reason(code, since,
as_of)]`, y la pantalla, el asistente y el informe la traducen cada uno a su formato.

## Los códigos

| código | cuándo | «desde» |
|---|---|---|
| `airframe_damaged` / `airframe_maintenance` / `airframe_retired` | estado de la aeronave | inicio de la mantención en taller, o `None` |
| `workshop` | mantención activa en taller y el estado de la aeronave no lo dice | inicio de esa mantención, o `None` |
| `insurance_missing` / `insurance_expired` | seguro JAC sin fecha / vencido | `insurance_expiry` (`None` si falta) |
| `registration_missing` | falta el certificado `aircraft-registration` | `None` |
| `document_expired` | algún documento vigente vencido | la fecha de vencimiento más antigua |
| `level_overdue` | mantención por nivel vencida (Anexo F) | la `due_date` más antigua, o `None` |
| `no_site` | la aeronave no tiene faena | `None` |
| `no_permit` | ningún permiso vigente de su faena la nombra | `None` |

⚠️ **«Desde» desconocido es `None` (Pendiente), nunca 0 ni la fecha de hoy.** Un número
inventado se leería como un hecho.

⚠️ **`as_of` dice con qué fecha se midió cada motivo.** `"cutoff"`: se pudo reconstruir
al corte (documentos con `created_at` ≤ corte, niveles ignorando lo terminado después).
`"built_on"`: el dato no guarda historial (estado de la aeronave, faena, taller si
quien llama no entrega `workshop_at`) y vale el de quien armó el cálculo. El informe
marca estos últimos con «†».

⚠️ **`no_permit` y `no_site` solo se juzgan cuando se pasa `covered`** (el informe).
«¿Puedo volar?» ya tiene su propia comprobación del permiso (`_check_permission`, que
nombra a la persona además de la aeronave); repetirla acá bloquearía dos veces.

⚠️ **LV-468: el certificado de inscripción no se juzga mientras
`ENFORCE_AIRCRAFT_REGISTRATION` esté apagado (por defecto).** Los certificados aún no
están cargados para casi toda la flota; apagado, `registration_missing` no se emite (ni
bloquea ni cuenta como no operativo) y la falta se ve como aviso con `registration_gap`.
`fleet_grounding` y `aircraft_grounding` leen `registration_enforced()`;
`grounding_reasons(registration_required=True)` lo emite si se le pide.

⚠️ **Sin dato no es bloqueo.** El certificado de inscripción solo se exige si su TIPO
existe en el catálogo (`registration_required`): una base donde `aircraft-registration`
no está sembrado no puede bloquear a nadie por algo que no se puede cargar. Es la misma
regla de LV-439/LV-444 (sin intentos cargados no se juzga). Y un nivel sin ninguna
mantención de la cual contar es `no_data`, no `overdue`.

## Costo

`fleet_grounding` hace UNA consulta de documentos de todas las aeronaves, UNA de
mantenciones en taller y una de existencia del tipo; lo único por aeronave es
`level_statuses` (que ya lo era en `manual._level_counts`), y se puede inyectar con
`levels_by_pk` para no repetirlo.
"""

from dataclasses import dataclass
from datetime import date
from typing import NamedTuple

from django.conf import settings
from django.db.models import Min, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy

from apps.compliance.series import AIRCRAFT_SERIES_CODES
from apps.maintenance.levels import OVERDUE, level_statuses

REGISTRATION_CODE = "aircraft-registration"

#: LV-465: el texto de cada código para quien lo lee en pantalla (la ficha de la faena;
#: el informe lleva los suyos fijos en español). Una sola tabla: un código sin texto
#: sería un motivo que se muestra como «insurance_expired». Los fuente van en inglés.
REASON_LABELS = {
    "airframe_damaged": gettext_lazy("Aircraft damaged"),
    "airframe_maintenance": gettext_lazy("Aircraft in maintenance"),
    "airframe_retired": gettext_lazy("Aircraft retired"),
    "workshop": gettext_lazy("In the workshop"),
    "insurance_missing": gettext_lazy("Insurance has no expiry date"),
    "insurance_expired": gettext_lazy("Insurance expired"),
    "registration_missing": gettext_lazy("No registration certificate"),
    "document_expired": gettext_lazy("Document expired"),
    "level_overdue": gettext_lazy("Maintenance level overdue"),
    "no_site": gettext_lazy("No cost center assigned"),
    "no_permit": gettext_lazy("No permit names it"),
}


def reason_label(code):
    """El texto de un código de `Reason`."""
    return REASON_LABELS[code]


AIRFRAME_CODES = {
    "damaged": "airframe_damaged",
    "maintenance": "airframe_maintenance",
    "retired": "airframe_retired",
}


class Reason(NamedTuple):
    """Un motivo: `code`, `since` (fecha o `None` = Pendiente) y `as_of`."""

    code: str
    since: object
    as_of: str = "cutoff"


@dataclass(frozen=True)
class Hold:
    """La mantención en taller que retiene a una aeronave. `since` puede ser `None`."""

    since: object  # date | None


def registration_required():
    """¿Existe el tipo de documento del certificado de inscripción? Sin él, no se juzga."""
    from apps.compliance.models import DocumentType

    return DocumentType.objects.filter(code=REGISTRATION_CODE).exists()


def registration_enforced():
    """LV-468: ¿la falta del certificado es motivo de «no operativo»?

    Solo con el interruptor `ENFORCE_AIRCRAFT_REGISTRATION` encendido **y** el tipo
    sembrado. Apagado (por defecto) el certificado no se juzga: `registration_gap` lo
    sigue detectando para mostrarlo como aviso. Sin consulta si el interruptor está
    apagado.
    """
    return bool(settings.ENFORCE_AIRCRAFT_REGISTRATION) and registration_required()


def registration_gap(docs):
    """LV-468: ¿falta el certificado entre estos documentos, con el tipo sembrado?

    Es la detección **informativa**, independiente del interruptor: la pantalla y el
    informe la usan para avisar cuando la exigencia está apagada.
    """
    return registration_required() and not any(
        document.doc_type.code == REGISTRATION_CODE for document in docs
    )


def load_documents(pks, at=None):
    """`{str(pk): [Document]}` de los documentos vigentes de las aeronaves, en 1 consulta.

    Con `at` (fecha) son los vigentes **al corte**: los creados hasta ese día
    (`created_at`), uno por aeronave y tipo; un reemplazo posterior no los tapa ni uno
    cargado después los agrega. En las series (`LV-668`) elige `pick_current`; en los
    demás tipos, el último cargado.
    """
    from django.contrib.contenttypes.models import ContentType

    from apps.compliance.models import Document
    from apps.compliance.series import pick_current
    from apps.registry.models import Aircraft

    pks = list(pks)
    found = {str(pk): [] for pk in pks}
    if not found:
        return found
    documents = Document.objects.filter(
        is_active=True,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id__in=pks,
    ).select_related("doc_type")
    if at is None:
        for document in documents.filter(is_current_version=True):
            found.setdefault(str(document.object_id), []).append(document)
        return found
    grouped = {}
    for document in documents.filter(created_at__date__lte=at).order_by(
        "created_at", "pk"
    ):
        key = (str(document.object_id), document.doc_type_id)
        grouped.setdefault(key, []).append(document)
    for (object_id, _type), versions in grouped.items():
        # orden ascendente: fuera de las series manda el último cargado
        chosen = versions[-1]
        if chosen.doc_type.code in AIRCRAFT_SERIES_CODES:
            chosen = pick_current(versions)
        found.setdefault(object_id, []).append(chosen)
    return found


def load_holds(pks):
    """`{str(pk): Hold}` de las aeronaves con una mantención activa en taller (1 consulta).

    Con varias, vale la de `scheduled_date` más reciente, como `Aircraft.workshop_hold`.
    """
    from apps.maintenance.models import MaintenanceRecord

    pks = list(pks)
    if not pks:
        return {}
    workshop = MaintenanceRecord.WORKSHOP_STATUSES
    rows = list(
        MaintenanceRecord.objects.filter(
            aircraft_id__in=pks, is_active=True, status__in=workshop
        )
        .annotate(
            entered=Min(
                "history__created_at", filter=Q(history__new_status__in=workshop)
            )
        )
        .values("pk", "aircraft_id", "scheduled_date", "status_changed_at", "entered")
    )
    rows.sort(
        key=lambda row: (
            row["scheduled_date"] is not None,
            row["scheduled_date"] or date.min,
        )
    )
    holds = {}
    for row in rows:  # ascendente: la de fecha más reciente se escribe al final
        stamp = row["entered"] or row["status_changed_at"]
        holds[str(row["aircraft_id"])] = Hold(
            since=timezone.localdate(stamp) if stamp else None
        )
    return holds


def grounding_reasons(
    aircraft,
    today,
    *,
    docs,
    hold,
    levels,
    covered=None,
    registration_required=True,
    hold_as_of="built_on",
):
    """`[Reason]` de una aeronave, en el orden de la tabla del módulo.

    `docs`: sus documentos vigentes; `hold`: `Hold` o `None`; `levels`: sus
    `LevelStatus`; `covered`: `None` = no juzgar permiso ni faena, `True`/`False` =
    ¿la nombra un permiso vigente de su faena?; `registration_required`: ver el módulo;
    `hold_as_of`: `"cutoff"` cuando `hold` se reconstruyó con historial al corte.
    """
    reasons = []

    airframe = AIRFRAME_CODES.get(aircraft.status)
    if airframe:
        reasons.append(Reason(airframe, hold.since if hold else None, "built_on"))
    elif hold is not None:
        reasons.append(Reason("workshop", hold.since, hold_as_of))

    expiry = aircraft.insurance_expiry
    if expiry is None:
        reasons.append(Reason("insurance_missing", None))
    elif expiry < today:
        reasons.append(Reason("insurance_expired", expiry))

    if registration_required and not any(
        document.doc_type.code == REGISTRATION_CODE for document in docs
    ):
        reasons.append(Reason("registration_missing", None))

    # LV-668: en las series, un vencido no cuenta si hay otro de la misma en vigor.
    renewed = {
        document.doc_type.code
        for document in docs
        if document.doc_type.code in AIRCRAFT_SERIES_CODES
        and (document.expiry_date is None or document.expiry_date >= today)
    }
    expired = [
        document.expiry_date
        for document in docs
        if document.expiry_date is not None
        and document.expiry_date < today
        and document.doc_type.code not in renewed
    ]
    if expired:
        reasons.append(Reason("document_expired", min(expired)))

    overdue = [status for status in levels if status.state == OVERDUE]
    if overdue:
        dates = [status.due_date for status in overdue if status.due_date is not None]
        reasons.append(Reason("level_overdue", min(dates) if dates else None))

    if covered is not None:
        if aircraft.cost_center_id is None:
            reasons.append(Reason("no_site", None, "built_on"))
        elif not covered:
            reasons.append(Reason("no_permit", None))
    return reasons


def aircraft_grounding(aircraft, today):
    """Lo mismo para UNA aeronave, cargando sus propios insumos. Devuelve también
    `docs` y `levels`, que las pantallas necesitan para redactar el detalle."""
    pk = str(aircraft.pk)
    docs = load_documents([aircraft.pk])[pk]
    hold = load_holds([aircraft.pk]).get(pk)
    levels = level_statuses(aircraft, today)
    reasons = grounding_reasons(
        aircraft,
        today,
        docs=docs,
        hold=hold,
        levels=levels,
        registration_required=registration_enforced(),
    )
    return reasons, docs, levels


def fleet_grounding(
    fleet, today, coverage, levels_by_pk=None, as_of=None, workshop_at=None
):
    """`{pk: [Reason]}` de toda la flota, con las consultas en lote.

    `fleet`: aeronaves (objetos); `coverage`: conjunto de pks que un permiso vigente de
    su propia faena nombra, ya calculado por quien llama. Todas las aeronaves de `fleet`
    aparecen, también las que no tienen motivos (lista vacía).

    **Al corte** (`as_of`, normalmente igual a `today`): documentos vigentes al corte y
    niveles ignorando lo terminado después. `workshop_at`: `{str(pk): Hold}` reconstruido
    con historial al corte por quien llama; sin él se usa el taller de hoy y el motivo
    `workshop` lleva `as_of="built_on"`.
    """
    fleet = list(fleet)
    pks = [aircraft.pk for aircraft in fleet]
    docs = load_documents(pks, at=as_of)
    holds = load_holds(pks) if workshop_at is None else workshop_at
    required = registration_enforced()
    covered_keys = {str(pk) for pk in coverage}
    result = {}
    for aircraft in fleet:
        key = str(aircraft.pk)
        levels = (
            levels_by_pk[aircraft.pk]
            if levels_by_pk is not None
            else level_statuses(aircraft, today, as_of=as_of)
        )
        result[aircraft.pk] = grounding_reasons(
            aircraft,
            today,
            docs=docs[key],
            hold=holds.get(key),
            levels=levels,
            covered=key in covered_keys,
            registration_required=required,
            hold_as_of="built_on" if workshop_at is None else "cutoff",
        )
    return result
