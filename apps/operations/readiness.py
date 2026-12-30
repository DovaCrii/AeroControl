"""`UX-27` · «¿Puedo volar?», la pantalla del operador en faena.

Una sola respuesta —**sí** o **no**— para una terna concreta: esta aeronave, con
esta persona, en esta faena, hoy. Y si es que no, el motivo, con el enlace a
resolverlo.

**Por qué existe teniendo panel, bandeja y alertas.** Las tres contestan
*"¿cuánto trabajo hay?"*, que es la pregunta de quien coordina. La de quien está
parado junto al equipo con la caja abierta es otra, y hasta ahora había que
armarla a mano: abrir la ficha de la aeronave, la de la persona, buscar el
permiso de la faena y decidir uno mismo si alguna de las tres cosas impide
despegar. Un cálculo hecho a mano, en terreno, con prisa.

## La regla, y de dónde sale

**Vencido bloquea; por vencer avisa.** Es la traducción directa de la escala de
severidad que la aplicación ya usa (`UX-01`): rojo es *no se puede*, ámbar es *se
puede y hay que ocuparse*. Aplicarla acá no inventa un criterio nuevo, usa el que
la bandeja y el panel ya aplican — y eso importa más que la elección en sí: dos
pantallas que responden distinto sobre el mismo hecho es lo que enseña a
desconfiar de las dos.

**Y lo no autorizado también bloquea**, que es la única regla de acá que no habla
de fechas. Un permiso DGAC no autoriza *a la faena*: autoriza a un padrón
concreto de operadores y de aeronaves. Preguntar sólo *"¿la faena tiene un
permiso vigente?"* era el defecto de la primera versión —encontrado en producción
el 2026-09-08, contestando «Sí» para una persona que el permiso no nombra— y
volar bajo un permiso que no lo nombra es exactamente el incumplimiento que esta
pantalla existe para atajar.

⚠️ **Con una excepción escrita, y no es un olvido.** La brecha de compatibilidad
operador–aeronave **avisa y no bloquea**, porque eso se acordó con el usuario el
2026-07-30 y está escrito en `registry.selectors`: *"a warning, not a validation
error"*. La comparación es por palabras clave contra el modelo de la aeronave, o
sea una heurística; convertirla acá en un bloqueo le daría a una coincidencia de
texto la última palabra sobre si se vuela.

⚠️ **Y esta pantalla no autoriza nada.** No escribe, no aprueba y no reemplaza al
permiso: lee lo que ya está cargado y lo dice junto. Un «sí» acá significa *"en
los registros no hay nada que lo impida"*, no *"volá"*. Lo dice también la
pantalla, y no es una fórmula de cortesía: quien firma sigue siendo quien firma.
"""

from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from apps.compliance.series import without_renewed
from apps.maintenance.levels import OVERDUE
from apps.operations.grounding import AIRFRAME_CODES

#: Cuántos días adelante mira el aviso ámbar. Es el mismo horizonte de
#: `panel_readiness`, y a propósito: un vencimiento que el panel ya llama
#: "próximo" no puede ser noticia nueva acá.
WARNING_HORIZON_DAYS = 30


@dataclass(frozen=True)
class Finding:
    """Un motivo. `url` es a dónde se va a resolverlo — nunca a una explicación.

    Que todo hallazgo lleve enlace es la mitad del valor de la pantalla: decirle
    a alguien en faena que la credencial está vencida y dejarlo buscando dónde se
    renueva es la mitad de un aviso.
    """

    label: str
    detail: str
    url: str


@dataclass
class Check:
    """Una de las cuatro preguntas, con su respuesta.

    Se devuelven **todas**, también las que salieron bien. Un «sí» sin decir qué
    se miró es un «sí» que no se puede contrastar, y quien opera necesita poder
    decir ante una fiscalización *qué* dio por comprobado.
    """

    name: str
    blockers: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def passed(self):
        return not self.blockers


@dataclass
class Verdict:
    checks: list = field(default_factory=list)

    @property
    def blockers(self):
        return [item for check in self.checks for item in check.blockers]

    @property
    def warnings(self):
        return [item for check in self.checks for item in check.warnings]

    @property
    def can_fly(self):
        return not self.blockers


def _expiry_finding(label, expiry, today, url, missing_detail):
    """Clasifica una fecha de vigencia en bloqueo, aviso o nada.

    ⚠️ **La fecha ausente es un bloqueo, no un silencio.** Es la decisión menos
    obvia del módulo y la más importante: sin fecha cargada nadie puede afirmar
    que la vigencia está al día, y una pantalla que contesta «sí» porque *no
    sabe* es peor que una que no contesta. En el resto de la aplicación un nulo
    se muestra como hueco (la marca ámbar punteada del informe); acá el hueco
    tiene que pesar, porque de esto sale un despegue.
    """
    if expiry is None:
        return "blocker", Finding(label=label, detail=missing_detail, url=url)
    days = (expiry - today).days
    if days < 0:
        return "blocker", Finding(
            label=label,
            detail=_("Expired on %(date)s.") % {"date": expiry.strftime("%d-%m-%Y")},
            url=url,
        )
    if days <= WARNING_HORIZON_DAYS:
        return "warning", Finding(
            label=label,
            detail=_("Expires on %(date)s, in %(days)s days.")
            % {"date": expiry.strftime("%d-%m-%Y"), "days": days},
            url=url,
        )
    return None, None


def _add(check, outcome, finding):
    if outcome == "blocker":
        check.blockers.append(finding)
    elif outcome == "warning":
        check.warnings.append(finding)


def _check_aircraft(aircraft, today):
    from apps.operations.grounding import aircraft_grounding, registration_gap

    reasons, docs, levels = aircraft_grounding(aircraft, today)
    codes = {reason.code for reason in reasons}

    # ⚠️ El nombre sale del `verbose_name` del modelo y no de `_("Aircraft")`.
    # Ese msgid ya está en el catálogo traducido como **«Aeronaves»**, porque lo
    # escribe el menú, y acá se está hablando de **una**: la lista decía
    # "✕ Aeronaves" para una sola matrícula. Visto en el navegador; ningún test
    # lo habría notado, porque la cadena existía y estaba traducida.
    check = Check(name=capfirst(aircraft._meta.verbose_name))
    url = reverse("aircraft-detail", args=[aircraft.pk])

    # El estado del fuselaje antes que cualquier papel: una aeronave dañada o en
    # mantención no vuela aunque tenga todos sus documentos al día, y decirlo
    # primero evita que alguien lea tres renglones verdes y se quede con ésos.
    # `LV-462`: los bloqueos de fuselaje, nivel y certificado salen de los códigos de
    # `grounding` (la misma lista que el informe); los textos son los de siempre.
    if codes & set(AIRFRAME_CODES.values()):
        check.blockers.append(
            Finding(
                label=_("Airframe status"),
                detail=_("The aircraft is recorded as «%(status)s».")
                % {"status": aircraft.get_status_display()},
                url=url,
            )
        )

    _add(
        check,
        *_expiry_finding(
            _("JAC insurance"),
            aircraft.insurance_expiry,
            today,
            url,
            _("No expiry date on file, so nothing here proves it is in force."),
        ),
    )

    for document in without_renewed(docs, today):  # LV-668
        if document.expiry_date is None:
            continue
        _add(
            check,
            *_expiry_finding(
                document.title,
                document.expiry_date,
                today,
                reverse("document-detail", args=[document.pk]),
                "",
            ),
        )

    # LV-468: encendido el interruptor es bloqueo (LV-462); apagado, solo un aviso para
    # que la brecha siga visible sin impedir volar.
    if "registration_missing" in codes or registration_gap(docs):
        (check.blockers if "registration_missing" in codes else check.warnings).append(
            Finding(
                label=_("Registration certificate"),
                detail=_("No registration certificate is on file for this aircraft."),
                url=url,
            )
        )
    if "level_overdue" in codes:
        overdue = [item.level_label for item in levels if item.state == OVERDUE]
        check.blockers.append(
            Finding(
                label=_("Maintenance level"),
                detail=_("Overdue: %(levels)s.") % {"levels": ", ".join(overdue)},
                url=url,
            )
        )
    return check


#: LV-423: alias público para la ficha de la aeronave; la regla es la de siempre.
aircraft_check = _check_aircraft


def _check_operator(operator, today, aircraft=None):
    from apps.compliance.models import Document
    from apps.registry.models import Qualification

    check = Check(name=capfirst(operator._meta.verbose_name))
    url = reverse("operator-detail", args=[operator.pk])

    _add(
        check,
        *_expiry_finding(
            _("DGAC credential"),
            operator.credential_expiry,
            today,
            url,
            _("No expiry date on file, so nothing here proves it is in force."),
        ),
    )

    for qualification in Qualification.objects.filter(
        operator=operator, is_active=True, expiry_date__isnull=False
    ).select_related("qualification_type"):
        _add(
            check,
            *_expiry_finding(
                str(qualification.qualification_type),
                qualification.expiry_date,
                today,
                url,
                "",
            ),
        )

    _check_evaluations(check, operator, aircraft, today, url)
    if settings.INACTIVITY_RULE_ENABLED:
        _check_inactivity(check, operator, aircraft, today, url)
    for document in _expiring_documents(Document, operator):
        _add(
            check,
            *_expiry_finding(
                document.title,
                document.expiry_date,
                today,
                reverse("document-detail", args=[document.pk]),
                "",
            ),
        )
    return check


def _check_inactivity(check, operator, aircraft, today, url):
    """B7 (Act. 19, Anexo D, D-3 §I): 6 meses sin volar exigen el repaso.

    Sólo corre con `INACTIVITY_RULE_ENABLED`. Inactivo o con 2 años sin volar
    bloquea; el repaso por vencer avisa; **sin vuelos en la bitácora sólo avisa**:
    sin dato no se bloquea.
    """
    from apps.registry import recency

    label = _("Inactivity review")
    result = recency.recency(operator, today, aircraft)
    if result.state == recency.NO_DATA:
        check.warnings.append(
            Finding(
                label=label,
                detail=_(
                    "No flight on record in the digital logbook, so inactivity "
                    "cannot be checked."
                ),
                url=url,
            )
        )
    elif result.state == recency.RETRAINING:
        check.blockers.append(
            Finding(
                label=label,
                detail=_(
                    "More than two years without flying: repeat the general exam "
                    "and the limitations exam."
                ),
                url=url,
            )
        )
    elif result.state == recency.INACTIVE:
        check.blockers.append(
            Finding(
                label=label,
                detail=_(
                    "No flight since %(date)s; the inactivity review is required "
                    "before flying again."
                )
                % {"date": result.last_flight.strftime("%d-%m-%Y")},
                url=url,
            )
        )
    elif result.state == recency.DUE_SOON:
        _add(check, *_expiry_finding(label, result.due_on, today, url, ""))


def _not_passed(check, label, url):
    check.blockers.append(
        Finding(label=label, detail=_("The last attempt was not passed."), url=url)
    )


def _missing(check, label, detail, url):
    check.blockers.append(Finding(label=label, detail=detail, url=url))


def _check_evaluations(check, operator, aircraft, today, url):
    """LV-444 (Act. 19, REG-019): las evaluaciones teóricas del operador.

    **Sin ningún intento cargado no se juzga nada** (como antes, LV-439): un
    operador que aún no rindió no pasa a «no puede volar» el día del despliegue.

    Con sólo intentos previos (`legacy`, la prueba única de LV-158) rige la regla
    de siempre: la vigencia es la del último **aprobado**; un reprobado no acredita
    nada y tampoco anula un aprobado vigente.

    **Desde el primer intento de las evaluaciones del Manual** rige el conjunto
    completo, y cada pata bloquea por separado:

    1. examen **general** aprobado (o convalidación cargada como REG-018);
    2. **limitaciones y emergencias** aprobadas para el modelo de **esta**
       aeronave (se compara con el catálogo de modelos; si ninguno la cubre, no se
       puede comprobar y se avisa, no se bloquea: es una heurística por palabras
       clave, como la compatibilidad operador–aeronave);
    3. **cuestionario anual** vigente (un `legacy` aprobado cuenta como anual
       hasta su `expires_on`) **o** instrucción inicial —el examen general
       aprobado— de menos de 12 meses.

    Las partes sin fecha (general, limitaciones) no vencen por calendario.
    """
    from apps.compliance.models import Document
    from apps.registry import assessments
    from apps.registry.models import KnowledgeAssessment

    attempts = KnowledgeAssessment.objects.filter(operator=operator, is_active=True)
    if not attempts.exists():
        return
    passed = attempts.filter(passed=True).order_by("-taken_at")
    annual_kinds = (KnowledgeAssessment.KIND_ANNUAL, KnowledgeAssessment.KIND_LEGACY)

    if not attempts.exclude(kind=KnowledgeAssessment.KIND_LEGACY).exists():
        label = _("Knowledge assessment")
        latest = passed.first()
        if latest and latest.expires_on:
            _add(check, *_expiry_finding(label, latest.expires_on, today, url, ""))
        elif latest is None:
            _not_passed(check, label, url)
        return

    # 1. General (o convalidación REG-018).
    label = _("General exam")
    latest_general = passed.filter(kind=KnowledgeAssessment.KIND_GENERAL).first()
    convalidated = Document.objects.filter(
        is_active=True,
        is_current_version=True,
        doc_type__reference_code=assessments.CONVALIDATION_REFERENCE_CODE,
        content_type__app_label="registry",
        content_type__model="operator",
        object_id=operator.pk,
    ).exists()
    if latest_general is None and not convalidated:
        if attempts.filter(kind=KnowledgeAssessment.KIND_GENERAL).exists():
            _not_passed(check, label, url)
        else:
            _missing(check, label, _("No general exam on file."), url)

    # 2. Limitaciones y emergencias del modelo de esta aeronave.
    label = _("Limitations and emergencies")
    if aircraft is not None:
        families = assessments.families_for_aircraft(aircraft)
        if not families:
            check.warnings.append(
                Finding(
                    label=label,
                    detail=_(
                        "No RPA model in the catalog matches this aircraft, so this exam cannot be checked."
                    ),
                    url=url,
                )
            )
        else:
            limitations = attempts.filter(
                kind=KnowledgeAssessment.KIND_LIMITATIONS, aircraft_family__in=families
            )
            if not limitations.filter(passed=True).exists():
                if limitations.exists():
                    _not_passed(check, label, url)
                else:
                    _missing(
                        check,
                        label,
                        _("Not taken for the model «%(model)s».")
                        % {"model": families[0]},
                        url,
                    )

    # 3. Cuestionario anual vigente, o instrucción inicial de menos de 12 meses.
    label = _("Annual questionnaire")
    expiries = []
    latest_annual = passed.filter(
        kind__in=annual_kinds, expires_on__isnull=False
    ).first()
    if latest_annual:
        expiries.append(latest_annual.expires_on)
    if latest_general:
        expiries.append(
            assessments.add_months(
                timezone.localtime(latest_general.taken_at).date(),
                assessments.INITIAL_INSTRUCTION_MONTHS,
            )
        )
    if expiries:
        _add(check, *_expiry_finding(label, max(expiries), today, url, ""))
    elif attempts.filter(kind__in=annual_kinds).exists():
        _not_passed(check, label, url)
    else:
        _missing(
            check,
            label,
            _("No annual questionnaire or initial instruction on file."),
            url,
        )


def _expiring_documents(Document, subject):
    """Los documentos vigentes que cuelgan de este registro y tienen vencimiento.

    `is_current_version=True` porque un reemplazo deja la versión anterior en la
    base: contarla haría que renovar un seguro **agregara** un bloqueo en vez de
    quitarlo.
    """
    from django.contrib.contenttypes.models import ContentType

    return Document.objects.filter(
        is_active=True,
        is_current_version=True,
        expiry_date__isnull=False,
        content_type=ContentType.objects.get_for_model(type(subject)),
        object_id=subject.pk,
    ).select_related("doc_type")


def _check_permission(aircraft, operator, cost_center, today):
    """El permiso que autoriza **este** vuelo: la faena, la persona y el equipo.

    ⚠️ **Preguntar sólo si la faena tiene un permiso vigente no alcanza, y eso
    era el defecto.** La primera versión de esta comprobación se quedaba ahí, así
    que contestaba «Sí» para una persona que el permiso no nombra — encontrado en
    producción el 2026-09-08, con `RPA-7126` y un operador de otra faena.

    Un permiso DGAC no autoriza *a la faena*: autoriza a un **padrón** concreto
    de operadores y de aeronaves, y `FlightPermission` lo guarda (`operators` y
    `aircraft_fleet`). Volar bajo un permiso que no lo nombra es exactamente el
    incumplimiento que esta pantalla existe para atajar, así que **bloquea** — no
    avisa. Es la única comprobación que bloquea por algo que no es una fecha.

    Con varios permisos vigentes basta **uno** que autorice a los dos: se vuela
    bajo ése, y que otro permiso de la misma faena no los nombre no es un
    problema de nadie.
    """
    from apps.operations.models import FlightPermission

    check = Check(name=_("Flight permission"))
    covering = list(
        FlightPermission.objects.filter(
            cost_center=cost_center,
            is_active=True,
            status=FlightPermission.STATUS_APPROVED,
            valid_from__lte=today,
            valid_until__gte=today,
        )
        .prefetch_related("operators", "aircraft_fleet")
        .order_by("valid_until")
    )
    if not covering:
        check.blockers.append(
            Finding(
                label=_("Flight permission"),
                detail=_("No approved permit covers today for this cost centre."),
                url=reverse("permission-list") + f"?cost_center={cost_center.pk}",
            )
        )
        return check

    authorising = [
        permit
        for permit in covering
        if any(person.pk == operator.pk for person in permit.operators.all())
        and any(unit.pk == aircraft.pk for unit in permit.aircraft_fleet.all())
    ]
    if not authorising:
        # **Se dice qué mitad falta, y en cuál permiso.** "No autorizado" a secas
        # deja a quien lo lee sin saber si hay que agregar a la persona, la
        # aeronave o las dos, ni a qué folio — y este aviso se lee en faena, con
        # el equipo en la mano.
        missing = []
        if not any(
            person.pk == operator.pk
            for permit in covering
            for person in permit.operators.all()
        ):
            missing.append(str(operator))
        if not any(
            unit.pk == aircraft.pk
            for permit in covering
            for unit in permit.aircraft_fleet.all()
        ):
            missing.append(aircraft.registration)
        folios = ", ".join(permit.internal_folio for permit in covering)
        check.blockers.append(
            Finding(
                label=_("Not named in the permit"),
                detail=(
                    # `ngettext` y no una frase sola: con dos folios listados,
                    # "El permiso vigente (A, B)" no concuerda — y una faena con
                    # varios permisos vigentes es el caso normal, no el raro.
                    ngettext(
                        "The permit in force for this cost centre (%(folios)s) "
                        "does not authorise %(missing)s.",
                        "The permits in force for this cost centre (%(folios)s) "
                        "do not authorise %(missing)s.",
                        len(covering),
                    )
                    % {"folios": folios, "missing": ", ".join(missing)}
                    if missing
                    # Los dos están nombrados, pero nunca en el **mismo** permiso:
                    # uno autoriza a la persona y otro a la aeronave. Es un caso
                    # real cuando una faena parte sus permisos por sector, y
                    # decirlo así evita la búsqueda a ciegas de "pero si están".
                    else _(
                        "No single permit in force (%(folios)s) authorises this "
                        "operator and this aircraft together."
                    )
                    % {"folios": folios}
                ),
                url=reverse("permission-detail", args=[covering[0].pk]),
            )
        )
        return check

    # El que vence primero **de los que autorizan**: es el que deja de cubrir
    # este vuelo antes, y avisar por el más largo escondería justamente el que
    # corre.
    soonest = authorising[0]
    _add(
        check,
        *_expiry_finding(
            _("Permit %(folio)s") % {"folio": soonest.internal_folio},
            soonest.valid_until,
            today,
            reverse("permission-detail", args=[soonest.pk]),
            "",
        ),
    )
    return check


def _check_pairing(aircraft, operator, cost_center, today):
    """La terna encaja: la persona sabe volar **ese** modelo, y las dos cosas
    pertenecen a **esa** faena.

    Todo acá avisa y nada bloquea. La compatibilidad, porque así se acordó el
    2026-07-30 y es una coincidencia de palabras clave contra el modelo — darle
    la última palabra sobre un despegue sería darle demasiada. Y la pertenencia,
    porque prestar un equipo entre faenas es una operación normal: lo que
    corresponde es que quede dicho, no que se impida.

    ⚠️ **Y no se contradice con el bloqueo de `_check_permission`, aunque a
    primera vista lo parezca.** "Pertenece a otra faena" es un hecho
    administrativo: dónde está anotado el recurso, y los recursos se prestan.
    "No está nombrado en el permiso" es un hecho de **autorización**: la DGAC
    aprobó un padrón, y quien no está en él no está autorizado. Un equipo
    prestado de CC110 que **sí** figura en el permiso de CC738 vuela sin
    problema, y eso es lo correcto — la faena de origen no autoriza nada.
    """
    from apps.registry.selectors import operator_aircraft_compatibility_gaps

    check = Check(name=_("Operator and aircraft"))

    if operator_aircraft_compatibility_gaps([operator], [aircraft], today):
        check.warnings.append(
            Finding(
                label=_("Model qualification"),
                detail=_(
                    "No current qualification of this operator covers the model "
                    "%(model)s."
                )
                % {"model": aircraft.model},
                url=reverse("operator-detail", args=[operator.pk]),
            )
        )

    for subject, label, url_name in (
        (aircraft, _("Aircraft belongs elsewhere"), "aircraft-detail"),
        (operator, _("Operator belongs elsewhere"), "operator-detail"),
    ):
        if subject.cost_center_id and subject.cost_center_id != cost_center.pk:
            check.warnings.append(
                Finding(
                    label=label,
                    detail=_("Recorded in %(code)s, not in %(chosen)s.")
                    % {
                        "code": subject.cost_center.code,
                        "chosen": cost_center.code,
                    },
                    url=reverse(url_name, args=[subject.pk]),
                )
            )
    return check


def can_fly(aircraft, operator, cost_center, today):
    """El veredicto de la terna, con las cuatro comprobaciones a la vista.

    El orden no es alfabético: aeronave, operador, permiso y por último cómo
    encajan entre sí. Es el orden en el que quien está en faena mira las cosas —
    el equipo delante, la persona al lado, el papel en el bolsillo— y leer un
    veredicto en el orden en que se comprueba es lo que permite abandonarlo a la
    mitad cuando ya salió que no.
    """
    return Verdict(
        checks=[
            _check_aircraft(aircraft, today),
            _check_operator(operator, today, aircraft),
            _check_permission(aircraft, operator, cost_center, today),
            _check_pairing(aircraft, operator, cost_center, today),
        ]
    )


def horizon(today):
    """La fecha hasta la que se avisa. Para que la pantalla pueda decirla en vez
    de dejar al lector deducir de dónde salió el ámbar."""
    return today + timedelta(days=WARNING_HORIZON_DAYS)


def check_aircraft_for_assistant(aircraft, today):
    """Lo que los registros dicen de UNA aeronave, para el asistente (`LV-340`).

    No es `can_fly()` ni lo sustituye: no mira a ninguna persona (un operador es dato
    personal y no viaja al servicio externo) y **no autoriza nada**. Reutiliza
    `_expiry_finding` para que la regla de fechas sea la misma que la de la pantalla
    «¿Puedo volar?». Devuelve sólo datos acotados: etiquetas fijas, el tipo de documento
    del CATÁLOGO (nunca el título, que es texto libre), fecha ISO y una bandera.
    """
    from apps.operations.grounding import aircraft_grounding, registration_gap
    from apps.operations.models import FlightPermission

    blockers, warnings = [], []

    def put(outcome, item, expiry, flag):
        entry = {
            "item": item,
            "date": expiry.isoformat() if expiry else None,
            "flag": flag,
        }
        (blockers if outcome == "blocker" else warnings).append(entry)

    def flag_for(expiry):
        if expiry is None:
            return "missing"
        return "expired" if expiry < today else "expiring"

    # `LV-462`: el estado del fuselaje y los dos bloqueos nuevos salen de `grounding`.
    reasons, docs, _levels = aircraft_grounding(aircraft, today)
    codes = {reason.code for reason in reasons}
    if codes & set(AIRFRAME_CODES.values()):
        put("blocker", "airframe_status", None, aircraft.status)

    outcome, _finding = _expiry_finding("", aircraft.insurance_expiry, today, "", "")
    if outcome:
        put(
            outcome,
            "insurance",
            aircraft.insurance_expiry,
            flag_for(aircraft.insurance_expiry),
        )

    for document in without_renewed(docs, today):  # LV-668
        if document.expiry_date is None:
            continue
        outcome, _finding = _expiry_finding("", document.expiry_date, today, "", "")
        if outcome:
            put(
                outcome,
                document.doc_type.name,
                document.expiry_date,
                flag_for(document.expiry_date),
            )

    if "registration_missing" in codes:
        put("blocker", "registration", None, "missing")
    elif registration_gap(docs):
        put("warning", "registration", None, "missing")  # LV-468: apagado, solo aviso
    if "level_overdue" in codes:
        put("blocker", "maintenance_level", None, "overdue")

    if aircraft.cost_center_id is None:
        put("warning", "site_permit", None, "no_site")
    elif not FlightPermission.objects.filter(
        cost_center_id=aircraft.cost_center_id,
        is_active=True,
        status=FlightPermission.STATUS_APPROVED,
        valid_from__lte=today,
        valid_until__gte=today,
    ).exists():
        put("blocker", "site_permit", None, "no_current_permit")

    return {"blockers": blockers, "warnings": warnings}
