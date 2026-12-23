"""Deterministic compliance KPIs.

Shared by the report views, the `compliance_report` command and the executive
report, so the number a manager reads in a spreadsheet is the same one the
email quotes. No wording or formatting decisions live here.
"""

from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.db.models import Count, Exists, Q, Subquery
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext, pgettext

from apps.compliance.digest import HORIZON_DAYS
from apps.compliance.urgency import URGENCY_BUCKETS
from apps.compliance.kpis import operational_kpis, permit_counts
from apps.compliance.models import Alert, Document
from apps.core.exports import display_value
from apps.core.tenancy import DEFAULT_TENANT_SLUG, scope_queryset_to_visible_tenants
from apps.registry.models import Aircraft, CostCenter, Operator
from apps.registry.selectors import linked_drones_count


# LV-129: cómo se llega al centro de costo desde cada modelo que una alerta
# puede apuntar. Declarado como mapa y no como cadena de `if`s porque el día que
# `WATCHABLE_MODELS` crezca, lo que hay que revisar es esta tabla — y un modelo
# que falte se ve, mientras que un `elif` olvidado no.
#
# `compliance.document` no está acá a propósito: cuelga de una relación genérica
# y su centro de costo se resuelve al revés, con `documents_for_cost_center`,
# que la usa a través de `_subject_scope`.
ALERT_COST_CENTER_PATHS = {
    "registry.aircraft": "cost_center",
    "registry.operator": "cost_center",
    "registry.qualification": "operator__cost_center",
    # LV-158: la prueba de conocimientos es de una persona, así que su faena es
    # la de esa persona -- el mismo camino que la habilitación.
    "registry.knowledgeassessment": "operator__cost_center",
    "operations.flightpermission": "cost_center",
    "maintenance.maintenancerecord": "aircraft__cost_center",
    "compliance.monthlycompliancereview": "cost_center",
    "compliance.missionreview": "cost_center",
    # LV-204: los tres que faltaban, y faltaban contra una lista que ya existía.
    # Pedido del usuario mirando la bandeja: *"la alerta debe mostrar de qué CC
    # pertenece la entidad, en todo tipo de caso"* — la fila de la aeronave
    # llevaba su chip `CC633` y la del documento no llevaba ninguno.
    #
    # `DOCUMENTABLE_MODELS` (`apps/compliance/forms.py`) declara a qué puede
    # colgar un documento, y esta tabla no la seguía: `geoplan` y `flightrequest`
    # los agregó `R10.5` precisamente porque los papeles de una faena llegan
    # **antes** que el permiso, así que son de los más probables en la etapa
    # temprana — y eran justo los que quedaban sin faena. Hay un test que cruza
    # las dos listas para que no vuelva a desalinearse; es el mismo tipo de
    # desalineación que `LV-188` acabó de pagar entre el filtro y la atribución.
    #
    # `"pk"` en el centro de costo no es un truco: la faena de un centro de costo
    # es él mismo, y escribirlo como ruta lo mete por la puerta normal en vez de
    # exigir un caso especial en las dos funciones que recorren esta tabla.
    "registry.costcenter": "pk",
    "geo.geoplan": "cost_center",
    "operations.flightrequest": "cost_center",
}


def _subject_scope(cost_center, *, only_active):
    """`Q` sobre `(content_type, object_id)` para lo atribuible a `cost_center`.

    LV-188: **la única forma de recorrer los modelos con faena declarada.** Antes
    había dos recorridos: `alerts_for_cost_center` iteraba
    `ALERT_COST_CENTER_PATHS` completa y `documents_for_cost_center` mantenía su
    propia lista escrita a mano — `Aircraft` y `Operator`, dos de siete. La
    consecuencia era visible en el panel: un documento colgado de un permiso de
    vuelo salía con el chip de su faena y **desaparecía al filtrar por esa misma
    faena**, porque el chip lo pone `cost_centers_for_refs` (que sí va sobre la
    tabla) y el filtro lo ponía la lista corta. Y no era sólo la pantalla: la
    misma función alimenta el informe de cumplimiento por faena, donde no hay
    filtro de usuario de por medio, así que los documentos que cuelgan de un
    permiso, de un mantenimiento, de una habilitación o de una revisión mensual
    **no contaban en el cumplimiento de ninguna faena**.

    Con subconsulta y no con `list(values_list("pk"))`: una consulta en total en
    vez de una por modelo, y sin traer a Python ids que sólo van a volver a la
    base. Importa acá porque el informe llama a esto **una vez por faena**.

    `only_active` es el criterio de quien pregunta, no una preferencia:
    - los **documentos** se cuentan como trabajo de cumplimiento, así que un
      sujeto archivado no aporta (criterio que ya tenía la lista corta);
    - las **alertas** se atribuyen, no se cuentan: una alerta sobre un registro
      archivado sigue perteneciendo a su faena, igual que en
      `_direct_cost_center_ids`.

    `Q(pk__in=[])` es el neutro del `|`: sin ningún sujeto, el resultado es vacío
    y no "todo".

    **`LV-189`: un sujeto en estado terminal tampoco aporta.** Una aeronave
    `retired` sigue `is_active=True`, así que sus documentos contaban; y desde
    que `LV-188` ensanchó la tabla, contaban también las cartas de permisos
    caducados y denegados. **Un registro que terminó no es cumplimiento
    pendiente de nadie** — es la misma regla que `LV-120` y `LV-83` ya
    aplicaron al cerrar permisos por fecha, y que `fleet_availability` aplica
    excluyendo `retired` del denominador: contarlo hace que el porcentaje baje
    para siempre por una decisión correcta.

    Va **sólo en la rama de documentos**, no en la de alertas, por lo mismo que
    `only_active`: una alerta sobre un registro cerrado sigue **perteneciendo**
    a su faena aunque ya no sea trabajo.

    El `if statuses` no es defensivo por si acaso: de los diez modelos de la
    tabla, **cuatro no tienen campo `status`** (`CostCenter`, `Operator`,
    `Qualification`, `KnowledgeAssessment`), y un `exclude(status__in=())` a
    ciegas sobre ellos es un `FieldError`. `terminal_statuses` devuelve el
    conjunto vacío para todos ellos, así que la comprobación es la que traduce
    "este modelo no declara ninguno" en "no filtres".

    ⚠️ **`geo.geoplan` declara el conjunto vacío y está bien**, aunque tenga
    `status` con `rejected`: de ahí se sale con "Reanudar edición"
    (`PLAN_TRANSITIONS`), así que un plan rechazado es trabajo que **volvió**, no
    trabajo que terminó. `STATUS_BLOCKED` responde otra pregunta —dónde se
    detiene el flujo— y confundirlo con lo terminal habría sacado del
    cumplimiento documentos de planes vivos.
    """
    from django.apps import apps as django_apps

    from apps.compliance.watchables import terminal_statuses

    # LV-524: también una lista de ids de faena (una sola consulta para varias).
    pks = cost_center if isinstance(cost_center, list) else [cost_center.pk]
    scope = Q(pk__in=[])
    for label, path in ALERT_COST_CENTER_PATHS.items():
        app_label, model_name = label.split(".", 1)
        try:
            model = django_apps.get_model(app_label, model_name)
        except LookupError:  # pragma: no cover - un modelo retirado del registro
            continue
        # Se filtra por **el pk y no por la instancia**: para una ruta de FK
        # (`cost_center`, `operator__cost_center`) Django acepta las dos, pero
        # `LV-204` agregó `"pk"` como ruta —la faena de un centro de costo es él
        # mismo— y ahí el campo es un `UUIDField`, no una relación: pasarle la
        # instancia hace que intente leer su `__str__` como UUID y levanta
        # `"CC738 - MLP" no es un UUID válido`. El pk sirve para las tres formas.
        subjects = model.objects.filter(**{f"{path}__in": pks})
        if only_active:
            subjects = subjects.filter(is_active=True)
            # Dentro de la subconsulta y no en un bucle de Python: el informe
            # llama a esto una vez por faena, y hay un test que fija que todo
            # esto sea **una sola** consulta.
            statuses = terminal_statuses(model)
            if statuses:
                subjects = subjects.exclude(status__in=statuses)
        scope |= Q(
            content_type=ContentType.objects.get_for_model(model),
            object_id__in=subjects.values("pk"),
        )
    return scope


def documents_for_cost_center(cost_center, queryset=None):
    """Los documentos que cuelgan de un registro de esta faena.

    `Document` apunta a su sujeto por una relación genérica, así que la faena no
    se alcanza con un join: se emparejan `(content_type, object_id)` contra los
    sujetos de la faena. **Los sujetos posibles son los de
    `ALERT_COST_CENTER_PATHS`** — ver `_subject_scope`, y `LV-188` por qué esta
    función tenía su propia lista de dos.
    """
    base = queryset if queryset is not None else Document.objects.all()
    return base.filter(_subject_scope(cost_center, only_active=True))


def _direct_cost_center_ids(ids_by_content_type):
    """`{(ct_id, pk): cost_center_id}` para los modelos con ruta declarada.

    Una consulta por modelo presente, con `values_list("pk", path)` — que para
    `"operator__cost_center"` devuelve el id del centro de costo sin traer el
    objeto. Sin filtro `is_active`, igual que `alerts_for_cost_center`: una
    alerta sobre un registro archivado sigue perteneciendo a su faena.
    """
    from django.apps import apps as django_apps

    resolved = {}
    for label, path in ALERT_COST_CENTER_PATHS.items():
        app_label, model_name = label.split(".", 1)
        try:
            model = django_apps.get_model(app_label, model_name)
        except LookupError:  # pragma: no cover - un modelo retirado del registro
            continue
        content_type_id = ContentType.objects.get_for_model(model).id
        ids = ids_by_content_type.get(content_type_id)
        if not ids:
            continue
        for pk, cost_center_id in model.objects.filter(pk__in=ids).values_list(
            "pk", path
        ):
            if cost_center_id is not None:
                resolved[(content_type_id, pk)] = cost_center_id
    return resolved


def _group_by_content_type(refs):
    grouped = {}
    for content_type_id, object_id in refs:
        grouped.setdefault(content_type_id, []).append(object_id)
    return grouped


def cost_centers_for_refs(refs):
    """`{(content_type_id, object_id): CostCenter}` para referencias genéricas.

    LV-146: la inversa de `alerts_for_cost_center`. Esa acota un queryset a una
    faena; ésta dice a qué faena pertenece cada fila, que es lo que la bandeja
    de alertas y los vencimientos del panel necesitan para **mostrarlo**.

    Va sobre la **misma** `ALERT_COST_CENTER_PATHS`, así que la columna nueva y
    el filtro que ya existe no pueden discrepar por construcción — y el día que
    `WATCHABLE_MODELS` crezca hay un solo lugar que revisar.

    `refs` es un iterable de `(content_type_id, object_id)`: sirve tanto para
    una página de alertas como para una lista de documentos.

    Coste: una consulta por modelo presente, más una por los documentos y su
    segunda vuelta, más una por los centros de costo. **Nunca una por fila.**

    El caso `Document` se resuelve en dos pasos y no con recursión: el sujeto de
    un documento es una aeronave, un operador o un centro de costo, nunca otro
    documento, así que la terminación es estructural y no una suposición.

    Devuelve la clave **sólo cuando hay faena resuelta**, así `mapa.get(ref) is
    None` cubre los tres casos de "sin faena" con una sola rama en la plantilla:
    modelo sin ruta declarada, FK nula (la de `Aircraft` y `Operator` lo es), y
    documento de empresa.
    """
    refs = list(refs)
    if not refs:
        return {}
    resolved = _direct_cost_center_ids(_group_by_content_type(refs))

    document_ct = ContentType.objects.get_for_model(Document).id
    document_ids = _group_by_content_type(refs).get(document_ct)
    if document_ids:
        subjects = {}
        for pk, subject_ct, subject_id in Document.objects.filter(
            pk__in=document_ids
        ).values_list("pk", "content_type_id", "object_id"):
            subjects.setdefault((subject_ct, subject_id), []).append(pk)
        subject_cost_centers = _direct_cost_center_ids(
            _group_by_content_type(subjects.keys())
        )
        for subject_ref, document_pks in subjects.items():
            cost_center_id = subject_cost_centers.get(subject_ref)
            if cost_center_id is None:
                continue
            for pk in document_pks:
                resolved[(document_ct, pk)] = cost_center_id

    cost_centers = CostCenter.objects.in_bulk(set(resolved.values()))
    return {
        ref: cost_centers[cost_center_id]
        for ref, cost_center_id in resolved.items()
        if cost_center_id in cost_centers
    }


def document_subjects(documents):
    """`{pk del documento: de qué cuelga, en palabras}`. LV-186.

    Pedido del usuario mirando los vencimientos del panel: una fila decía
    *"Documento · Carta Permiso"* y nada más. El título de un documento no dice
    **de cuál** es — hay una carta por permiso— así que la fila obligaba a abrir
    para saber a qué se refiere, que es justo lo que una lista de vencimientos
    existe para evitar.

    Las otras cuatro fuentes no tienen este problema porque su etiqueta **es**
    el sujeto: la matrícula para un seguro, el nombre para una credencial. El
    documento es el único que cuelga de otra cosa.

    Una consulta por tipo de sujeto presente y **ninguna por fila**, la misma
    disciplina que `cost_centers_for_refs`: esto se dibuja en el panel, que se
    abre en cada inicio de sesión.

    Devuelve la clave **sólo cuando el sujeto existe**, así una entrada ausente
    cubre de una sola forma los dos casos honestos: el documento de empresa, que
    cuelga del tenant y no de un registro, y el sujeto borrado.
    """
    documents = list(documents)
    if not documents:
        return {}
    by_type = {}
    for document in documents:
        by_type.setdefault(document.content_type_id, {}).setdefault(
            str(document.object_id), []
        ).append(document.pk)

    labels = {}
    for content_type_id, ids in by_type.items():
        content_type = ContentType.objects.get_for_id(content_type_id)
        model = content_type.model_class()
        if model is None:
            continue
        for subject in model._default_manager.filter(pk__in=list(ids)):
            for pk in ids.get(str(subject.pk), []):
                labels[pk] = str(subject)
    return labels


def alerts_for_cost_center(queryset, cost_center):
    """Acotar alertas a un centro de costo, resolviendo la GenericForeignKey.

    LV-129: la tarjeta "Alertas pendientes" del panel **ignoraba el filtro por
    centro de costo**. Elegir una faena cambiaba todas las tarjetas menos ésa,
    porque la consulta contaba las alertas de toda la operación — un número
    ajeno al filtro, presentado junto a otros que sí lo respetan.

    Mismo problema y misma forma que `documents_for_cost_center`: no hay join
    posible hacia el sujeto, así que se emparejan `(content_type, object_id)`
    contra los sujetos de la faena. **Las dos van por `_subject_scope`** desde
    `LV-188`, que es lo que impide que vuelvan a discrepar en qué modelos
    conocen.

    Un modelo sin ruta declarada **queda fuera** cuando hay filtro. Es la
    lectura honesta: si no se puede atribuir a una faena, no es de esa faena.
    Sin filtro no se toca nada.

    Acá los sujetos archivados **entran**: una alerta sobre un registro
    archivado sigue perteneciendo a su faena, y esconderla del filtro la
    escondería de la única pantalla donde alguien la cerraría.
    """
    if cost_center is None:
        return queryset

    scope = _subject_scope(cost_center, only_active=False)

    documents = documents_for_cost_center(
        cost_center, Document.objects.filter(is_active=True)
    )
    scope |= Q(
        content_type=ContentType.objects.get_for_model(Document),
        object_id__in=documents.values("pk"),
    )
    return queryset.filter(scope)


def _cost_center_row(cost_center, doc_type, today):
    documents = documents_for_cost_center(
        cost_center,
        Document.objects.filter(is_active=True, is_current_version=True),
    )
    if doc_type:
        documents = documents.filter(doc_type=doc_type)

    # One aggregate instead of iterating every document in Python: the loop
    # loaded the cost center's whole document table per row, which turns the
    # report from instant to seconds within a few years of accumulation.
    boundaries = {
        key: today + timedelta(days=cutoff) for key, cutoff in URGENCY_BUCKETS
    }
    counted = documents.aggregate(
        total=Count("pk"),
        expired=Count("pk", filter=Q(expiry_date__lt=today)),
        due_7=Count(
            "pk", filter=Q(expiry_date__gte=today, expiry_date__lte=boundaries["due_7"])
        ),
        due_15=Count(
            "pk",
            filter=Q(
                expiry_date__gt=boundaries["due_7"],
                expiry_date__lte=boundaries["due_15"],
            ),
        ),
        due_30=Count(
            "pk",
            filter=Q(
                expiry_date__gt=boundaries["due_15"],
                expiry_date__lte=boundaries["due_30"],
            ),
        ),
    )
    counters = {key: counted[key] for key in ("expired", "due_7", "due_15", "due_30")}
    total = counted["total"]

    # LV-49: DGAC vigencias (Operator.credential_expiry, Aircraft.insurance_expiry)
    # already drive real alerts (LV-29's "Credenciales DGAC"/"Seguros JAC" rules)
    # but were never reflected here, so this report read 0/0.0% for every cost
    # center while the alert list showed real open items for the same data.
    # Only merged in when no doc_type filter narrows the view: vigencias are
    # not Document rows and have no doc_type, so a type-filtered report should
    # not silently pull them back in.
    if doc_type is None:
        for model, field in (
            (Operator, "credential_expiry"),
            (Aircraft, "insurance_expiry"),
        ):
            vigencias = _vigencia_bucket_counts(
                model.objects.filter(cost_center=cost_center, is_active=True),
                field,
                today,
                boundaries,
            )
            total += vigencias["total"]
            for key in ("expired", "due_7", "due_15", "due_30"):
                counters[key] += vigencias[key]

    valid = total - counters["expired"]
    return {
        "code": cost_center.code,
        "name": cost_center.name,
        # LV-524: la anota `build_compliance_report`; `None` = no se pidió o sin permiso.
        "drones": getattr(cost_center, "linked_drones", None),
        "total": total,
        "valid": valid,
        "valid_pct": round(valid * 100 / total, 1) if total else 0.0,
        "expired": counters["expired"],
        "due_7": counters["due_7"],
        "due_15": counters["due_15"],
        "due_30": counters["due_30"],
        "due_horizon": due_within_horizon(counters),
    }


def _vigencia_bucket_counts(queryset, date_field, today, boundaries):
    """Expired/due-soon counters for a DGAC vigencia field.

    Unlike Document.expiry_date -- where null means "this document type never
    expires" and the row still counts as valid -- a null vigencia means the
    value was never entered in the fiche. Those rows are excluded entirely
    rather than counted as valid, matching how generate_alerts already treats
    these same fields (LV-29: only aircraft/operators with a value set are
    watched).
    """
    present = queryset.filter(**{f"{date_field}__isnull": False})
    return present.aggregate(
        total=Count("pk"),
        expired=Count("pk", filter=Q(**{f"{date_field}__lt": today})),
        due_7=Count(
            "pk",
            filter=Q(
                **{
                    f"{date_field}__gte": today,
                    f"{date_field}__lte": boundaries["due_7"],
                }
            ),
        ),
        due_15=Count(
            "pk",
            filter=Q(
                **{
                    f"{date_field}__gt": boundaries["due_7"],
                    f"{date_field}__lte": boundaries["due_15"],
                }
            ),
        ),
        due_30=Count(
            "pk",
            filter=Q(
                **{
                    f"{date_field}__gt": boundaries["due_15"],
                    f"{date_field}__lte": boundaries["due_30"],
                }
            ),
        ),
    )


# Oldest-first cap on the open-alert list. The report is a status overview,
# not the alert queue: past this size the marginal row adds nothing the
# alert list page does not show better.
OPEN_ALERTS_LIMIT = 200


def _scoped_alerts(queryset, user):
    """Las alertas de las empresas de `user` (la de una alerta es la de su regla); sin `user`, todas."""
    if user is None:
        return queryset
    return scope_queryset_to_visible_tenants(queryset, user, "alert_rule__tenant_id")


def _open_alerts(cost_center, today, user=None):
    alerts = list(
        _scoped_alerts(Alert.objects.filter(is_active=True, is_resolved=False), user)
        .select_related("alert_rule", "content_type")
        .order_by("triggered_at")[:OPEN_ALERTS_LIMIT]
    )
    # str(alert.content_object) resolved each watched entity with its own
    # query - one per open alert, unbounded. Fetch them grouped by type
    # instead: one query per distinct content type.
    by_type = {}
    for alert in alerts:
        by_type.setdefault(alert.content_type, set()).add(alert.object_id)
    entities = {}
    for content_type, ids in by_type.items():
        model = content_type.model_class()
        if model is None:
            continue
        for obj in model._default_manager.filter(pk__in=ids):
            entities[(content_type.pk, obj.pk)] = obj

    rows = []
    for alert in alerts:
        entity = entities.get((alert.content_type_id, alert.object_id))
        # The received cost_center filter used to be accepted and ignored, so
        # a filtered report still listed every cost center's alerts.
        if cost_center is not None and entity is not None:
            entity_center = getattr(entity, "cost_center_id", None)
            if entity_center is None:
                operator = getattr(entity, "operator", None)
                entity_center = getattr(operator, "cost_center_id", None)
            if entity_center is not None and entity_center != cost_center.pk:
                continue
        rows.append(
            {
                "entity": str(entity or "—"),
                "entity_type": alert.entity_label,
                "rule": alert.alert_rule.name,
                "triggered_at": timezone.localtime(alert.triggered_at).date(),
                "age_days": (
                    today - timezone.localtime(alert.triggered_at).date()
                ).days,
            }
        )
    return rows


def _resolution_stats(start, end, user=None):
    """Average alert -> resolution time for alerts resolved in the period."""
    resolved = _scoped_alerts(
        Alert.objects.filter(
            is_active=True,
            is_resolved=True,
            resolved_at__date__gte=start,
            resolved_at__date__lte=end,
        ),
        user,
    ).only("triggered_at", "resolved_at")
    days = [
        (alert.resolved_at - alert.triggered_at).total_seconds() / 86400
        for alert in resolved
    ]
    return {
        "resolved_count": len(days),
        "avg_days": round(sum(days) / len(days), 1) if days else None,
    }


SNAPSHOT_COUNTERS = ("total", "valid", "expired", "due_7", "due_15", "due_30")


def due_within_horizon(counters):
    """«Vence dentro de 30 días»: **la suma de los tres tramos** (LV-523, R2).

    `due_7`, `due_15` y `due_30` son tramos excluyentes (0-7, 8-15 y 16-30 días): el
    tercero **no** es «lo que vence en 30 días» sino «lo que vence entre 16 y 30».
    El resumen sumaba los tres y la comparación leía sólo `due_30`, así que una hoja
    decía 5 y 0 de lo mismo. Una sola definición, acá: la usan el informe, la
    comparación, el correo ejecutivo y el período anterior que viene de una
    instantánea (que guarda los tres tramos por separado, así que el acumulado se
    reconstruye exacto).
    """
    return counters["due_7"] + counters["due_15"] + counters["due_30"]


def documentary_rows(centers, doc_type, today):
    """Las filas documentales de cada faena y sus totales: `([(faena, fila)], totales)`.

    Es lo que el informe y `snapshot_compliance` (LV-372, F-08) comparten: el comando necesita la
    faena **con** su fila para guardar la FK y la empresa, y el informe sólo las filas. Los totales
    llevan los seis contadores; `valid_pct` lo agrega quien lo muestra.
    """
    pairs = [(center, _cost_center_row(center, doc_type, today)) for center in centers]
    totals = {key: sum(row[key] for _center, row in pairs) for key in SNAPSHOT_COUNTERS}
    return pairs, totals


def build_compliance_report(
    start=None, end=None, cost_center=None, doc_type=None, user=None
):
    """Return the KPI structure for a period.

    `user` (LV-372, F-08): quien mira. Con él, **todo** el informe se acota a las empresas de esa
    persona: faenas, alertas, mantenciones, permisos y los KPI operacionales. Sin él (los jobs, el
    correo ejecutivo y los snapshots, que corren sin sesión) el informe es el de toda la
    organización, como siempre.

    `start`/`end` bound the resolution statistics; the expiry counters are
    always relative to today, because "expiring in 7 days" only means anything
    from now.
    """
    # `timezone.localdate()`, not `date.today()`: `_resolution_stats` filters
    # `resolved_at__date`, which the database evaluates in the project timezone.
    # A naive OS date disagrees with it whenever the two differ — with
    # TIME_ZONE="UTC" and an operator west of Greenwich, that is every evening,
    # and alerts resolved in those hours dropped out of the period silently.
    today = timezone.localdate()
    end = end or today
    start = start or (end - timedelta(days=30))

    centers = CostCenter.objects.filter(is_active=True).order_by("code")
    if user is not None:
        centers = scope_queryset_to_visible_tenants(centers, user)
    if cost_center:
        centers = centers.filter(pk=cost_center.pk)
    # LV-524: cifra de flota, así que exige el permiso de ver aeronaves.
    shows_drones = user is None or user.has_perm("registry.view_aircraft")
    if shows_drones:
        centers = centers.annotate(linked_drones=linked_drones_count())

    pairs, totals = documentary_rows(centers, doc_type, today)
    rows = [row for _center, row in pairs]
    totals["valid_pct"] = (
        round(totals["valid"] * 100 / totals["total"], 1) if totals["total"] else 0.0
    )
    totals["due_horizon"] = due_within_horizon(totals)
    totals["drones"] = sum(row["drones"] for row in rows) if shows_drones else None

    return {
        "generated_on": today,
        "period": {"start": start, "end": end},
        "horizon_days": HORIZON_DAYS,
        "filters": {
            "cost_center": cost_center.code if cost_center else None,
            "doc_type": doc_type.name if doc_type else None,
        },
        "by_cost_center": rows,
        "totals": totals,
        "open_alerts": _open_alerts(cost_center, today, user),
        "resolution": _resolution_stats(start, end, user),
        # LV-8f: maintenance still needing planning is an open compliance gap.
        "incomplete_maintenance": _incomplete_maintenance_count(cost_center, user),
        # R7.7: the two operational KPIs derivable without Deliverable (R7.4)
        # or NonConformity (R7.6). Fleet-wide on purpose -- availability is a
        # property of the fleet, not of a cost center's slice of it.
        "operational_kpis": operational_kpis(start, end, user),
        # LV-201: los permisos vigentes, atrasados y esperando a la DGAC, con la
        # **misma función que dibuja el panel** (`kpis.permit_counts`). El pedido
        # del usuario nombraba las dos pantallas, y dos cálculos separados de la
        # misma cifra es cómo el informe que alguien imprime y el panel que otro
        # mira dejan de coincidir. A diferencia de `operational_kpis`, éste **sí**
        # respeta el filtro por faena: un permiso pertenece a una, y la pregunta
        # "cuántos tengo vigentes" se hace por faena.
        "permits": permit_counts(today, cost_center, user, lazy_scope=True),
    }


def latest_snapshot_before(day, cost_center=None, user=None):
    """R7.7: the most recent `ComplianceSnapshot` strictly before `day`.

    `None` when no history has been recorded yet -- a fresh install, or one
    where `snapshot_compliance` has never run. Callers must degrade instead of
    failing: an empty history is the normal state on day one.

    LV-372 (F-08): la fila consolidada es **una por empresa**. Para la consolidada se toman las
    empresas que la persona ve (todas las activas si es superusuario o no hay `user`, como en los
    jobs) y la última fecha anterior que tenga consolidadas de ellas; si esa fecha no tiene la fila
    de **todas**, devuelve `None` y el informe recalcula el periodo anterior (el camino de siempre
    sin historial), porque una suma parcial leería como una baja que no ocurrió. Con una sola
    empresa devuelve su fila; con varias, la suma de los seis contadores en un `ComplianceSnapshot`
    **sin guardar** (`valid_pct` es una propiedad). Las filas por faena no tienen el problema: la
    faena ya viene acotada.
    """
    from apps.core.models import OperationalTenant

    from .models import ComplianceSnapshot

    queryset = ComplianceSnapshot.objects.filter(
        date__lt=day, cost_center=cost_center, is_active=True
    )
    if cost_center is not None:
        if user is not None:
            queryset = scope_queryset_to_visible_tenants(
                queryset, user, "cost_center__tenant_id"
            )
        return queryset.order_by("-date").first()

    if user is None or user.is_superuser:
        expected = OperationalTenant.objects.filter(is_active=True)
    else:
        # La regla de `visible_tenant_ids` (miembro activo de alguna; si de ninguna, la empresa por
        # defecto) como subconsulta: llamarla aquí costaría 2 consultas que el Reporte de vigencia
        # no tiene en su presupuesto (#181), porque el resto de su alcance es perezoso.
        member_of = OperationalTenant.objects.filter(members=user, is_active=True)
        expected = OperationalTenant.objects.filter(
            Q(pk__in=member_of.values("pk"))
            | (~Exists(member_of) & Q(slug=DEFAULT_TENANT_SLUG))
        )  # Una sola consulta (techo de consultas del Reporte de vigencia, #181): la última fecha con
    # consolidadas de esas empresas y «no falta la fila de ninguna» van como subconsultas.
    queryset = queryset.filter(tenant_id__in=expected.values("pk"))
    latest_day = queryset.order_by("-date").values("date")[:1]
    day_rows = queryset.filter(date=Subquery(latest_day))
    missing = expected.exclude(pk__in=day_rows.values("tenant_id"))
    rows = list(day_rows.filter(~Exists(missing)).order_by("tenant_id"))
    if not rows:
        return None
    if len(rows) == 1:
        return rows[0]
    return ComplianceSnapshot(
        date=rows[0].date,
        cost_center=None,
        **{key: sum(getattr(row, key) for row in rows) for key in SNAPSHOT_COUNTERS},
    )


def totals_from_snapshot(snapshot):
    """A stored snapshot in the same shape as `report["totals"]`, so it can
    stand in for a recomputed "previous period" without the comparison code
    needing to know where the numbers came from."""
    return {
        "total": snapshot.total,
        "valid": snapshot.valid,
        "expired": snapshot.expired,
        "due_7": snapshot.due_7,
        "due_15": snapshot.due_15,
        "due_30": snapshot.due_30,
        "due_horizon": due_within_horizon(
            {
                "due_7": snapshot.due_7,
                "due_15": snapshot.due_15,
                "due_30": snapshot.due_30,
            }
        ),
        "valid_pct": snapshot.valid_pct,
    }


def previous_period(start, end):
    """The period of equal length immediately before [start, end] -- what
    "compared with last period" means throughout the executive report."""
    length = (end - start).days
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=length)
    return previous_start, previous_end


# R6.4: shared by the executive email (send_executive_report) and the web
# report page, so both read the same comparison instead of the web page
# showing the raw counters while only the inbox says whether they are
# getting better or worse. "lower_is_better" decides whether a rise reads as
# an improvement or a regression, so the wording never contradicts the number.
COMPARED_KPIS = [
    ("valid_pct", _("Valid documents (%)"), False),
    ("expired", _("Expired documents"), True),
    # LV-523 (R2): el acumulado (0-30 días), no el tramo 16-30 que es `due_30`.
    ("due_horizon", _("Expiring within 30 days"), True),
]


def format_delta(delta):
    """La variación como se lee: `0`, `+2`, `−1` (LV-523, R4).

    Antes se imprimía `f"{delta:+g}"`, que da `+0` para «sin cambio», y en el PDF
    además se le anteponía el apóstrofo de `neutralize`: `'+0`. El signo menos es el
    verdadero (U+2212), no el guion, y el decimal lleva coma en español.
    """
    if not delta:
        return "0"
    sign = "+" if delta > 0 else "−"
    return sign + display_value(abs(delta))


def compare_periods(current, previous):
    """Each COMPARED_KPIS totals entry, current vs. previous, plus alert
    resolution counts (always reported "flat" -- more resolutions is not
    unambiguously better or worse, unlike a lower expired count)."""
    comparison = []
    for key, label, lower_is_better in COMPARED_KPIS:
        now = current["totals"][key]
        before = previous["totals"][key]
        delta = round(now - before, 1)
        if delta == 0:
            direction = "flat"
        elif (delta < 0) == lower_is_better:
            direction = "better"
        else:
            direction = "worse"
        comparison.append(
            {
                "key": key,
                "label": label,
                "current": now,
                "previous": before,
                "delta": delta,
                "delta_text": format_delta(delta),
                "direction": direction,
            }
        )
    comparison.append(
        {
            "label": _("Alerts resolved in the period"),
            "current": current["resolution"]["resolved_count"],
            "previous": previous["resolution"]["resolved_count"],
            "delta": (
                current["resolution"]["resolved_count"]
                - previous["resolution"]["resolved_count"]
            ),
            "delta_text": format_delta(
                current["resolution"]["resolved_count"]
                - previous["resolution"]["resolved_count"]
            ),
            "direction": "flat",
        }
    )
    return comparison


def _incomplete_maintenance_count(cost_center, user=None):
    """LV-8e/8f: maintenance flagged 'to be defined' or missing a scheduled
    date, and not yet completed. A cross-app read, scoped by cost center via
    the aircraft when one is selected."""
    from apps.maintenance.models import MaintenanceRecord

    queryset = MaintenanceRecord.objects.filter(
        is_active=True, status__in=["pending", "in_progress"]
    ).filter(Q(maintenance_type="to_be_defined") | Q(scheduled_date__isnull=True))
    if user is not None:
        queryset = scope_queryset_to_visible_tenants(
            queryset, user, "aircraft__tenant_id"
        )
    if cost_center is not None:
        queryset = queryset.filter(aircraft__cost_center=cost_center)
    return queryset.count()


COST_CENTER_HEADERS = [
    "Centro de costo",
    "Nombre",
    _("Linked drones"),
    "Documentos",
    "Vigentes",
    "% vigentes",
    "Vencidos",
    # LV-523 (R3): son tramos que no se solapan (0-7, 8-15 y 16-30 días); el
    # rótulo «<=15d» los hacía pasar por acumulados.
    "Vence 0–7 d",
    "Vence 8–15 d",
    "Vence 16–30 d",
]

ALERT_HEADERS = ["Entidad", "Tipo", "Regla", "Detectada", "Antigüedad (días)"]


def cost_center_rows(report):
    return [
        [
            row["code"],
            row["name"],
            "—" if row["drones"] is None else row["drones"],
            row["total"],
            row["valid"],
            row["valid_pct"],
            row["expired"],
            row["due_7"],
            row["due_15"],
            row["due_30"],
        ]
        for row in report["by_cost_center"]
    ]


def alert_rows(report):
    return [
        [
            alert["entity"],
            alert["entity_type"],
            alert["rule"],
            alert["triggered_at"],
            alert["age_days"],
        ]
        for alert in report["open_alerts"]
    ]


# LV-524: cuántas líneas de «qué hay que resolver» entran en la primera hoja.
PENDING_LIMIT = 6


def pending_items(user=None, cost_center=None, doc_type=None, today=None):
    """Lo vencido y lo que vence en el horizonte, ítem por ítem, del más urgente al menos.

    Las **mismas fuentes** que cuentan los tramos de `_cost_center_row` (documentos
    vigentes de la faena más, sin filtro de tipo, las credenciales DGAC y los seguros
    JAC), así que su largo es «vencidos + por vencer» del informe. Consultas fijas,
    no por faena. Las vigencias sólo se listan a quien puede ver esos registros.
    """
    today = today or timezone.localdate()
    limit_date = today + timedelta(days=max(cutoff for _key, cutoff in URGENCY_BUCKETS))
    centers = CostCenter.objects.filter(is_active=True)
    if user is not None:
        centers = scope_queryset_to_visible_tenants(centers, user)
    if cost_center:
        centers = centers.filter(pk=cost_center.pk)
    codes = dict(centers.values_list("pk", "code"))
    if not codes:
        return []

    documents = Document.objects.filter(
        is_active=True, is_current_version=True, expiry_date__lte=limit_date
    ).filter(_subject_scope(list(codes), only_active=True))
    if doc_type:
        documents = documents.filter(doc_type=doc_type)
    documents = list(documents.select_related("doc_type"))
    items = []
    if documents:
        content_type_id = ContentType.objects.get_for_model(Document).id
        centre_of = cost_centers_for_refs(
            [(content_type_id, document.pk) for document in documents]
        )
        subjects = document_subjects(documents)
        for document in documents:
            centre = centre_of.get((content_type_id, document.pk))
            items.append(
                (
                    subjects.get(document.pk) or document.title,
                    document.doc_type.name,
                    centre.code if centre else "—",
                    document.expiry_date,
                )
            )

    if doc_type is None:
        for model, field, permission, what in (
            (Operator, "credential_expiry", "view_operator", _("DGAC credential")),
            (Aircraft, "insurance_expiry", "view_aircraft", _("JAC insurance")),
        ):
            if user is not None and not user.has_perm(f"registry.{permission}"):
                continue
            label = "full_name" if model is Operator else "registration"
            items.extend(
                (record, str(what), codes[centre_id], expiry)
                for record, centre_id, expiry in model.objects.filter(
                    is_active=True,
                    cost_center_id__in=list(codes),
                    **{f"{field}__lte": limit_date},
                ).values_list(label, "cost_center_id", field)
            )

    return [
        {
            "expired": expiry < today,
            "status": str(
                pgettext("item status", "Expired") if expiry < today else _("Expiring")
            ),
            "record": record,
            "what": what,
            "code": code,
            "date": expiry,
        }
        for record, what, code, expiry in sorted(
            items, key=lambda item: (item[3], item[2], item[0])
        )
    ]


def pending_summary(report, items):
    """Las primeras `PENDING_LIMIT` filas y cuántas quedan sin listar (nunca negativo).

    El total sale de los contadores del informe, no de la lista: así «y N más» cuadra
    con las cifras aunque a esta persona no se le listen las vigencias.
    """
    shown = items[:PENDING_LIMIT]
    total = report["totals"]["expired"] + report["totals"]["due_horizon"]
    return {"rows": shown, "more": max(total - len(shown), 0)}


def compliance_conclusion(report, previous_expired=None):
    """La frase con que abre la hoja: `{level, headline, detail}`.

    `level`: `nodata` (nada que medir: nunca en verde), `critical`, `warning` u `ok`.
    `previous_expired` sólo se pasa cuando hay un historial contra el que comparar.
    """
    totals = report["totals"]
    due = totals["due_horizon"]
    expired = totals["expired"]
    if not totals["total"]:
        return {
            "level": "nodata",
            "headline": _("No data: there is nothing with an expiry date to measure."),
            "detail": "",
        }
    detail = []
    if expired:
        level = "critical"
        centres = sum(1 for row in report["by_cost_center"] if row["expired"])
        headline = ngettext(
            "Action required: %(count)s item expired.",
            "Action required: %(count)s items expired.",
            expired,
        ) % {"count": expired}
        detail.append(
            ngettext(
                "Cost centers affected: %(count)s.",
                "Cost centers affected: %(count)s.",
                centres,
            )
            % {"count": centres}
        )
        if due:
            detail.append(
                ngettext(
                    "%(count)s more expires within %(days)s days.",
                    "%(count)s more expire within %(days)s days.",
                    due,
                )
                % {"count": due, "days": report["horizon_days"]}
            )
    elif due:
        level = "warning"
        headline = ngettext(
            "Attention: %(count)s item expires within %(days)s days.",
            "Attention: %(count)s items expire within %(days)s days.",
            due,
        ) % {"count": due, "days": report["horizon_days"]}
    else:
        level = "ok"
        headline = _("Everything is up to date: %(total)s with no expiry pending.") % {
            "total": totals["total"]
        }
    if previous_expired is not None:
        delta = expired - previous_expired
        if delta:
            detail.append(
                _("Expired against the previous period: %(delta)s.")
                % {"delta": format_delta(delta)}
            )
        else:
            detail.append(_("Expired: no change against the previous period."))
    return {
        "level": level,
        "headline": str(headline),
        "detail": " ".join(str(part) for part in detail),
    }
