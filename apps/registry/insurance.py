"""LV-159: la Resolución de la JAC pone la vigencia del seguro en la aeronave.

Reportado por el usuario con captura de producción, sobre `RPA-5534`: *"revisar,
subí la resolución JAC, sigue el error, revisar esta situación y corregir"*. La
ficha decía **"Póliza en ficha vigente hasta el 2026-08-08 · Vencida"** teniendo
adjunta, dos secciones más abajo, la *Resolución Exenta JAC (aprueba seguro RPA)*
del 2026-08-24 con vencimiento **2027-08-24**.

El círculo estaba cortado en el último tramo. `LV-117` creó el tipo de documento
para la resolución y lo llamó *"el papel que cierra el ciclo"*; `LV-81` modeló el
ciclo del estado (`missing → pending → filed → active`); y `LV-81b` corrigió la
mitad de presentación para que la escalera dejara de decir "vigente" sobre una
póliza caducada. Lo que **nadie** hacía era llevar la fecha del papel al campo:
`Aircraft.insurance_expiry` seguía con la vigencia de la póliza anterior, así que
la app insistía en "Vencida" después de cargar justamente el documento que la
renueva. Y el historial del trámite de la captura muestra el costo: seis
transiciones en once minutos, alguien intentando que la pantalla dijera la verdad
moviendo el estado, que no era donde estaba el problema.

**La resolución manda cuando va más lejos, y sólo entonces.** Una renovación
siempre mueve la vigencia hacia adelante: si el papel declara una fecha anterior a
la que está en ficha, no es una renovación —es un documento viejo que se está
archivando— y pisar la fecha buena con la vieja sería peor que no hacer nada.
"""

from django.contrib.contenttypes.models import ContentType

from apps.core.actor import current_actor

# LV-117 lo sembró con este código. Constante con nombre y no un literal en tres
# lugares: el día que cambie, hay uno que revisar.
JAC_APPROVAL_CODE = "jac-insurance-approval"


def _current_approvals(aircraft):
    """Las resoluciones vigentes de la ficha, la que llega más lejos primero."""
    from apps.compliance.models import Document

    from .models import Aircraft

    return Document.objects.filter(
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        doc_type__code=JAC_APPROVAL_CODE,
        is_active=True,
        is_current_version=True,
        expiry_date__isnull=False,
    ).order_by("-expiry_date", "-created_at")


def _held_ids():
    from .models import JacInsuranceHold

    return JacInsuranceHold.objects.filter(confirmed_at__isnull=True).values(
        "document_id"
    )


def jac_approval_expiry(aircraft):
    """La vigencia más lejana que declara una Resolución de la JAC en esta ficha.

    Las retenidas (`JacInsuranceHold` sin confirmar, LV-628) no cuentan.

    `is_current_version` y la más lejana: al reemplazar una resolución por su
    versión nueva, la que manda es la vigente; y con dos resoluciones vigentes
    —pasa cuando se amplía la cobertura— la que importa es la que llega más
    lejos, que es la que de verdad tiene autorizada la aeronave.
    """
    return (
        _current_approvals(aircraft)
        .exclude(pk__in=_held_ids())
        .values_list("expiry_date", flat=True)
        .first()
    )


def sync_insurance_expiry(aircraft, *, user=None):
    """Llevar la ficha a lo que dice la resolución. Devuelve la fecha nueva, o None.

    **La resolución es el verificador**, y eso es una decisión explícita del
    usuario (2026-08-26, textual): *"ahí lo que manda más que la póliza es la
    resolución de la JAC; que esté hoy autorizado, es el verificador"*. La póliza
    es el contrato con la aseguradora; la Resolución Exenta es el acto por el que
    la JAC **autoriza operar** con ella, y es lo que un fiscalizador pide.

    Por eso esto mueve **dos** cosas y no una:

    - `insurance_expiry`, a la vigencia que declara la resolución.
    - `insurance_status` a `active` **cuando la resolución está en vigor**, porque
      si el acto que autoriza está en ficha y vigente, la aeronave está
      autorizada. No es adelantarse al papel —que es lo que `LV-81b` y las
      compuertas del permiso existen para evitar—: es exactamente lo contrario,
      el estado siguiendo al papel que ya está.

    Lo que **no** hace es degradar: una resolución caducada no baja el estado.
    Para eso está la presentación de `LV-81b`, que sobre un estado `active` con
    fecha pasada dibuja "Póliza vencida" en vez de "vigente" — decir "vencida" es
    más honesto que borrar el hecho de que alguna vez estuvo autorizada.

    Devuelve `None` cuando no hay nada que mover: sin resolución en ficha, o
    porque la fecha que ya está va igual o más lejos. Una renovación siempre
    empuja la vigencia hacia adelante, así que un papel con fecha anterior a la
    que está en ficha no es una renovación sino un documento viejo que se
    archiva, y pisar la fecha buena con la vieja sería peor que no hacer nada.
    """
    from django.utils import timezone

    from .models import Aircraft

    declared = jac_approval_expiry(aircraft)
    if declared is None:
        return None
    moves_forward = (
        aircraft.insurance_expiry is None or aircraft.insurance_expiry < declared
    )
    in_force = declared >= timezone.localdate()
    should_activate = (
        in_force and aircraft.insurance_status != Aircraft.INSURANCE_STATUS_ACTIVE
    )
    if not moves_forward and not should_activate:
        return None

    fields = ["updated_at"]
    if moves_forward:
        aircraft.insurance_expiry = declared
        fields.append("insurance_expiry")
    if should_activate:
        aircraft.insurance_status = Aircraft.INSURANCE_STATUS_ACTIVE
        fields.append("insurance_status")
    # La bitácora de `LV-81` lee este atributo para atribuir el cambio; sin él la
    # fila nace muda, que es el defecto que `LV-101` encontró como "system".
    # `StatusHistoryMixin` escribe la fila del historial del trámite al guardar
    # (`insurance_status` va en el `update_fields`, que es lo que lo dispara), así
    # que el salto a "Póliza vigente" queda registrado con quién y cuándo, igual que
    # si se hubiera apretado el botón.
    aircraft._changed_by_user = user
    if user is not None:
        aircraft._changed_by = user.get_username()
    aircraft.save(update_fields=fields)
    return declared if moves_forward else aircraft.insurance_expiry


def sync_insurance_from_document(document, user=None):
    """El gancho: una resolución guardada actualiza la aeronave de la que cuelga.

    Vive acá y se conecta por señal (`apps/registry/apps.py`) y no en cada vista
    de carga, porque hay **tres** caminos por los que un documento entra —alta,
    "Subir varios" y reemplazo de versión— y una regla escrita tres veces es una
    regla que uno de los tres deja de cumplir. `post_save` y no `pre_save`: el
    receptor escribe otra fila, y con `pre_save` esa escritura corre contra un
    guardado que todavía no aterrizó (la lección de `R6.1`, y está en AGENTS.md).
    """
    from .models import Aircraft

    if document.doc_type_id is None or document.expiry_date is None:
        return None
    if document.doc_type.code != JAC_APPROVAL_CODE:
        return None
    aircraft_type = ContentType.objects.get_for_model(Aircraft)
    if document.content_type_id != aircraft_type.id:
        return None
    aircraft = Aircraft.objects.filter(pk=document.object_id).first()
    if aircraft is None:
        return None
    # LV-624: el papel se guarda igual, pero quien no puede editar aeronaves no mueve
    # su seguro: la ficha queda pendiente y lo dice (`pending_jac_document`). Sin actor
    # (comandos, importadores) la regla de LV-159 sigue igual, salvo para lo retenido.
    user = user or current_actor()
    blocked = user is not None and not user.has_perm("registry.change_aircraft")
    _hold_if_needed(document, aircraft, blocked)
    if blocked:
        return None
    return sync_insurance_expiry(aircraft, user=user)


def _hold_if_needed(document, aircraft, blocked):
    """LV-628: retener lo que guarda quien no puede editar aeronaves.

    La versión nueva de una resolución retenida sigue retenida, la guarde quien la
    guarde: reemplazar el archivo no es confirmar la vigencia.
    """
    from .models import Aircraft, JacInsuranceHold

    previous = getattr(document, "_supersedes", None)
    inherited = (
        previous is not None
        and JacInsuranceHold.objects.filter(
            document=previous, confirmed_at__isnull=True
        ).exists()
    )
    if not blocked and not inherited:
        return
    hold = JacInsuranceHold.objects.filter(document=document).first()
    if hold is None:
        # Volver a guardar un papel que la ficha ya refleja no deja nada pendiente.
        applied = (
            aircraft.insurance_expiry == document.expiry_date
            and aircraft.insurance_status == Aircraft.INSURANCE_STATUS_ACTIVE
        )
        if inherited or not applied:
            JacInsuranceHold.objects.create(
                document=document, expiry_date=document.expiry_date
            )
    elif hold.expiry_date != document.expiry_date:
        hold.expiry_date = document.expiry_date
        hold.confirmed_at = hold.confirmed_by = None
        hold.save(
            update_fields=["expiry_date", "confirmed_at", "confirmed_by", "updated_at"]
        )


def pending_jac_document(aircraft):
    """La resolución cargada que la ficha todavía no refleja, o `None`.

    Trae `new_expiry` y `activates`: lo que pasaría al confirmarla.
    """
    from django.utils import timezone

    from .models import Aircraft

    on_file = aircraft.insurance_expiry
    held = {row["document_id"] for row in _held_ids()}
    for document in _current_approvals(aircraft):
        moves = on_file is None or on_file < document.expiry_date
        activates = (
            document.expiry_date >= timezone.localdate()
            and aircraft.insurance_status != Aircraft.INSURANCE_STATUS_ACTIVE
        )
        if moves or (activates and document.pk in held):
            document.new_expiry = document.expiry_date if moves else on_file
            document.activates = activates
            return document
    return None


def apply_jac_document(aircraft, document, *, user):
    """LV-628: la confirmación explícita. Quien llama ya comprobó el permiso."""
    from django.utils import timezone

    from .models import JacInsuranceHold

    JacInsuranceHold.objects.filter(
        document=document, confirmed_at__isnull=True
    ).update(confirmed_at=timezone.now(), confirmed_by=user, updated_at=timezone.now())
    return sync_insurance_expiry(aircraft, user=user)
