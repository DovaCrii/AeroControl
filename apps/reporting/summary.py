"""LV-260: la hoja ejecutiva del informe, armada **sólo** desde el payload.

Pedido del usuario el 2026-09-25: el informe *"aún no convence, no está bien
diseñado"*, y al preguntarle qué fallaba eligió **«demasiado largo»** y la
dirección **«hoja ejecutiva + detalle»**. La hoja de resumen abría con dos
párrafos que eran los mismos todos los meses y siete indicadores con el mismo
peso: la conclusión la tenía que armar quien leía.

Esto la arma: qué faenas no pueden volar, qué permiso vence primero, qué espera
a la DGAC. **Todo sale del payload y nada de la base**, por la regla que
sostiene al documento entero: un informe congelado tiene que decir lo mismo el
día que se reabra, y leer la base al dibujar haría que agosto, reimpreso en
diciembre, cambiara de conclusión.

Devuelve datos y no frases: las palabras las pone la plantilla, en español y
sin `{% translate %}`, igual que el resto del documento (es el papel que se
firma, no interfaz).
"""

#: Cuántos permisos lista «Lo próximo que vence». Cinco alcanzan para que se vea
#: el primero en caer y lo que viene detrás sin convertir el resumen en la tabla
#: de la hoja siguiente, que es donde está el detalle completo.
NEXT_TO_EXPIRE = 5

#: El largo de la barra de días se satura acá: 60 días es el horizonte del
#: indicador «vencen en 60 días», así que una barra llena dice «fuera del
#: horizonte» y una corta, «ya». Más allá no aporta.
HORIZON_DAYS = 60


def _value(payload, key):
    """El valor de una hoja de `kpis`, o `None` si el payload no la trae."""
    leaf = (payload.get("kpis") or {}).get(key) or {}
    return leaf.get("value")


def _tone_for_expiring(within_30, within_60):
    if within_30:
        return "critical"
    if within_60:
        return "warning"
    return "good"


def executive_summary(payload):
    """Lo que la hoja ejecutiva dibuja, calculado una sola vez.

    - `without_permit`: las faenas que no pueden volar, con su código. Es la
      primera línea de la conclusión porque es lo único del informe que significa
      *no se puede operar*.
    - `next_to_expire`: los primeros permisos vigentes en caer, con el ancho de
      su barra ya calculado (la plantilla no hace aritmética).
    - `kpis`: los cuatro indicadores de la hoja, cada uno con su **tono según el
      valor**. Antes el color iba fijo por tarjeta, y en agosto «0 permisos
      vigentes» salía en verde.
    """
    centres = payload.get("cost_centres") or []
    without = [row["code"] for row in centres if not row.get("permits_in_force")]
    total = len(centres)

    permits = payload.get("permits") or []
    in_force = sorted(
        (row for row in permits if row.get("in_force")),
        key=lambda row: (row.get("days_remaining") is None, row.get("days_remaining")),
    )
    next_to_expire = [
        {
            "folio": row.get("folio"),
            "cost_centre": row.get("cost_centre"),
            "valid_until": row.get("valid_until"),
            "days_remaining": row.get("days_remaining"),
            "band": row.get("band"),
            "bar_pct": _bar_pct(row.get("days_remaining")),
        }
        for row in in_force[:NEXT_TO_EXPIRE]
    ]

    permits_in_force = _value(payload, "permits_in_force")
    within_30 = _value(payload, "permits_expiring_30d") or 0
    within_60 = _value(payload, "permits_expiring_60d") or 0
    awaiting = _value(payload, "permits_awaiting") or 0

    return {
        "cost_centres_total": total,
        "without_permit": without,
        "enabled": total - len(without),
        "next_to_expire": next_to_expire,
        "first_to_expire": next_to_expire[0] if next_to_expire else None,
        "in_force_total": len(in_force),
        "more_to_expire": max(len(in_force) - NEXT_TO_EXPIRE, 0),
        "awaiting": awaiting,
        "lapsed": _value(payload, "permits_lapsed") or 0,
        "incidents": _value(payload, "incidents") or 0,
        "incidents_open": _value(payload, "incidents_open") or 0,
        "kpis": {
            "enabled": "critical" if without else "good",
            "in_force": "critical" if not permits_in_force else "neutral",
            "expiring": _tone_for_expiring(within_30, within_60),
            "awaiting": "info" if awaiting else "neutral",
        },
        "within_30": within_30,
        "within_60": within_60,
    }


def _bar_pct(days):
    """El ancho de la barra, de 4 a 100. Nunca cero: una barra vacía se lee como
    «no hay dato», y un permiso que vence hoy sí lo tiene."""
    if days is None:
        return 100
    return max(4, min(100, round(100 * max(days, 0) / HORIZON_DAYS)))


# == LV-378 · La hoja ejecutiva del diseño 2 ===================================
#
# Lo que cambia contra `executive_summary` (que sigue dibujando los informes ya
# emitidos): **lo que mide renovación cuenta sólo las faenas con operación** y el
# resto se dice aparte. Un permiso vigente de una faena terminada es un hecho legal
# —SIGO lo tiene, y la hoja dice «15 vigentes»—, pero no se renueva, así que no pinta de
# rojo «vencen en 60 días» ni es «el primero en vencer».
#
# Todo sale del payload, como el resto de este módulo.

#: Cuántas faenas lista «Lo próximo que vence». Una fila por **faena**, no por
#: permiso: siete permisos de la misma fecha son una fila, y con una por permiso el
#: resumen repetía cuatro veces la misma fecha.
NEXT_CENTRES = 6


def _rows_in_force(payload):
    return [row for row in (payload.get("permits") or []) if row.get("in_force")]


def executive_summary_v2(payload):
    """La hoja ejecutiva del diseño 2, calculada una sola vez desde el payload."""
    from .groups import permit_groups

    groups = permit_groups(payload)
    centres = payload.get("cost_centres") or []
    without = [row["code"] for row in centres if not row.get("permits_in_force")]
    total = _value(payload, "cost_centres_with_operation")
    if total is None:
        total = len(centres)

    in_operation = [row for row in _rows_in_force(payload) if row.get("in_operation")]
    first = min(
        in_operation,
        key=lambda row: (row["days_remaining"], row["folio"]),
        default=None,
    )
    within_30 = _value(payload, "permits_expiring_30d_operating") or 0
    within_60 = _value(payload, "permits_expiring_60d_operating") or 0
    awaiting = _value(payload, "permits_awaiting") or 0

    next_rows = []
    for group in groups["operating"][:NEXT_CENTRES]:
        first_line = min(group["lines"], key=lambda line: line["days"])
        others = [line for line in group["lines"] if line is not first_line]
        next_rows.append(
            {
                "code": group["code"],
                "count": group["count"],
                "valid_until": group["next_expiry"],
                "days": group["days"],
                "band": group["band"],
                "bar_pct": _bar_pct(group["days"]),
                # «(+1 hasta 13-01)»: los permisos de la faena que vencen después.
                "later_count": sum(line["count"] for line in others),
                "later_until": max(
                    (line["valid_until"] for line in others), default=None
                ),
            }
        )

    outside = [
        {
            "code": group["code"],
            "reason": group.get("reason"),
            "count": group["count"],
            "folios": group["folios"],
            "valid_until": group["next_expiry"],
        }
        for group in groups["outside"]
    ]
    return {
        "cost_centres_total": total,
        "without_permit": without,
        "enabled": total - len(without),
        "in_force_total": _value(payload, "permits_in_force") or 0,
        "in_force_operating": _value(payload, "permits_in_force_operating") or 0,
        "in_force_outside": _value(payload, "permits_in_force_outside") or 0,
        "first_to_expire": first,
        "within_30": within_30,
        "within_60": within_60,
        "awaiting": awaiting,
        "lapsed": _value(payload, "permits_lapsed") or 0,
        "incidents": _value(payload, "incidents") or 0,
        "incidents_open": _value(payload, "incidents_open") or 0,
        "next_centres": next_rows,
        "more_centres": max(len(groups["operating"]) - NEXT_CENTRES, 0),
        "outside": outside,
        "kpis": {
            "enabled": "critical" if without else "good",
            "in_force": (
                "critical"
                if not (_value(payload, "permits_in_force") or 0)
                else "neutral"
            ),
            "expiring": _tone_for_expiring(within_30, within_60),
            "awaiting": "info" if awaiting else "neutral",
        },
        "changes": changes_view(payload),
    }


from .fleet_sheet import clip_text  # noqa: E402  (la usan también el builder y la sección 2)


# == LV-474 · El resumen ejecutivo del diseño 3 ================================
#
# Pedido del usuario (2026-12-04, con la captura de la hoja 2 de noviembre): *«ese resumen:
# corregir y verificar; no me convence; es confuso cómo se expresa»*. Lo que confundía: una
# tarjeta y una lista de frases largas sin decir qué hacer, una caja que mezclaba tres temas,
# cuatro tarjetas que repetían lo de arriba, tres vocabularios para la misma cosa, y ninguna
# frase de veredicto. Y los hallazgos escritos (texto libre) podían desbordar la hoja: con
# cinco de 250 a 400 caracteres la hoja medía 1246 px sobre un área útil de ~1065.
#
# Se arma en pirámide invertida (lo primero que se lee es lo que importa): un veredicto de
# una línea, cuatro cifras, qué hay que resolver, qué cambió, los hallazgos y, al final, cómo
# leer el informe (las definiciones se escriben UNA vez). Todo sale del payload (y de los
# hallazgos que se pasan): funciones puras, sin consultas.

#: Largo máximo de lo que el resumen imprime de un hallazgo. Lo que el redactor escribe sigue
#: guardado completo; la hoja muestra el recorte y la pantalla de narrativa, el texto entero.
FINDING_TITLE_MAX = 80
FINDING_TEXT_MAX = 180
#: Cuántos hallazgos entran en la hoja 2 y cuántas acciones lista «Qué hay que resolver».
MAX_SUMMARY_FINDINGS = 5
MAX_SUMMARY_ACTIONS = 5
#: LV-475: de 34 (un renglón de la columna «Acción», que cortaba «En proceso DAN 151…») a 68, dos
#: renglones. Medido con el peor caso de la hoja 2 (cinco acciones de largo máximo, cinco hallazgos,
#: comparación con el mes anterior): termina a 1012 px (proto) y 1027 px (pesado) de un pie que
#: empieza en 1055,5, o sea 28 px libres con 20 exigidos.
SUMMARY_ACTION_MAX = 68
#: LV-525 (diseño 4): la hoja 2 lista las acciones que quepan, hasta este tope.
MAX_SUMMARY_ACTIONS_V4 = 10
#: En la hoja 2 el rol va abreviado (la columna es angosta); la sección 2 lo dice entero.
SUMMARY_ROLE_SHORT = {"Administrador de contrato": "Adm. de contrato"}
#: Cuántos nombres lista una línea de «Qué cambió» antes de decir «y N más».
MAX_CHANGE_NAMES = 3
MAX_CHANGE_LINES = 4

MONTH_ABBR = {
    1: "ene.",
    2: "feb.",
    3: "mar.",
    4: "abr.",
    5: "may.",
    6: "jun.",
    7: "jul.",
    8: "ago.",
    9: "sep.",
    10: "oct.",
    11: "nov.",
    12: "dic.",
}
MONTH_NAME = {
    1: "enero",
    2: "febrero",
    3: "marzo",
    4: "abril",
    5: "mayo",
    6: "junio",
    7: "julio",
    8: "agosto",
    9: "septiembre",
    10: "octubre",
    11: "noviembre",
    12: "diciembre",
}


def summary_findings(findings):
    """Los hallazgos de la hoja 2: título (≤ 80) y texto (≤ 180) recortados, los críticos
    primero (el orden de escritura se conserva dentro de cada grupo), máximo cinco.

    `{items: [{severity, title, text, clipped}], more}`; `more` son los que no entran.
    """
    entries = [f for f in (findings or []) if isinstance(f, dict)]
    ordered = sorted(entries, key=lambda f: f.get("severity") != "critical")
    items = []
    for entry in ordered[:MAX_SUMMARY_FINDINGS]:
        title = clip_text(entry.get("title"), FINDING_TITLE_MAX)
        text = clip_text(entry.get("text"), FINDING_TEXT_MAX)
        items.append(
            {
                "severity": "critical"
                if entry.get("severity") == "critical"
                else "warning",
                "title": title,
                # «Título.» lleva punto salvo que ya termine en uno (o en la elipsis).
                "sep": "" if title.endswith((".", "…", "?", "!", ":")) else ".",
                "text": text,
                "clipped": text != " ".join(str(entry.get("text") or "").split()),
            }
        )
    return {"items": items, "more": max(len(ordered) - MAX_SUMMARY_FINDINGS, 0)}


def summary_action_limit(changes, findings):
    """LV-525: cuántas acciones caben en la hoja 2 del diseño 4 (nunca menos de las de siempre).

    Medido en Edge: sin hallazgos ni comparación quedan unos 300 px sobre el pie; la más alta
    de las columnas «Qué cambió» / «Hallazgos» se los come. Cada acción extra ocupa hasta
    40 px. La cuenta es por exceso: si sobra, queda aire; si faltara, la hoja se recortaría.
    """
    changed = sum(
        18 * -(-len(line["text"]) // 34) + 8
        for line in (changes or {}).get("lines", [])
    )
    found = sum(
        16 * -(-(len(item["title"]) + len(item["text"]) + 2) // 75) + 8
        for item in findings["items"]
    )
    extra = max(0, 280 - max(changed, found)) // 40
    return min(MAX_SUMMARY_ACTIONS + extra, MAX_SUMMARY_ACTIONS_V4)


def _plural(count, one, many):
    return one if count == 1 else many


def drone_figures(payload):
    """`{total, can_operate, not_operational, operational_no_permit}` desde las filas de
    `fleet_status` (la misma cuenta de «puede operar» que la sección 2, invariante I14)."""
    from .fleet_sheet import can_operate_row

    rows = (payload.get("fleet_status") or {}).get("rows") or []
    total = len(rows)
    can = sum(1 for row in rows if can_operate_row(row))
    down = sum(1 for row in rows if row.get("reasons"))
    return {
        "total": total,
        "can_operate": can,
        "not_operational": down,
        "operational_no_permit": total - can - down,
    }


def summary_figures(payload):
    """Las cuatro cifras de la hoja 2, **sólo las que se comparan** mes contra mes.

    Las guarda `collect_changes` (en `changes.previous_figures`) para el informe del mes
    siguiente: así «el mes anterior» sale congelado y no se recalcula al dibujar. `None` si
    el payload no es del diseño 3 (no se inventa una comparación con un informe que no las
    tiene).
    """
    from .fleet_sheet import flight_summary, has_layout3

    if not has_layout3(payload):
        return None
    flight = flight_summary(payload)
    drones = drone_figures(payload)
    return {
        "flying": flight["flying"],
        "sites": flight["total"],
        "can_operate": drones["can_operate"],
        "drones": drones["total"],
        "expiring_30": _value(payload, "permits_expiring_30d_operating") or 0,
        "incidents": _value(payload, "incidents") or 0,
    }


def _delta(now, before, month):
    """`«oct. 7 · −1»`: lo del mes anterior y la diferencia (`igual` si no cambió)."""
    if before is None:
        return None
    diff = now - before
    sign = "igual" if diff == 0 else (f"+{diff}" if diff > 0 else f"−{-diff}")
    return f"{month} {before} · {sign}"


def _verdict(flight):
    """El veredicto de una línea: `{state, symbol, tone, text}`; `state` ∈ `none`
    (ninguna faena vuela), `partial`, `all`, `empty` (sin faenas con operación)."""
    flying, total = flight["flying"], flight["total"]
    if not total:
        return {
            "state": "empty",
            "symbol": "○",
            "tone": "info",
            "text": "Ningún Centro de Costo con operación RPA registrada al corte",
        }
    if flying == total:
        return {
            "state": "all",
            "symbol": "●",
            "tone": "nominal",
            "text": (
                "Operación completa: la única faena puede volar hoy"
                if total == 1
                else f"Operación completa: las {total} faenas pueden volar hoy"
            ),
        }
    if not flying:
        return {
            "state": "none",
            "symbol": "✕",
            "tone": "critical",
            "text": (
                "Sin operación: la única faena no puede volar hoy"
                if total == 1
                else f"Sin operación: ninguna de las {total} faenas puede volar hoy"
            ),
        }
    return {
        "state": "partial",
        "symbol": "▲",
        "tone": "warning",
        "text": f"Operación parcial: {flying} de {total} faenas pueden volar hoy",
    }


def _cause_line(sites):
    """Por qué no vuelan las demás, en una línea y contando faenas: «2 con permiso pero sin
    dron disponible · 2 esperan permiso · 2 sin permiso». Vacía si todas vuelan."""
    blocked = sum(1 for s in sites if s["verdict"] in ("blocked", "no_drones"))
    waiting = sum(
        1 for s in sites if s["verdict"] == "no_permit" and s["permits_awaiting"]
    )
    without = sum(
        1 for s in sites if s["verdict"] == "no_permit" and not s["permits_awaiting"]
    )
    parts = []
    if blocked:
        parts.append(f"{blocked} con permiso pero sin dron disponible")
    if waiting:
        parts.append(f"{waiting} {_plural(waiting, 'espera', 'esperan')} permiso")
    if without:
        parts.append(f"{without} sin permiso")
    return " · ".join(parts)


def _names(items, limit=MAX_CHANGE_NAMES):
    items = list(items)
    shown = ", ".join(items[:limit])
    return shown + (f" y {len(items) - limit} más" if len(items) > limit else "")


def _change_lines(raw):
    """«Qué cambió desde <mes>» en tres o cuatro líneas, desde `payload.changes`."""
    if not raw:
        return None
    entered = raw["in_force"]["added"]
    left = raw["in_force"]["removed"]
    waiting_in = raw["awaiting"]["added"]
    waiting_out = raw["awaiting"]["removed"]
    without_in = raw["without_permit"]["added"]
    without_out = raw["without_permit"]["removed"]
    in_force = (raw.get("kpis") or {}).get("permits_in_force") or {}
    against = raw["against"]
    year, month = (int(part) for part in against["period"].split("-"))
    lines = []

    permits = []
    if in_force.get("before") is not None:
        permits.append(
            f"Permisos vigentes: {in_force['before']} → {in_force['after']}."
        )
    if entered:
        permits.append(f"Entraron: {_names(entered)}.")
    if left:
        permits.append(f"Salieron: {_names(left)}.")
    if permits:
        tone = (
            "critical"
            if left and not entered
            else "nominal"
            if entered and not left
            else None
        )
        lines.append(
            {
                "symbol": SYMBOL[tone] if tone else "",
                "tone": tone,
                "text": " ".join(permits),
            }
        )
    if waiting_in or waiting_out:
        text = []
        if waiting_in:
            text.append(f"nuevas {_names(waiting_in)}")
        if waiting_out:
            text.append(f"ya no están {_names(waiting_out)}")
        lines.append(
            {
                "symbol": "○",
                "tone": "info",
                "text": "En trámite: " + "; ".join(text) + ".",
            }
        )
    if without_in:
        lines.append(
            {
                "symbol": "✕",
                "tone": "critical",
                "text": f"Quedaron sin permiso vigente: {_names(without_in)}.",
            }
        )
    if without_out:
        lines.append(
            {
                "symbol": "●",
                "tone": "nominal",
                "text": f"Recuperaron el permiso vigente: {_names(without_out)}.",
            }
        )
    if not any((entered, left, waiting_in, waiting_out, without_in, without_out)):
        lines.append(
            {
                "symbol": "",
                "tone": None,
                "text": "Sin cambios en los permisos vigentes, en trámite ni en las faenas sin permiso.",
            }
        )
    return {
        "month": MONTH_NAME[month],
        "month_abbr": MONTH_ABBR[month],
        "revision": against.get("revision"),
        "cutoff": against.get("cutoff"),
        "lines": lines[:MAX_CHANGE_LINES],
    }


SYMBOL = {"critical": "✕", "warning": "▲", "nominal": "●", "info": "○"}


def _incident_tone(payload):
    rows = ((payload.get("incident_log") or {}).get("rows")) or []
    critical = any(
        row.get("injuries")
        or row.get("aircraft") == "not_registered"
        or row.get("pilot") == "not_registered"
        for row in rows
    )
    return "critical" if critical else "warning"


def _staff_line(payload):
    """Seguro JAC y credenciales: una línea de texto (ya no un bloque «Dotación al corte»)."""
    insured = _value(payload, "insurance_up_to_date")
    aircraft = _value(payload, "fleet_total")
    credentialed = _value(payload, "operators_credentialed")
    operators = _value(payload, "operators_total")
    parts = []
    if insured is not None and aircraft is not None:
        parts.append(f"seguro JAC al día en {insured} de {aircraft} aeronaves")
    if credentialed is not None and operators is not None:
        parts.append(
            f"credencial DGAC vigente en {credentialed} de {operators} operadores"
        )
    return ("Al corte: " + " y ".join(parts) + ".") if parts else ""


def executive_summary_v3(payload, findings=None):
    """La hoja 2 del diseño 3, calculada una sola vez (ver el comentario de arriba).

    `findings` son los hallazgos escritos (`run.findings`), que no viven en el payload. Sin
    llaves del diseño 3 devuelve `None`.
    """
    from .fleet_sheet import (
        action_rows,
        fmt_date,
        flight_summary,
        habilitation_rows,
        has_layout3,
    )

    if not has_layout3(payload):
        return None
    sites = habilitation_rows(payload)
    flight = flight_summary(payload)
    drones = drone_figures(payload)
    v2 = executive_summary_v2(payload)
    raw_changes = payload.get("changes")
    changes = _change_lines(raw_changes)
    previous = ((raw_changes or {}).get("previous_figures")) or None
    month = changes["month_abbr"] if changes and previous else None
    if changes and not previous:
        # LV-477 (7c): sin cifras del informe anterior (es de otro diseño) las flechas
        # desaparecían sin avisar; se dice, dentro del tope de cuatro líneas.
        changes = {
            **changes,
            "lines": changes["lines"][: MAX_CHANGE_LINES - 1]
            + [
                {
                    "symbol": "",
                    "tone": None,
                    "text": "Sin cifras comparables: el informe anterior es de otro diseño.",
                }
            ],
        }

    def compare(now, key):
        return _delta(now, previous.get(key), month) if previous else None

    # -- las cuatro cifras ---------------------------------------------------------------
    cards = []
    if flight["total"]:
        fly_tone = (
            "critical"
            if not flight["flying"]
            else "good"
            if flight["flying"] == flight["total"]
            else "warning"
        )
        cards.append(
            {
                "key": "flying",
                "tone": fly_tone,
                "symbol": SYMBOL[{"good": "nominal"}.get(fly_tone, fly_tone)],
                "value": flight["flying"],
                "of": flight["total"],
                "name": "Faenas que pueden volar hoy",
                "delta": compare(flight["flying"], "flying"),
                "note": "Faenas con operación RPA al corte",
            }
        )
    can = drones["can_operate"]
    if drones["total"]:
        drone_tone = (
            "critical" if not can else "good" if can == drones["total"] else "warning"
        )
        down = drones["not_operational"]
        unnamed = drones["operational_no_permit"]
        bits = []
        if down:
            bits.append(f"{down} no {_plural(down, 'operativo', 'operativos')}")
        if unnamed:
            bits.append(
                f"{unnamed} {_plural(unnamed, 'operativo', 'operativos')} sin permiso que "
                f"{_plural(unnamed, 'lo nombre', 'los nombre')}"
            )
        cards.append(
            {
                "key": "drones",
                "tone": drone_tone,
                "symbol": SYMBOL[{"good": "nominal"}.get(drone_tone, drone_tone)],
                "value": can,
                "of": drones["total"],
                "name": "Drones que pueden operar",
                "delta": compare(can, "can_operate"),
                "note": " · ".join(bits) or "Todos operativos y con permiso",
            }
        )
    else:
        cards.append(
            {
                "key": "drones",
                "tone": "neutral",
                "symbol": "",
                "value": 0,
                "of": None,
                "name": "Drones que pueden operar",
                "delta": None,
                "note": "Sin drones registrados al corte",
            }
        )
    within_30 = v2["within_30"]
    first = v2["first_to_expire"]
    cards.append(
        {
            "key": "expiring",
            "tone": "critical" if within_30 else "good",
            "symbol": "✕" if within_30 else "●",
            "value": within_30,
            "of": None,
            "name": "Permisos que vencen en 30 días o menos",
            "delta": compare(within_30, "expiring_30"),
            "note": (
                f"el primero: {first['folio']} · {first['cost_centre']} · "
                f"{fmt_date(first['valid_until'])}"
                if first
                else "Ningún permiso vigente en una faena con operación"
            ),
        }
    )
    incidents = v2["incidents"]
    damage = _value(payload, "incidents_with_damage")
    injuries = _value(payload, "incidents_with_injuries")
    # LV-477 (2): `incidents_open` es el acumulado de todos los meses; los «abiertos» de la
    # tarjeta son los **del período** (el registro) y los de meses anteriores se dicen aparte.
    log_rows = ((payload.get("incident_log") or {}).get("rows")) or []
    if "incident_log" in payload:
        open_period = sum(1 for row in log_rows if row.get("status") != "closed")
        open_before = max(v2["incidents_open"] - open_period, 0)
    else:
        open_period, open_before = v2["incidents_open"], 0
    before_note = (
        f"{open_before} {_plural(open_before, 'abierto', 'abiertos')} de meses anteriores"
        if open_before
        else ""
    )
    if incidents:
        inc_tone = _incident_tone(payload)
        inc_note = " · ".join(
            [
                "daño pendiente" if damage is None else f"{damage} con daño",
                "lesiones pendientes"
                if injuries is None
                else f"{injuries} con lesiones",
                f"{open_period} {_plural(open_period, 'abierto', 'abiertos')}",
            ]
            + ([before_note] if before_note else [])
        )
    else:
        inc_tone = "warning" if open_before else "nominal"
        inc_note = "Ninguno en el período" + (
            f" · {before_note}" if before_note else ""
        )
    cards.append(
        {
            "key": "incidents",
            "tone": {"nominal": "good"}.get(inc_tone, inc_tone),
            "symbol": SYMBOL[inc_tone],
            "value": incidents,
            "of": None,
            "name": f"{_plural(incidents, 'Incidente', 'Incidentes')} del período",
            "delta": compare(incidents, "incidents"),
            "note": inc_note,
        }
    )

    actions = action_rows(payload)
    written = summary_findings(findings)
    limit = MAX_SUMMARY_ACTIONS
    if ((payload.get("meta") or {}).get("layout") or 1) >= 4:
        limit = summary_action_limit(changes, written)
    return {
        "verdict": _verdict(flight),
        "cause_line": _cause_line(sites),
        "cards": cards,
        # La acción se recorta en la hoja 2 (con la nota de la faena puede ser larga): el
        # texto entero está en la sección 2.
        "actions": [
            {
                **a,
                "issue": clip_text(a["issue"], 64),
                "action": clip_text(a["action"], SUMMARY_ACTION_MAX)
                if a["action"].startswith("En curso")
                else a["action"],
                "owner_role": SUMMARY_ROLE_SHORT.get(a["owner_role"], a["owner_role"]),
            }
            for a in actions[:limit]
        ],
        "actions_more": max(len(actions) - limit, 0),
        "dagger": any(a["dagger"] for a in actions[:limit]),
        "changes": changes,
        "findings": written,
        "staff_line": _staff_line(payload),
    }


def changes_view(payload):
    """«Cambios desde el informe anterior», desde `payload.changes` (congelado).

    `None` cuando el informe no trae comparación (no había informe del mes anterior):
    «sin cambios» y «no hay contra qué comparar» son afirmaciones distintas.
    """
    raw = payload.get("changes")
    if not raw:
        return None
    entered = raw["in_force"]["added"]
    left = raw["in_force"]["removed"]
    waiting_in = raw["awaiting"]["added"]
    waiting_out = raw["awaiting"]["removed"]
    without_in = raw["without_permit"]["added"]
    without_out = raw["without_permit"]["removed"]
    kpis = raw.get("kpis") or {}
    return {
        "against": raw["against"],
        "entered": entered,
        "left": left,
        "awaiting_in": waiting_in,
        "awaiting_out": waiting_out,
        "without_in": without_in,
        "without_out": without_out,
        "in_force": kpis.get("permits_in_force"),
        "awaiting": kpis.get("permits_awaiting"),
        "unchanged": not any(
            (entered, left, waiting_in, waiting_out, without_in, without_out)
        ),
    }
