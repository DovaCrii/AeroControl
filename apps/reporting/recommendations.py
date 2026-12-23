"""Diseño 5: recomendaciones y compromisos, funciones puras sobre el payload.

Reglas fijas sobre cifras que el payload ya trae: no consultan la base, no evalúan causas y no
inventan plazos. El texto va en español literal (es el documento) y sin nombres de personas.
Se calculan al construir el informe y quedan congeladas en `payload["recommendations"]` y
`payload["commitments"]`.
"""

from .fleet_sheet import action_rows, fmt_date

#: Ventana de R1: el permiso vigente vence en esta cantidad de días o menos.
RENEW_DAYS = 30

#: Las reglas, tal como las explica el Anexo C.
RULES = (
    (
        "R1",
        "Permiso vigente que vence en 30 días o menos sin solicitud que lo renueve.",
    ),
    ("R2", "CC sin permiso ni solicitud en este informe y en el anterior."),
    ("R3", "CC cuyos permisos vigentes designan a un único operador."),
    ("R4", "Dron operativo que ningún permiso vigente ni en trámite de su CC nombra."),
    ("R5", "Seguro JAC vencido o sin fecha."),
    (
        "R6",
        "Incidente con informe escrito fuera del plazo interno o con datos o registro DGAC pendientes.",
    ),
    ("R7", "Indicadores sin dato al corte."),
    ("R8", "CC con drones vinculados y sin operación."),
)


def _join(items):
    items = list(items)
    if len(items) < 2:
        return "".join(items)
    return ", ".join(items[:-1]) + " y " + items[-1]


def _item(rule, text, cost_centre=None, **extra):
    return {"rule": rule, "text": text, "cost_centre": cost_centre, **extra}


def _renewals(payload):
    """R1: permisos vigentes (de CC con operación) por vencer sin solicitud que los renueve."""
    renewed = {
        row.get("renews")
        for row in payload.get("permits") or []
        if row.get("status") == "requested"
    } | {row.get("renews") for row in payload.get("upcoming_permits") or []}
    due = sorted(
        (
            row
            for row in payload.get("permits") or []
            if row.get("in_force")
            and row.get("in_operation", True)
            and row.get("days_remaining") is not None
            and row["days_remaining"] <= RENEW_DAYS
            and row.get("folio") not in renewed
        ),
        key=lambda row: (row["valid_until"], row["folio"]),
    )
    return [
        _item(
            "R1",
            f"Iniciar la renovación de {row['folio']} ({row['cost_centre']}), que vence el "
            f"{fmt_date(row['valid_until'])}: no hay solicitud que lo renueve.",
            row["cost_centre"],
        )
        for row in due
    ]


def _idle_sites(payload):
    """Los CC con operación sin permiso vigente, sin solicitud y sin permiso por iniciar."""
    return [
        row["code"]
        for row in payload.get("cost_centres") or []
        if not row.get("permits_in_force")
        and not row.get("permits_awaiting")
        and not row.get("permits_not_started")
    ]


def _still_idle(payload, previous):
    """R2, sólo con el informe anterior. «Segundo» es el mínimo: si aquél ya lo decía, se cuenta."""
    if not previous:
        return []
    before = set(_idle_sites(previous))
    streaks = {
        row.get("cost_centre"): row.get("streak", 2)
        for row in previous.get("recommendations") or []
        if row.get("rule") == "R2"
    }
    out = []
    for code in _idle_sites(payload):
        if code not in before:
            continue
        streak = streaks[code] + 1 if code in streaks else 2
        word = (
            "por segundo informe consecutivo"
            if streak == 2
            else f"por {streak} informes consecutivos"
        )
        out.append(
            _item(
                "R2",
                f"{code} sigue sin permiso ni solicitud {word}.",
                code,
                streak=streak,
            )
        )
    return out


def _single_operator(payload):
    """R3: con la definición de la sección 3 (la unión de operadores del CC es una persona)."""
    dependent = (payload.get("concentration") or {}).get(
        "cost_centres_on_one_person_operating"
    ) or []
    out = []
    for code in dependent:
        folios = sorted(
            row["folio"]
            for row in payload.get("permits") or []
            if row.get("in_force")
            and row.get("cost_centre") == code
            and len(row.get("operators") or []) == 1
        )
        if folios:
            out.append(
                _item(
                    "R3",
                    f"{code} depende de un único operador designado en {_join(folios)}.",
                    code,
                )
            )
    return out


def _fleet_rows(payload):
    return sorted(
        (payload.get("fleet_status") or {}).get("rows") or [],
        key=lambda row: (row.get("cost_centre") or "", row.get("registration") or ""),
    )


def _unnamed_drones(payload):
    """R4: sólo en CC con operación; un dron ya nombrado en un trámite no se repite."""
    operating = {row["code"] for row in payload.get("cost_centres") or []}
    return [
        _item(
            "R4",
            f"Incluir {row['registration']} en el próximo permiso de {row['cost_centre']}.",
            row["cost_centre"],
        )
        for row in _fleet_rows(payload)
        if not row.get("reasons")
        and row.get("permit") is None
        and row.get("cost_centre") in operating
    ]


def _insurance(payload):
    out = []
    for row in _fleet_rows(payload):
        code = row.get("cost_centre")
        where = f" ({code})" if code else ""
        for reason in row.get("reasons") or []:
            if reason.get("code") == "insurance_expired":
                since = fmt_date(reason.get("since"))
                text = f"Regularizar el seguro JAC de {row['registration']}{where}: vencido"
                text += f" desde el {since}." if since else "."
            elif reason.get("code") == "insurance_missing":
                text = (
                    f"Cargar en AeroControl la fecha del seguro JAC de "
                    f"{row['registration']}{where}."
                )
            else:
                continue
            out.append(_item("R5", text, code))
    return out


def _incidents(payload):
    out = []
    for row in (payload.get("incident_log") or {}).get("rows") or []:
        report = (row.get("deadlines") or {}).get("report_24h") or {}
        pending = []
        if report.get("on_time") is False:
            pending.append("informe escrito fuera del plazo interno")
        elif report and report.get("on_time") is None:
            pending.append("sin informe escrito registrado")
        if row.get("injuries") is None:
            pending.append("sin dato de lesiones")
        if row.get("property_damage") is None:
            pending.append("sin dato de daños")
        if not row.get("reported_to_dgac_at"):
            pending.append("sin registro de reporte a la DGAC")
        if not pending:
            continue
        code = row.get("cost_centre")
        where = f" ({code})" if code else ""
        out.append(
            _item(
                "R6",
                f"Revisar el incidente del {fmt_date(row.get('detected_on'))}{where}: "
                f"{_join(pending)}.",
                code,
            )
        )
    return out


def _missing(missing_fields):
    n = len(missing_fields or [])
    if not n:
        return []
    word = "indicador" if n == 1 else "indicadores"
    return [_item("R7", f"Cargar en AeroControl: {n} {word} sin dato al corte.")]


def _linked_without_operation(payload):
    operating = {row["code"] for row in payload.get("cost_centres") or []}
    out = []
    for code, count in sorted((payload.get("linked_drones") or {}).items()):
        if code in operating or not count:
            continue
        drones = "dron vinculado" if count == 1 else "drones vinculados"
        out.append(
            _item(
                "R8",
                f"{code} tiene {count} {drones} y no registra operación RPA.",
                code,
            )
        )
    return out


def recommendations(payload, previous=None, missing_fields=()):
    """Las recomendaciones en orden de regla. `previous` es el payload del informe anterior."""
    return [
        *_renewals(payload),
        *_still_idle(payload, previous),
        *_single_operator(payload),
        *_unnamed_drones(payload),
        *_insurance(payload),
        *_incidents(payload),
        *_missing(missing_fields),
        *_linked_without_operation(payload),
    ]


def _action_key(row):
    return (row["kind"], row.get("registration") or row.get("cost_centre"))


def commitments(payload, previous, against=None):
    """Las acciones del informe anterior: «persiste» si la misma sigue en este, o «ya no figura».

    `None` sin informe anterior o si aquél no trae la lista (es de un diseño previo al 3).
    """
    before = action_rows(previous) if previous else []
    if not before:
        return None
    now = {_action_key(row) for row in action_rows(payload)}
    return {
        "against": against or ((previous.get("meta") or {}).get("period")),
        "rows": [
            {
                "registration": row.get("registration"),
                "cost_centre": row.get("cost_centre"),
                "issue": row["issue"],
                "state": "persiste" if _action_key(row) in now else "ya no figura",
            }
            for row in before
        ],
    }
