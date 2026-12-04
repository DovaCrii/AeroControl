"""LV-464: lo que las hojas del informe v2 dibujan de la flota al corte y los incidentes.

**Sólo traduce el payload congelado a algo dibujable**; no consulta la base. Las
llaves que lee las escribe `fleet.py` (LV-463): `fleet_status`, `incident_log`,
`kpis.aircraft_*`, `kpis.incidents_with_*` y las columnas `fleet_*` de las faenas.
Un payload anterior no las trae, y entonces todo acá devuelve «nada que dibujar»: los
informes congelados se dibujan idénticos.

El texto sale **en español fijo y sin `{% translate %}`**, igual que el resto del
documento: es el papel que se firma. Las personas no se nombran (D7): el piloto sólo
lleva su estado de inscripción.

Tres entregas:

- `fleet_blocks(payload)`: la lista plana de bloques de la sección 5 (una faena con sus
  pastillas, un equipo no operativo, una tarjeta de incidente, la lista de «registrados
  tarde»). `views._tail_v2` la reparte en hojas con `pagination.fleet_sheets`.
- `fleet_summary(payload)`: las líneas y cifras que la hoja 2 suma al resumen, y el
  semáforo (`tone`).
- `drone_pill_parts(row)`: símbolo, palabra y tono de una pastilla de dron.
"""

import math
from datetime import date

#: Palabra de cada motivo en la pastilla y en la tabla de no operativos.
REASON_WORDS = {
    "no_permit": "sin permiso que lo cubra",
    "insurance_expired": "seguro vencido",
    "insurance_missing": "seguro sin fecha",
    "registration_missing": "sin certificado de inscripción",
    "level_overdue": "mantención vencida",
    "workshop": "en taller",
    "airframe_damaged": "fuera de servicio",
    "airframe_maintenance": "fuera de servicio",
    "airframe_retired": "fuera de servicio",
    "document_expired": "documento vencido",
    "no_site": "sin faena",
}
#: En la tabla 5.2 el estado de la aeronave dice **cuál** es: «fuera de servicio» a
#: secas no le sirve a quien tiene que resolverlo.
TABLE_WORDS = {
    **{code: word[0].upper() + word[1:] for code, word in REASON_WORDS.items()},
    "airframe_damaged": "Fuera de servicio: dañado",
    "airframe_maintenance": "Fuera de servicio: en mantención",
    "airframe_retired": "Fuera de servicio: de baja",
}

#: LV-470: la palabra de la pastilla de un dron NO operativo: el motivo, con el prefijo
#: «no operativo:» para que no se lea como un permiso que falta.
PILL_REASON_WORDS = {
    "insurance_expired": "seguro vencido",
    "insurance_missing": "seguro sin fecha",
    "workshop": "en servicio técnico",
    "airframe_damaged": "dañado",
    "airframe_maintenance": "fuera de servicio",
    "airframe_retired": "fuera de servicio",
}

SYMBOLS = {"critical": "✕", "warning": "▲", "nominal": "●", "info": "○"}

PENDING = "Pendiente"

#: Plazos en `ncs`: «registered» ya resuelto en `fleet.py`.
REGISTERED = "registered"
NOT_NAMED = "not_named"
NOT_REGISTERED = "not_registered"


def fmt_date(value):
    """`dd-mm-aaaa` desde la fecha ISO del payload, o `None`."""
    if isinstance(value, date):
        return value.strftime("%d-%m-%Y")
    try:
        return date.fromisoformat(value).strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return None


def _plural(count, one, many):
    return one if count == 1 else many


# -- La pastilla de un dron ------------------------------------------------------


def drone_pill_parts(row):
    """`{tone, symbol, word, extra, dagger, external}` de una fila de `fleet_status`.

    ● operativo; ✕ con el primer motivo (y «+N» si hay más); ○ prestado · no inscrito
    para el equipo externo de un incidente (no es un dron de la flota).
    """
    if row.get("external"):
        return {
            "tone": "info",
            "symbol": SYMBOLS["info"],
            "word": "prestado · no inscrito",
            "extra": 0,
            "dagger": False,
            "external": True,
        }
    reasons = row.get("reasons") or []
    if not reasons:
        # LV-470: el estado FINAL del dron. «Puede operar» = operativo Y nombrado en un
        # permiso vigente de su faena; lo demás es operativo sin permiso que lo nombre.
        if row.get("permit") == "in_force":
            tone, word = "nominal", "puede operar"
        else:
            tone = "warning"
            word = "operativo, sin permiso vigente que lo nombre" + (
                " (en trámite)" if row.get("permit") == "pending" else ""
            )
        return {
            "tone": tone,
            "symbol": SYMBOLS[tone],
            "word": word,
            "extra": 0,
            "dagger": False,
            "external": False,
        }
    first = reasons[0]
    return {
        "tone": "critical",
        "symbol": SYMBOLS["critical"],
        "word": "no operativo: "
        + PILL_REASON_WORDS.get(
            first.get("code"),
            # Un payload emitido antes de LV-468 puede traer motivos que ya no cuentan.
            REASON_WORDS.get(first.get("code"), "fuera de servicio"),
        ),
        "extra": len(reasons) - 1,
        "dagger": any(r.get("as_of") == "built_on" for r in reasons),
        "external": False,
    }


# -- Sección 6: los bloques -------------------------------------------------------


def _rows(payload):
    return list((payload.get("fleet_status") or {}).get("rows") or [])


def _log(payload):
    return payload.get("incident_log") or {}


def has_fleet_section(payload):
    """¿Hay hoja de flota e incidentes? Sólo si hay algún equipo fuera de servicio o
    algún incidente (del período o registrado tarde) y el payload es de los nuevos.
    Sin nada que decir no hay hoja: el resumen dice «todos operativos, sin incidentes»."""
    log = _log(payload)
    return bool(
        any(row.get("reasons") for row in _rows(payload))
        or log.get("rows")
        or log.get("late")
    )


def _names(payload):
    names = {}
    for row in (payload.get("cost_centres") or []) + (
        payload.get("outside_centres") or []
    ):
        names[row.get("code")] = row.get("name") or ""
    return names


def _centre_units(payload):
    """Una unidad por faena con flota (más «Sin faena»), las que tienen algún dron
    fuera primero, y dentro de cada una los no operativos primero."""
    names = _names(payload)
    by_code = {}
    for row in _rows(payload):
        by_code.setdefault(row.get("cost_centre"), []).append(row)
    externals = {}
    for incident in _log(payload).get("rows") or []:
        if (
            incident.get("aircraft_external")
            and incident.get("aircraft") == NOT_REGISTERED
            and incident.get("cost_centre") in by_code
        ):
            externals.setdefault(incident["cost_centre"], []).append(
                {"registration": None, "external": True}
            )
    units = []
    for code, rows in by_code.items():
        rows = sorted(rows, key=lambda r: (_drone_rank(r), r.get("registration") or ""))
        pills = rows + externals.get(code, [])
        total = len(rows)
        operational = sum(1 for r in rows if not r.get("reasons"))
        can_operate = sum(1 for r in rows if can_operate_row(r))
        units.append(
            {
                "kind": "cc",
                "code": code,
                "name": names.get(code, ""),
                "total": total,
                "operational": operational,
                "can_operate": can_operate,
                "grounded": total - operational,
                "pills": pills,
            }
        )
    # LV-470: primero las faenas con drones que NO pueden operar.
    units.sort(
        key=lambda u: (
            u["can_operate"] == u["total"],
            u["code"] is None,
            u["code"] or "",
        )
    )
    return units


def can_operate_row(row):
    """LV-470: «puede operar» = operativo (sin motivos) Y nombrado en un permiso vigente.
    La única definición: la 3, la 5.1 y el resumen cuentan con esta."""
    return not row.get("reasons") and row.get("permit") == "in_force"


def _drone_rank(row):
    """0 no operativo, 1 operativo sin permiso vigente que lo nombre, 2 puede operar."""
    if row.get("reasons"):
        return 0
    return 2 if can_operate_row(row) else 1


def _grounded_blocks(payload):
    """Una fila por equipo no operativo, ordenadas por faena (el sin faena al final)."""
    out = []
    for row in _rows(payload):
        reasons = row.get("reasons") or []
        if not reasons:
            continue
        out.append(
            {
                "kind": "grounded",
                "registration": row.get("registration"),
                "cost_centre": row.get("cost_centre"),
                "reasons": [
                    {
                        "word": TABLE_WORDS.get(r.get("code"), "No operativo"),
                        "since": fmt_date(r.get("since")),
                        "dagger": r.get("as_of") == "built_on",
                    }
                    for r in reasons
                ],
            }
        )
    out.sort(
        key=lambda b: (
            b["cost_centre"] is None,
            b["cost_centre"] or "",
            b["registration"] or "",
        )
    )
    return out


def _damage_words(value, yes, no):
    if value is None:
        return PENDING
    return yes if value else no


def _item(text, tone=None, *, mono=None, pending=False, symbol=None):
    return {
        "symbol": symbol if symbol is not None else SYMBOLS.get(tone, ""),
        "tone": tone,
        "text": text,
        "mono": mono,
        "pending": pending,
    }


def _pending_item():
    return _item(PENDING, pending=True)


def incident_kind(row):
    """«Tipo»: por lo que declara de lesiones y daños (no la clasificación del Anexo H,
    que sigue «Por confirmar»)."""
    injuries, damage = row.get("injuries"), row.get("property_damage")
    if injuries is None or damage is None:
        return None
    if injuries and damage:
        return "Con lesiones y daño a la propiedad"
    if injuries:
        return "Con lesiones, sin daño a la propiedad"
    if damage:
        return "Daño a la propiedad, sin lesiones"
    return "Sin lesiones ni daño a la propiedad"


def _equipment_item(row):
    state = row.get("aircraft")
    if state is None:
        return _pending_item()
    registration = row.get("aircraft_registration")
    if registration:
        who = {"mono": registration}
        subject = ""
    else:
        who = {}
        subject = row.get("aircraft_external") or "Equipo externo"
    if state == NOT_REGISTERED:
        text = (
            f"{subject} — NO INSCRITO en la flota"
            if subject
            else "NO INSCRITO en la flota al día del hecho"
        )
        return _item(text, "critical", **who)
    if state == NOT_NAMED:
        return _item("No nombrado en el permiso vigente", "warning", **who)
    return _item("Inscrito", "nominal", **who)


def _pilot_item(row):
    state = row.get("pilot")
    if state is None:
        return _pending_item()
    if state == NOT_REGISTERED:
        return _item("NO INSCRITO en el padrón", "critical")
    if state == NOT_NAMED:
        return _item("No nombrado en el permiso vigente", "warning")
    return _item("Inscrito", "nominal")


#: LV-471: el Manual (Anexo E §H) pide aviso inmediato al Jefe de Seguridad de Vuelo, sin
#: plazo en horas; la aplicación no guarda ese aviso, y el rótulo lo dice.
NOTICE_UNRECORDED = "sin registro en la aplicación"


def _deadline_items(row):
    deadlines = row.get("deadlines") or {}
    out = []
    notice = deadlines.get("notice_1h")
    out.append(
        (
            "Aviso inmediato",
            [
                _item(NOTICE_UNRECORDED, pending=True)
                if notice is None
                else _item(str(notice))
            ],
        )
    )
    report = deadlines.get("report_24h") or {}
    done, due, on_time = (
        fmt_date(report.get("done_on")),
        fmt_date(report.get("due")),
        report.get("on_time"),
    )
    if done is None:
        item = _item(f"{PENDING}" + (f" (vence {due})" if due else ""), pending=True)
    elif on_time:
        item = _item(f"{done} en plazo", "nominal", symbol="✓")
    else:
        item = _item(f"{done} fuera del plazo interno", "warning", symbol="✕")
    out.append(("Informe escrito (plazo interno 24 h)", [item]))
    analysis = fmt_date((deadlines.get("analysis_5d") or {}).get("due"))
    out.append(
        (
            "Análisis (plazo interno 5 días)",
            [_item(f"vence {analysis}") if analysis else _pending_item()],
        )
    )
    dgac = fmt_date(row.get("reported_to_dgac_at"))
    out.append(("DGAC", [_item(dgac) if dgac else _pending_item()]))
    return out


STATUS_WORDS = {"open": "Abierto", "closed": "Cerrado"}


def incident_card(row):
    """La tarjeta de un incidente: encabezado y filas `(rótulo, [ítems])`."""
    injuries, damage = row.get("injuries"), row.get("property_damage")
    kind = incident_kind(row)
    where = row.get("location")
    rows = [
        ("Tipo", [_item(kind) if kind else _pending_item()]),
        ("Lugar", [_item(where) if where else _pending_item()]),
        (
            "Daños",
            [
                _pending_item()
                if damage is None
                else _item(
                    "Sí, daño a la propiedad" if damage else "Sin daño a la propiedad",
                    "warning" if damage else None,
                )
            ],
        ),
        (
            "Lesiones",
            [
                _pending_item()
                if injuries is None
                else _item(
                    "Sí, con lesiones" if injuries else "Sin lesiones",
                    "critical" if injuries else None,
                )
            ],
        ),
        ("Equipo", [_equipment_item(row)]),
        ("Piloto", [_pilot_item(row)]),
        (
            "Descripción",
            [_item(row["title"]) if row.get("title") else _pending_item()],
        ),
    ]
    return {
        "kind": "incident",
        "date": fmt_date(row.get("detected_on")),
        "time": row.get("occurred_time"),
        "cost_centre": row.get("cost_centre"),
        "status": STATUS_WORDS.get(row.get("status"), ""),
        "rows": rows,
        "deadlines": _deadline_items(row),
    }


def late_block(payload):
    late = _log(payload).get("late") or []
    if not late:
        return None
    return {
        "kind": "late",
        "rows": [
            {
                "detected_on": fmt_date(item.get("detected_on")),
                "loaded_on": fmt_date(item.get("loaded_on")),
                "cost_centre": item.get("cost_centre"),
                "status": STATUS_WORDS.get(item.get("status"), ""),
                "title": item.get("title") or "",
            }
            for item in late
        ],
    }


def fleet_section_number(payload):
    """LV-467: 6 cuando el payload trae la sección 5 del Manual, 5 cuando no.

    Los informes congelados con `manual` siguen siendo «sección 6» exactamente como se
    emitieron; los armados con el interruptor apagado no dejan un hueco 4 → 6.
    """
    return 6 if payload.get("manual") else 5


def fleet_blocks(payload):
    """La lista plana de la sección 6 (5 sin Manual), vacía si no hay hoja.

    Cada bloque lleva `head` (abre su subsección: lleva el título 6.x) y los de la
    tabla de no operativos, `note` en el último si algún motivo lleva «†».
    """
    if not has_fleet_section(payload):
        return []
    blocks = []
    units = _centre_units(payload)
    grounded = _grounded_blocks(payload)
    cards = [incident_card(r) for r in _log(payload).get("rows") or []]
    late = late_block(payload)
    # Con flota al corte, 6.2 y 6.3 se dibujan siempre que haya hoja: «todos operativos»
    # y «sin incidentes» son afirmaciones, y la numeración no queda con huecos.
    if units and not grounded:
        grounded = [
            {
                "kind": "none_grounded",
                "text": "Todos los drones de la flota operativos al corte.",
            }
        ]
    if not cards:
        cards = [{"kind": "none_incident", "text": "Sin incidentes en el período."}]
    for group in (units, grounded, cards, [late] if late else []):
        for index, block in enumerate(group):
            block["head"] = index == 0
        blocks.extend(group)
    if units:
        units[-1]["note"] = True  # la leyenda de las pastillas cierra 6.1
    if any(r["dagger"] for b in grounded for r in b.get("reasons", ())):
        grounded[-1]["note"] = True
    return blocks


# -- Hoja 2: el resumen ------------------------------------------------------------


def _value(payload, key):
    node = (payload.get("kpis") or {}).get(key)
    return node.get("value") if isinstance(node, dict) else None


def _incident_line(log_rows, open_count):
    """`(tone, texto)` de la línea de incidentes del resumen."""
    count = len(log_rows)
    critical = any(
        row.get("injuries")
        or row.get("aircraft") == NOT_REGISTERED
        or row.get("pilot") == NOT_REGISTERED
        for row in log_rows
    )
    tone = "critical" if critical else "warning"
    if count == 1:
        row = log_rows[0]
        injuries, damage = row.get("injuries"), row.get("property_damage")
        facts = [
            "daño pendiente"
            if damage is None
            else ("daño a la propiedad" if damage else "sin daño a la propiedad"),
            "lesiones pendientes"
            if injuries is None
            else ("con lesiones" if injuries else "sin lesiones"),
        ]
        who = []
        equipment, pilot = (
            row.get("aircraft") == NOT_REGISTERED,
            row.get("pilot") == NOT_REGISTERED,
        )
        if equipment and pilot:
            who.append("equipo y piloto no inscritos")
        elif equipment:
            who.append("equipo no inscrito")
        elif pilot:
            who.append("piloto no inscrito")
        if row.get("aircraft") == NOT_NAMED:
            who.append("equipo no nombrado en el permiso")
        if row.get("pilot") == NOT_NAMED:
            who.append("piloto no nombrado en el permiso")
        where = row.get("cost_centre")
        head = f"{fmt_date(row.get('detected_on'))}" + (f", {where}" if where else "")
        text = f"1 incidente en el período ({head}): {', '.join(facts)}"
        if who:
            text += "; " + "; ".join(who)
        text += ". " + (
            "Abierto al corte."
            if row.get("status") != "closed"
            else "Cerrado al corte."
        )
        return tone, text
    unregistered = sum(
        1
        for row in log_rows
        if row.get("aircraft") == NOT_REGISTERED or row.get("pilot") == NOT_REGISTERED
    )
    text = f"{count} incidentes en el período"
    if unregistered:
        text += f", {unregistered} con equipo o piloto no inscrito"
    text += (
        f"; {open_count} sin cerrar al corte."
        if open_count
        else "; todos cerrados al corte."
    )
    return tone, text


def fleet_summary(payload):
    """Lo que la hoja 2 suma, o `None` si el payload no trae las llaves nuevas.

    `tone` es el semáforo: ✕ (critical) con lesiones, equipo o piloto no inscritos o
    algún dron que no puede operar; ▲ (warning) con incidentes sin nada de lo anterior;
    ● (nominal) sin ninguno.
    """
    kpis = payload.get("kpis") or {}
    if "aircraft_not_operational" not in kpis:
        return None
    total = _value(payload, "aircraft_total")
    not_operational = _value(payload, "aircraft_not_operational")
    without_permit = _value(payload, "aircraft_without_permit")
    can_operate = sum(1 for row in _rows(payload) if can_operate_row(row))
    grounded_rows = [row for row in _rows(payload) if row.get("reasons")]
    lines = [
        {
            "registration": row.get("registration"),
            "cost_centre": row.get("cost_centre") or "sin faena",
            "word": REASON_WORDS.get((row["reasons"][0]).get("code"), "no operativo"),
        }
        for row in sorted(
            grounded_rows,
            key=lambda r: (
                r.get("cost_centre") is None,
                r.get("cost_centre") or "",
                r.get("registration") or "",
            ),
        )
    ]
    incident = None
    incident_tone = None
    log_rows = _log(payload).get("rows") if "incident_log" in payload else None
    if log_rows:
        open_count = sum(1 for row in log_rows if row.get("status") != "closed")
        incident_tone, text = _incident_line(log_rows, open_count)
        incident = {
            "tone": incident_tone,
            "symbol": SYMBOLS[incident_tone],
            "text": text,
        }
    drones_down = bool(not_operational)
    if drones_down or incident_tone == "critical":
        tone = "critical"
    elif incident_tone:
        tone = "warning"
    else:
        tone = "nominal"
    return {
        "total": total,
        "not_operational": not_operational,
        "without_permit": without_permit,
        "operational": (
            total - not_operational
            if total is not None and not_operational is not None
            else None
        ),
        # LV-470: «pueden operar» K = operativos con permiso vigente que los nombra;
        # `operational_no_permit` P = operativos que no. N = K + P + no operativos.
        "can_operate": can_operate,
        "operational_no_permit": (
            total - not_operational - can_operate
            if total is not None and not_operational is not None
            else None
        ),
        "grounded_shown": lines[:2],
        "grounded_more": max(len(lines) - 2, 0),
        "incident": incident,
        "all_clear": bool(
            total
            and not drones_down
            and incident is None
            and not _value(payload, "incidents")
        ),
        "tone": tone,
        "tone_symbol": SYMBOLS[tone],
    }


def estimate_lines(chars, per_line):
    return max(1, math.ceil(chars / per_line))
