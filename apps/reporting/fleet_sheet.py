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
import re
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


def _equipment_item(row, show_external=True):
    state = row.get("aircraft")
    if state is None:
        return _pending_item()
    registration = row.get("aircraft_registration")
    if registration:
        who = {"mono": registration}
        subject = ""
    else:
        who = {}
        # LV-477 (5): el texto libre del campo puede traer el dueño o una persona; la
        # tarjeta del diseño 3 no lo imprime (el informe no nombra personas), sólo que es
        # externo. El diseño 2 se dibuja como se emitió (`show_external=True`).
        subject = (row.get("aircraft_external") if show_external else None) or (
            "Equipo externo"
        )
    if state == NOT_REGISTERED and row.get("aircraft_why") == "insurance":
        # LV-477 (7e): estaba en la flota; lo que faltaba era el seguro.
        return _item("Seguro vencido al día del hecho", "critical", **who)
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


def incident_card(row, show_external=True):
    """La tarjeta de un incidente: encabezado y filas `(rótulo, [ítems])`.

    `show_external=False` (diseño 3, LV-477) no imprime el texto libre del equipo externo."""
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
        ("Equipo", [_equipment_item(row, show_external)]),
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


def _layout(payload):
    return ((payload or {}).get("meta") or {}).get("layout") or 1


def annex_structure(payload):
    """LV-478: ¿el informe usa la estructura con el plan como Anexo B (y las secciones
    renumeradas)? Sólo el diseño 3 **y** sólo desde `settings.REPORT_PLAN_ANNEX_FROM`.

    ⚠️ Un informe de diseño 3 de un período anterior (noviembre de 2026, ya emitido) se dibuja
    **exactamente como se emitió**: el plan como sección 4 en su sitio. Un payload sin período
    declarado tampoco se juzga: queda con la estructura de siempre.
    """
    from django.conf import settings

    if _layout(payload) < 3:
        return False
    period = ((payload or {}).get("meta") or {}).get("period")
    since = getattr(settings, "REPORT_PLAN_ANNEX_FROM", "")
    return bool(period and since and str(period) >= str(since))


def manual_section_number(payload):
    """LV-478: el número de la sección del Manual (Act. 19): 5, y **4** con la estructura del
    Anexo B, donde el plan de normalización ya no es la sección 4."""
    return 4 if annex_structure(payload) else 5


def fleet_section_number(payload):
    """LV-467: 6 cuando el payload trae la sección 5 del Manual, 5 cuando no.

    Los informes congelados con `manual` siguen siendo «sección 6» exactamente como se
    emitieron; los armados con el interruptor apagado no dejan un hueco 4 → 6.

    LV-478: en el diseño 3 el plan salió de las secciones (es el Anexo B), así que los
    incidentes son la 5 con el Manual y la **4** sin él.
    """
    if annex_structure(payload):
        return 5 if payload.get("manual") else 4
    return 6 if payload.get("manual") else 5


def plan_annex_printed(payload):
    """LV-478: ¿el informe imprime el «Anexo B · Plan de normalización»?

    Con la estructura nueva (`annex_structure`) y sólo hasta `settings.REPORT_PLAN_ANNEX_UNTIL`
    (último período AAAA-MM que lo trae; ver su comentario). Se decide por el **período del
    payload** y no por la fecha de hoy. Antes de la estructura nueva el plan es la sección 4 y
    no un anexo: acá devuelve `False`.
    """
    from django.conf import settings

    if not annex_structure(payload):
        return False
    period = payload["meta"]["period"]
    until = getattr(settings, "REPORT_PLAN_ANNEX_UNTIL", "")
    return not (until and str(period) > str(until))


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


def clip_text(text, limit):
    """`text` recortado a `limit` caracteres **con** la elipsis, sin cortar palabras.

    Espacios colapsados; si cabe, se devuelve igual. Si no, se corta en el último espacio
    que deja sitio a «…» (una palabra más larga que el límite se corta a la fuerza, que es
    mejor que devolver sólo la elipsis) y se quitan los signos que quedaron colgando.
    """
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    if text[limit - 1] != " " and " " in head:
        head = head[: head.rindex(" ")]
    return head.rstrip(" ,;:.-—") + "…"


#: LV-474: la nota de una faena que el informe imprime (≤ 140), la línea breve bajo su
#: veredicto en la sección 2 (≤ 110) y lo que cabe en la acción de «Qué hay que resolver».
SITE_NOTE_MAX = 140
SITE_NOTE_LINE_MAX = 110
SITE_NOTE_ACTION_MAX = 100
_NOTE_PREFIX = re.compile(r"^\s*Registro del \d{1,2}-\d{1,2}-\d{4}\s*:\s*", re.I)


def site_note(text):
    """La nota de la faena (`CostCenter.notes`) lista para imprimir: UNA línea, sin el
    prefijo «Registro del dd-mm-aaaa:» y recortada a `SITE_NOTE_MAX` sin cortar palabras.
    Vacía si no hay nada que decir (el builder no escribe la llave)."""
    one_line = " ".join(str(text or "").split())
    return clip_text(_NOTE_PREFIX.sub("", one_line), SITE_NOTE_MAX)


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


# -- LV-472 (diseño 3): «Habilitación por Centro de Costo» ------------------------------
#
# Dos funciones puras, sin consultas, sobre un payload de `meta.layout >= 3`. Un payload
# anterior (o sin flota) devuelve `[]`: los informes congelados no se dibujan con esto.
#
# Las definiciones (se imprimen UNA vez en la hoja):
#
# - dron operativo: sin motivos de `REPORT_GROUNDING_CODES` (seguro, servicio técnico, daño);
# - dron que puede operar: operativo Y nombrado en un permiso VIGENTE de su faena;
# - faena habilitada: al menos un permiso vigente; «habilitada hasta» = el vencimiento más
#   tardío de sus permisos vigentes; «1.º vence» = el más temprano (urgencia de renovar);
# - faena que puede volar hoy: habilitada Y con al menos un dron que puede operar.

LAYOUT_DESIGN = 3

ROLE_CONTRACT = "Administrador de contrato"
ROLE_MAINTENANCE = "Mantenimiento RPA"

#: Días de la mini barra y de las palabras «renovar ya» / «por vencer» (los umbrales de
#: banda del resto del informe: `compliance.kpis.PERMIT_CRITICAL_DAYS` y `..._WARNING_DAYS`).
RENEW_NOW_DAYS = 30
SOON_DAYS = 60

#: veredicto -> (símbolo, palabra). El detalle («2 de 3 drones», «sin permiso») va aparte.
VERDICTS = {
    "operates": (SYMBOLS["nominal"], "Opera"),
    "partial": (SYMBOLS["warning"], "Opera"),
    "blocked": (SYMBOLS["critical"], "No opera"),
    "no_drones": (SYMBOLS["critical"], "No opera"),
    "no_permit": (SYMBOLS["critical"], "No opera"),
}
#: Un permiso en trámite no habilita, pero no es lo mismo que no haber pedido nada.
AWAITING_SYMBOL = SYMBOLS["info"]

#: Por cada motivo de «no operativo»: lo que pasa en la lista de acciones, qué hay que
#: hacer y quién responde (un ROL, nunca una persona: regla D7).
ACTION_BY_REASON = {
    "insurance_expired": ("Seguro JAC vencido", "Renovar póliza JAC", ROLE_CONTRACT),
    "insurance_missing": ("Seguro JAC sin fecha", "Renovar póliza JAC", ROLE_CONTRACT),
    "workshop": (
        "En servicio técnico",
        "Terminar el servicio técnico",
        ROLE_MAINTENANCE,
    ),
    "airframe_damaged": ("Dañado", "Reparar o dar de baja", ROLE_MAINTENANCE),
    "airframe_maintenance": (
        "Fuera de servicio: en mantención",
        "Cerrar la mantención",
        ROLE_MAINTENANCE,
    ),
    "airframe_retired": (
        "Fuera de servicio: de baja",
        "Confirmar la baja o reponerlo",
        ROLE_MAINTENANCE,
    ),
}
ACTION_FALLBACK = ("No operativo", "Revisar el estado del equipo", ROLE_MAINTENANCE)


def has_layout3(payload):
    """¿Es un payload del diseño 3 con flota? Si no, no hay nada que dibujar con esto."""
    meta = payload.get("meta") or {}
    return (meta.get("layout") or 1) >= LAYOUT_DESIGN and "fleet_status" in payload


def _cutoff(payload):
    try:
        return date.fromisoformat((payload.get("meta") or {}).get("cutoff"))
    except (TypeError, ValueError):
        return None


def _days_until(iso, cutoff):
    try:
        return (date.fromisoformat(iso) - cutoff).days
    except (TypeError, ValueError):
        return None


def urgency_of(days):
    """`renew_now` (≤ 30 d, o vencido), `soon` (≤ 60 d), `ok`; `None` sin días."""
    if days is None:
        return None
    if days <= RENEW_NOW_DAYS:
        return "renew_now"
    return "soon" if days <= SOON_DAYS else "ok"


def can_fly_verdict(drones_total, can_operate, permits_in_force):
    """El veredicto de una faena: `operates`, `partial`, `blocked`, `no_drones`, `no_permit`."""
    if not permits_in_force:
        return "no_permit"
    if not drones_total:
        return "no_drones"
    if not can_operate:
        return "blocked"
    return "operates" if can_operate == drones_total else "partial"


def _drone_count_words(count, total):
    return f"{count} de {total} " + _plural(total, "dron", "drones")


def _folio_centres(payload):
    return {
        row.get("folio"): row.get("cost_centre")
        for row in payload.get("permits") or []
        if row.get("folio")
    }


def _drone_entry(row, folio_centre):
    """Una pastilla del diseño 3: `{registration, state, reason, extra, since, dagger,
    named_in, named_until, named_elsewhere_in}`.

    `state`: `can_operate` · `no_permit` (operativo, sin permiso vigente de su faena que
    lo nombre) · `grounded` (no operativo) · `external` (equipo prestado, no inscrito).
    """
    if row.get("external"):
        return {
            "registration": None,
            "state": "external",
            "reason": "prestado · no inscrito",
            "extra": 0,
            "since": None,
            "dagger": False,
            "named_in": [],
            "named_until": None,
            "named_elsewhere_in": [],
        }
    reasons = row.get("reasons") or []
    elsewhere = sorted(
        {
            folio_centre.get(folio)
            for folio in row.get("named_elsewhere") or []
            if folio_centre.get(folio)
        }
    )
    entry = {
        "registration": row.get("registration"),
        "extra": max(len(reasons) - 1, 0),
        "since": None,
        "dagger": False,
        "named_in": list(row.get("named_in") or []),
        "named_until": row.get("named_until"),
        "named_elsewhere_in": elsewhere,
    }
    if reasons:
        first = reasons[0]
        entry.update(
            state="grounded",
            reason=PILL_REASON_WORDS.get(
                first.get("code"),
                REASON_WORDS.get(first.get("code"), "fuera de servicio"),
            ),
            since=fmt_date(first.get("since")),
            dagger=any(r.get("as_of") == "built_on" for r in reasons),
        )
    elif can_operate_row(row):
        entry.update(state="can_operate", reason=None)
    else:
        entry.update(
            state="no_permit",
            reason="sin permiso vigente que lo nombre"
            + (" (en trámite)" if row.get("permit") == "pending" else ""),
        )
    return entry


_STATE_RANK = {"grounded": 0, "no_permit": 1, "can_operate": 2, "external": 3}


def _externals_by_centre(payload):
    found = {}
    for incident in _log(payload).get("rows") or []:
        if (
            incident.get("aircraft_external")
            and incident.get("aircraft") == NOT_REGISTERED
            and incident.get("cost_centre")
        ):
            found.setdefault(incident["cost_centre"], []).append(
                {"registration": None, "external": True}
            )
    return found


_SYMBOL_ORDER = {"✕": 0, "○": 1, "▲": 2, "●": 3}


def _natural(code):
    """Clave de orden natural: los números dentro del código se comparan como números."""
    return [
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in re.split(r"(\d+)", code or "")
    ]


def habilitation_rows(payload):
    """Una fila por faena con operación, primero las que no pueden volar hoy.

    `{code, name, verdict, symbol, word, detail, can_operate_count, drones_total,
    permits_in_force, permits_awaiting, enabled_until, days_left, first_expiry,
    first_days_left, urgency, first_urgency, multiple_permits, note, note_line, drones}`.

    - `verdict`/`symbol`/`word`/`detail`: ver `can_fly_verdict` y `VERDICTS`; una faena sin
      permiso pero con una solicitud en trámite lleva `○` y «permiso en trámite».
    - `enabled_until` (máximo) y `first_expiry` (mínimo) son fechas ISO o `None`;
      `days_left` y `first_days_left`, enteros al corte (negativos si ya pasó); `urgency`
      y `first_urgency` son `renew_now` / `soon` / `ok` / `None`.
    - `drones`: pastillas de `_drone_entry`, los no operativos primero; el equipo externo
      de un incidente (no cuenta en `drones_total`) va al final.

    El orden: las que no pueden volar, luego por habilitada-hasta (las sin fecha al final)
    y código. Vacía si el payload no es de diseño 3.
    """
    if not has_layout3(payload):
        return []
    cutoff = _cutoff(payload)
    folio_centre = _folio_centres(payload)
    by_code = {}
    for row in _rows(payload):
        by_code.setdefault(row.get("cost_centre"), []).append(row)
    externals = _externals_by_centre(payload)
    out = []
    for centre in payload.get("cost_centres") or []:
        code = centre.get("code")
        fleet = sorted(by_code.get(code, []), key=lambda r: r.get("registration") or "")
        drones = sorted(
            (_drone_entry(row, folio_centre) for row in fleet),
            key=lambda d: (_STATE_RANK[d["state"]], d["registration"] or ""),
        ) + [_drone_entry(ext, folio_centre) for ext in externals.get(code, [])]
        total = len(fleet)
        can_operate = sum(1 for row in fleet if can_operate_row(row))
        permits = centre.get("permits_in_force") or 0
        awaiting = centre.get("permits_awaiting") or 0
        verdict = can_fly_verdict(total, can_operate, permits)
        symbol, word = VERDICTS[verdict]
        if verdict == "no_permit":
            detail = "permiso en trámite" if awaiting else "sin permiso"
            if awaiting:
                symbol = AWAITING_SYMBOL
        elif verdict == "no_drones":
            detail = "sin drones"
        else:
            detail = _drone_count_words(can_operate, total)
        until = centre.get("enabled_until")
        first = centre.get("next_expiry")
        note = centre.get("note") or ""
        days_left = _days_until(until, cutoff) if cutoff and until else None
        first_days = _days_until(first, cutoff) if cutoff and first else None
        out.append(
            {
                "code": code,
                "name": centre.get("name") or "",
                "verdict": verdict,
                "symbol": symbol,
                "word": word,
                "detail": detail,
                "can_operate_count": can_operate,
                "drones_total": total,
                "permits_in_force": permits,
                "permits_awaiting": awaiting,
                "enabled_until": until,
                "days_left": days_left,
                "first_expiry": first,
                "first_days_left": first_days,
                "urgency": urgency_of(days_left),
                "first_urgency": urgency_of(first_days),
                "multiple_permits": permits > 1,
                # LV-474: la nota de la faena (ya normalizada por el builder).
                "note": note,
                "note_line": clip_text(note, SITE_NOTE_LINE_MAX),
                "drones": drones,
            }
        )
    # LV-474: el orden aprobado, el mismo en todo el informe: ✕, ○, ▲, ●; dentro de cada
    # grupo, por código en orden natural (CC-T2 antes de CC-T10).
    out.sort(key=lambda r: (_SYMBOL_ORDER.get(r["symbol"], 9), _natural(r["code"])))
    return out


def _action_for_reasons(reasons):
    """`(qué pasa, acción, rol)` de un dron con uno o más motivos, cada uno una sola vez."""
    issues, fixes, roles = [], [], []
    for reason in reasons:
        issue, fix, role = ACTION_BY_REASON.get(reason.get("code"), ACTION_FALLBACK)
        for bucket, value in ((issues, issue), (fixes, fix), (roles, role)):
            if value not in bucket:
                bucket.append(value)
    return " + ".join(issues), " · ".join(fixes), " / ".join(roles)


def action_rows(payload):
    """«Qué hay que resolver · responsable»: una fila por cosa que arreglar.

    `{kind, symbol, registration, cost_centre, issue, action, owner_role, since, dagger}`.
    Entran, **cada uno exactamente una vez** (invariante I15):

    - toda faena con operación sin permiso vigente (`kind="site_no_permit"`,
      `registration=None`);
    - todo dron con motivo de no operativo (`kind="grounded"`; con varios motivos, una
      sola fila que los junta) y
    - todo dron operativo sin permiso vigente de su faena que lo nombre
      (`kind="drone_no_permit"`; si otro permiso lo nombra, la causa dice «nombrado en el
      permiso de CC-X»).

    Orden: las faenas sin permiso, los no operativos y los operativos sin permiso, cada
    grupo en el orden de `habilitation_rows`. `owner_role` es un ROL, nunca un nombre;
    `since` es `dd-mm-aaaa` o `None` (Pendiente / no aplica). Vacía si el payload no es de
    diseño 3.
    """
    if not has_layout3(payload):
        return []
    sites = habilitation_rows(payload)
    position = {row["code"]: index for index, row in enumerate(sites)}
    folio_centre = _folio_centres(payload)
    permits_of = {}
    for row in payload.get("permits") or []:
        if row.get("in_force"):
            permits_of[row.get("cost_centre")] = (
                permits_of.get(row.get("cost_centre"), 0) + 1
            )

    def rank(row):
        return (
            position.get(row.get("cost_centre"), len(position)),
            row.get("registration") or "",
        )

    rows = []
    for site in sites:
        if site["verdict"] == "no_drones":
            # LV-477 (3): con permiso vigente y sin un solo dron la sección 2 dice «No
            # opera»; sin esta fila nadie sabía qué hacer con esa faena.
            rows.append(
                {
                    "kind": "site_no_drones",
                    "symbol": SYMBOLS["critical"],
                    "registration": None,
                    "cost_centre": site["code"],
                    "issue": "Permiso de vuelo vigente, sin drones asignados a la faena",
                    "action": "Asignar un equipo a la faena",
                    "owner_role": ROLE_CONTRACT,
                    "since": None,
                    "dagger": False,
                }
            )
            continue
        if site["permits_in_force"]:
            continue
        awaiting = site["permits_awaiting"]
        rows.append(
            {
                "kind": "site_no_permit",
                "symbol": AWAITING_SYMBOL if awaiting else SYMBOLS["critical"],
                "registration": None,
                "cost_centre": site["code"],
                "issue": "Sin permiso de vuelo vigente"
                + ("; solicitud en trámite ante la DGAC" if awaiting else ""),
                # LV-474: con la nota de la faena, el proceso en curso reemplaza a «Tramitar
                # permiso» (que contradiría lo que la propia faena dice que está haciendo).
                "action": "Seguimiento de la solicitud en SIGO"
                if awaiting
                else (
                    "En curso: " + clip_text(site["note"], SITE_NOTE_ACTION_MAX)
                    if site["note"]
                    else "Tramitar permiso"
                ),
                "owner_role": ROLE_CONTRACT,
                "since": None,
                "dagger": False,
            }
        )
    fleet = sorted(_rows(payload), key=rank)
    for row in fleet:
        reasons = row.get("reasons") or []
        if not reasons:
            continue
        issue, fix, role = _action_for_reasons(reasons)
        rows.append(
            {
                "kind": "grounded",
                "symbol": SYMBOLS["critical"],
                "registration": row.get("registration"),
                "cost_centre": row.get("cost_centre"),
                "issue": issue,
                "action": fix,
                "owner_role": role,
                "since": fmt_date(reasons[0].get("since")),
                "dagger": any(r.get("as_of") == "built_on" for r in reasons),
            }
        )
    for row in fleet:
        if row.get("reasons") or can_operate_row(row):
            continue
        code = row.get("cost_centre")
        elsewhere = sorted(
            {
                folio_centre.get(folio)
                for folio in row.get("named_elsewhere") or []
                if folio_centre.get(folio)
            }
        )
        issue = "Operativo, sin permiso vigente que lo nombre"
        if row.get("permit") == "pending":
            issue += " (en trámite)"
        if code is None:
            issue = "Operativo, sin faena asignada"
        if elsewhere:
            issue += "; nombrado en el permiso de " + ", ".join(elsewhere)
        if code is None:
            fix = "Asignarlo a una faena con permiso"
        elif not permits_of.get(code):
            fix = "Tramitar permiso"
        else:
            fix = "Nombrarlo en la renovación"
        rows.append(
            {
                "kind": "drone_no_permit",
                "symbol": SYMBOLS["warning"],
                "registration": row.get("registration"),
                "cost_centre": code,
                "issue": issue,
                "action": fix,
                "owner_role": ROLE_CONTRACT,
                "since": None,
                "dagger": False,
            }
        )
    return rows


# -- LV-473 (diseño 3): los bloques que las hojas dibujan --------------------------------
#
# Misma regla que arriba: puro, sin consultas, `[]` para un payload anterior. Lo que
# produce lo reparte `pagination.hab_sheets` y lo dibujan `templates/reporting/v3/`.

#: Matrículas, cifras «k de n» y veredictos: la plantilla los itera tal cual.
MATRIX_TONES = {"can_operate": "ok", "no_permit": "partial", "grounded": "no"}
MATRIX_SYMBOLS = {
    "can_operate": SYMBOLS["nominal"],
    "no_permit": SYMBOLS["warning"],
    "grounded": SYMBOLS["critical"],
}
NO_SITES_TEXT = "Ningún Centro de Costo con operación RPA registrada al corte."
NO_ACTIONS_TEXT = "Ningún dron ni faena necesita una acción al corte."
UNAVAILABLE_TEXT = "Este informe no trae el estado de la flota al corte."


def fmt_day_month(value, cutoff=None):
    """`dd-mm` desde la fecha ISO del payload, o `None`.

    LV-477 (7d): con el corte a la vista, una fecha de **otro año** lleva el año
    (`05-01-2027`); `dd-mm` a secas, un año después, se leería como del año del corte."""
    full = fmt_date(value)
    if not full:
        return None
    if cutoff is not None and full[-4:] != str(cutoff.year):
        return full
    return full[:5]


def short_folios(folios):
    """Los folios sin el prefijo común hasta el último guion (`JEJ-T-012` → `012`).

    El folio completo vive en el anexo; en la matriz sólo hace falta distinguir uno de
    otro. Si quitar el prefijo no deja nada, queda el folio entero."""
    if len(folios) < 2:
        return list(folios)
    prefix = ""
    common = "".join(
        char for char, *rest in zip(*folios) if all(other == char for other in rest)
    )
    cut = common.rfind("-") + 1
    if cut:
        prefix = common[:cut]
    return [folio[len(prefix) :] or folio for folio in folios]


def common_folio_prefix(folios):
    short = short_folios(folios)
    return folios[0][: len(folios[0]) - len(short[0])] if folios and short else ""


def matrix_blocks(payload):
    """«Faenas con más de un permiso»: dron × folio, sólo de faenas con ≥ 2 permisos.

    Un bloque por faena (en el orden de `habilitation_rows`): `{kind="matrix", code, name,
    count, prefix, permits: [{folio, short, until, days, urgency, operators_count}],
    drones: [{registration, state, symbol, cells, until}], operators}`. `cells[i]` es
    verdadero si el permiso `i` nombra al dron. **Sin nombres de personas**: sólo cuántos
    operadores nombra cada permiso.
    """
    if not has_layout3(payload):
        return []
    cutoff = _cutoff(payload)
    centres = {c.get("code"): c for c in payload.get("cost_centres") or []}
    out = []
    for site in habilitation_rows(payload):
        matrix = (centres.get(site["code"]) or {}).get("permit_matrix") or []
        if len(matrix) < 2:
            continue
        permits = sorted(
            matrix, key=lambda p: (p.get("valid_until") or "9999-12-31", p["folio"])
        )
        folios = [p["folio"] for p in permits]
        shorts = short_folios(folios)
        columns = []
        for permit, short in zip(permits, shorts):
            days = _days_until(permit.get("valid_until"), cutoff) if cutoff else None
            columns.append(
                {
                    "folio": permit["folio"],
                    "short": short,
                    "until": fmt_day_month(permit.get("valid_until"), cutoff),
                    "days": days,
                    "urgency": urgency_of(days),
                    "operators_count": permit.get("operators_count"),
                }
            )
        drones = [
            {
                "registration": d["registration"],
                "state": d["state"],
                "symbol": MATRIX_SYMBOLS[d["state"]],
                "tone": MATRIX_TONES[d["state"]],
                "cells": [
                    d["registration"] in (p.get("aircraft") or []) for p in permits
                ],
                "until": fmt_day_month(d["named_until"], cutoff),
            }
            for d in site["drones"]
            if d["state"] != "external"
        ]
        out.append(
            {
                "kind": "matrix",
                "code": site["code"],
                "name": site["name"],
                "count": len(permits),
                "prefix": common_folio_prefix(folios),
                "permits": columns,
                "drones": drones,
            }
        )
    return out


def habilitation_blocks(payload):
    """La lista plana de la sección 2 del diseño 3, que `pagination.hab_sheets` reparte.

    Tres tipos de bloque, en este orden: `site` (una fila de `habilitation_rows`),
    `action` (una de `action_rows`; `type` conserva su `kind`) y `matrix`. Sin faenas o sin
    nada que resolver, un bloque `none_site` / `none_action` lo dice (la sección afirma, no
    calla). `head` marca el primero de cada tipo: abre su subsección. Un payload sin flota
    devuelve un solo bloque `unavailable`.
    """
    if not has_layout3(payload):
        return [{"kind": "unavailable", "text": UNAVAILABLE_TEXT, "head": True}]
    sites = habilitation_rows(payload)
    actions = action_rows(payload)
    blocks = [{"kind": "site", **row} for row in sites] or [
        {"kind": "none_site", "text": NO_SITES_TEXT}
    ]
    blocks += [{**row, "type": row["kind"], "kind": "action"} for row in actions] or [
        {"kind": "none_action", "text": NO_ACTIONS_TEXT}
    ]
    blocks += matrix_blocks(payload)
    seen = set()
    for block in blocks:
        group = "site" if block["kind"] in ("site", "none_site") else block["kind"]
        group = "action" if group == "none_action" else group
        block["head"] = group not in seen
        seen.add(group)
    return blocks


def habilitation_info(payload):
    """Lo que la plantilla de la sección 2 necesita saber de **todo** el informe: cuántas
    faenas hay y si algún estado lleva «†» (no guarda historial)."""
    sites = habilitation_rows(payload)
    actions = action_rows(payload)
    daggers = any(a["dagger"] for a in actions) or any(
        d["dagger"] for s in sites for d in s["drones"]
    )
    return {"sites": len(sites), "dagger": daggers}


def incident_blocks(payload):
    """La sección de incidentes del diseño 3: las tarjetas y la lista de «registrados
    tarde». Los equipos no operativos ya no van acá (están en la sección 2). Sin
    incidentes ni tardíos no hay hoja: el resumen lo dice."""
    if not has_layout3(payload):
        return []
    cards = [
        incident_card(row, show_external=False)
        for row in _log(payload).get("rows") or []
    ]
    late = late_block(payload)
    blocks = []
    for group in (cards, [late] if late else []):
        for index, block in enumerate(group):
            block["head"] = index == 0
        blocks.extend(group)
    return blocks


MAX_SUMMARY_SITES = 3


def _site_cause(site):
    if site["verdict"] == "no_permit":
        if site["permits_awaiting"]:
            return "sin permiso de vuelo vigente; solicitud en trámite ante la DGAC"
        return "sin permiso de vuelo vigente"
    if site["verdict"] == "no_drones":
        return "tiene permiso, pero ningún dron asignado"
    causes = []
    for drone in site["drones"]:
        if drone["state"] == "grounded":
            word = drone["reason"]
            if word not in causes:
                causes.append(word)
        elif (
            drone["state"] == "no_permit" and "sin permiso que los nombre" not in causes
        ):
            causes.append("sin permiso que los nombre")
    return "tiene permiso, pero ningún dron puede operar" + (
        f" ({', '.join(causes)})" if causes else ""
    )


def flight_summary(payload):
    """Lo que la hoja 2 del diseño 3 dice de la habilitación, **sin cifras por dron**.

    `{total, flying, enabled, lines: [{symbol, code, name, text}], more}`: `flying` son
    las faenas que pueden volar hoy (habilitada y ≥ 1 dron que puede operar), `enabled`
    las que tienen permiso vigente, y `lines` una frase por faena que no vuela (máximo
    `MAX_SUMMARY_SITES`; el resto en `more`), nombrando la faena y la causa. `None` si el
    payload no es del diseño 3.
    """
    if not has_layout3(payload):
        return None
    sites = habilitation_rows(payload)
    grounded = [
        s for s in sites if s["verdict"] in ("no_permit", "no_drones", "blocked")
    ]
    lines = [
        {
            "symbol": site["symbol"],
            "code": site["code"],
            "name": site["name"],
            "text": _site_cause(site),
        }
        for site in grounded[:MAX_SUMMARY_SITES]
    ]
    return {
        "total": len(sites),
        "flying": len(sites) - len(grounded),
        "enabled": sum(1 for s in sites if s["permits_in_force"]),
        "lines": lines,
        "more": max(len(grounded) - MAX_SUMMARY_SITES, 0),
    }
