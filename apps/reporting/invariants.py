"""LV-378: el guardián de cifras del informe — que las partes del documento cuadren.

El informe de octubre salió con **un Total que decía 15 sobre filas que sumaban 14**,
una observación que hablaba de «permisos vigentes» de una faena con cero, y una
cobertura «5/11» que no incluía a la faena que el resumen sí contaba. Ninguna era un
error de cálculo: eran **desacuerdos entre partes del mismo payload**, porque las
cifras salían de fuentes distintas leyendo estados distintos (hoy y al corte).

Esto las cruza. Es una función **pura** sobre el payload congelado —no consulta la
base—, y la usan tres lugares: los tests (sobre un fixture con todos los casos
límite), `checks.pre_issue_warnings` (aviso en pantalla, no bloquea) y el test del
`build`, que la corre como `assert` para que un cambio que descuadre las fuentes
falle en el gate y no en la mesa de quien firma.

Sólo mira payloads de diseño 2 (`meta.layout == 2`): los anteriores no traen las
llaves nuevas y se emitieron con otras cuentas, que no se juzgan con las de ahora.

Cada violación es un código (`I1`…`I15`) y sus datos; el texto, traducido, lo pone
`check`. Las `I14` e `I15` (LV-472) sólo miran el diseño 3 (`meta.layout >= 3`).
"""

from datetime import date

from django.utils.translation import gettext as _

from apps.reporting import fleet_sheet
from apps.reporting.groups import permit_groups
from apps.reporting.year_close import series_values

#: Número del diseño que declara las llaves que estas invariantes leen.
LAYOUT = 2
#: LV-472: el diseño que trae `named_*`, `enabled_until` y la lista de acciones.
LAYOUT_HABILITATION = 3
#: Diseño 5: drones vinculados y cierre del año.
LAYOUT_YEAR = 5


def _value(payload, key):
    leaf = (payload.get("kpis") or {}).get(key)
    return leaf.get("value") if isinstance(leaf, dict) else None


def _in_force(permits):
    return [row for row in permits if row.get("in_force")]


def violations(payload):
    """Las invariantes rotas, como `[(código, {datos})]`. Vacía si todo cuadra."""
    if ((payload.get("meta") or {}).get("layout") or 1) < LAYOUT:
        return []

    centres = payload.get("cost_centres") or []
    outside = payload.get("outside_centres") or []
    permits = payload.get("permits") or []
    in_force = _in_force(permits)
    awaiting = [row for row in permits if row.get("status") == "requested"]
    filed = payload.get("filed_requests") or []
    upcoming = payload.get("upcoming_permits") or []
    found = []

    def broken(name, **data):
        found.append((name, data))

    # I1: el denominador del «X de N» es exactamente la lista de faenas de la cobertura.
    total = _value(payload, "cost_centres_with_operation")
    if total != len(centres):
        broken("I1", kpi=total, rows=len(centres))

    # I2: «sin permiso vigente» son las filas de la cobertura que están en cero.
    zero = sum(1 for row in centres if not row.get("permits_in_force"))
    declared = _value(payload, "cost_centres_without_permit")
    if declared != zero:
        broken("I2", kpi=declared, rows=zero)

    # I3: los vigentes de la cobertura más los de las faenas sin operación son todos
    # los vigentes, y son los permisos marcados `in_force` (y su desglose cuadra).
    by_rows = sum(row.get("permits_in_force", 0) for row in centres)
    by_outside = sum(row.get("permits_in_force", 0) for row in outside)
    kpi = _value(payload, "permits_in_force")
    operating = sum(1 for row in in_force if row.get("in_operation"))
    if (
        not (by_rows + by_outside == kpi == len(in_force))
        or _value(payload, "permits_in_force_operating") != operating
        or _value(payload, "permits_in_force_outside") != len(in_force) - operating
        or operating != by_rows
    ):
        broken("I3", rows=by_rows, outside=by_outside, kpi=kpi, permits=len(in_force))

    # I4: lo mismo para lo que está en trámite: los permisos solicitados más las
    # solicitudes SIGO presentadas (LV-459, A8). LV-459 (A6): y el Total que la
    # sección 3 imprime (`permits_awaiting_operating`) es lo que suman **las filas
    # visibles**, no el total legal: lo de las faenas sin operación va en su línea.
    aw_rows = sum(row.get("permits_awaiting", 0) for row in centres)
    aw_out = sum(row.get("permits_awaiting", 0) for row in outside)
    aw_kpi = _value(payload, "permits_awaiting")
    aw_operating = _value(payload, "permits_awaiting_operating")
    if (
        not (aw_rows + aw_out == aw_kpi == len(awaiting) + len(filed))
        or (aw_operating is not None and aw_operating != aw_rows)
        or (
            _value(payload, "permits_awaiting_requests") is not None
            and _value(payload, "permits_awaiting_requests") != len(filed)
        )
    ):
        broken(
            "I4",
            rows=aw_rows,
            outside=aw_out,
            kpi=aw_kpi,
            permits=len(awaiting) + len(filed),
        )

    # I5: todo permiso pertenece a la cobertura o a un centro sin operación, y su
    # marca `in_operation` dice cuál. Ninguno huérfano.
    covered = {row["code"] for row in centres}
    outside_codes = {row["code"] for row in outside}
    orphans = sorted(
        {
            row["cost_centre"]
            for row in permits
            if row["cost_centre"] not in covered | outside_codes
            or bool(row.get("in_operation")) != (row["cost_centre"] in covered)
        }
    )
    if orphans:
        broken("I5", codes=", ".join(orphans))

    # I6: la fecha y los días de cada faena son el mínimo de sus permisos vigentes.
    for row in centres:
        own = [p for p in in_force if p["cost_centre"] == row["code"]]
        days = min((p["days_remaining"] for p in own), default=None)
        expiry = min((p["valid_until"] for p in own), default=None)
        if row.get("days_remaining") != days or row.get("next_expiry") != expiry:
            broken("I6", code=row["code"])

    # I7: la concentración nombra sólo faenas de la cobertura; y lo que mide
    # renovación (vencen en 30 y en 60 días) se recuenta igual desde las filas.
    concentration = payload.get("concentration") or {}
    named = set(concentration.get("cost_centres_on_one_person_operating") or [])
    for key, limit in (
        ("permits_expiring_30d_operating", 30),
        ("permits_expiring_60d_operating", 60),
    ):
        counted = sum(
            1
            for row in in_force
            if row.get("in_operation") and row["days_remaining"] <= limit
        )
        if _value(payload, key) != counted:
            broken("I7", key=key, kpi=_value(payload, key), rows=counted)
    if not named <= covered:
        broken(
            "I7", key="concentration", kpi=", ".join(sorted(named - covered)), rows=0
        )

    # I8: ninguna fila de más ni de menos. Cada permiso es vigente, está en trámite o es
    # un aprobado vencido sin cerrar (y el anexo «permiso a permiso» lista las tres
    # cosas); y la suma de los grupos de la sección 2 —vigentes de faenas con
    # operación más los de las sin operación, con **todos sus folios**— da el total.
    # Es la comprobación que contiene el recorte silencioso de una hoja: el cuerpo es
    # `overflow: hidden`, y el total declarado en el rótulo sólo sirve si es cierto.
    lapsed = [
        row
        for row in permits
        if not row.get("in_force") and row.get("status") == "approved"
    ]
    grouped = permit_groups(payload)
    folios = sum(len(group["folios"]) for group in grouped["operating"]) + sum(
        len(group["folios"]) for group in grouped["outside"]
    )
    # LV-459 (A5): los aprobados que aún no empiezan son un bloque más: ninguno
    # vigente, todos aprobados, y su total es la cifra y la suma de las faenas.
    not_started = _value(payload, "permits_not_started")
    started_rows = sum(row.get("permits_not_started", 0) for row in centres) + sum(
        row.get("permits_not_started", 0) for row in outside
    )
    upcoming_broken = (
        (not_started is not None and not_started != len(upcoming))
        or (not_started is not None and started_rows != len(upcoming))
        or any(
            row.get("in_force") or row.get("status") != "approved" for row in upcoming
        )
        or len(grouped["upcoming"]) != len(upcoming)
    )
    if (
        upcoming_broken
        or len(in_force) + len(awaiting) + len(lapsed) != len(permits)
        or grouped["operating_in_force"] != operating
        or grouped["outside_in_force"] != len(in_force) - operating
        or folios != len(in_force)
    ):
        broken("I8", permits=len(permits))

    found.extend(_manual_violations(payload))
    found.extend(_fleet_violations(payload))
    found.extend(_incident_violations(payload))
    found.extend(_habilitation_violations(payload))
    found.extend(_layout5_violations(payload))
    return found


def _fleet_violations(payload):
    """LV-463: I11, sólo si el payload trae `fleet_status` (los congelados no la tienen).

    Las filas de la flota son `aircraft_total`; las faenas reparten **como máximo** esa
    flota (una aeronave sin faena no está en ninguna); lo cubierto no excede lo total; y
    los no operativos son las filas con motivos. Un indicador `None` (Pendiente) no
    se compara.
    """
    status = payload.get("fleet_status")
    if status is None:
        return []
    rows = status.get("rows") or []
    centres = payload.get("cost_centres") or []
    total = _value(payload, "aircraft_total")
    grounded = _value(payload, "aircraft_not_operational")
    by_site = sum(row.get("fleet_total", 0) for row in centres)
    covered_over = any(
        row.get("fleet_covered", 0) > row.get("fleet_total", 0)
        or row.get("fleet_covered_pending", 0) > row.get("fleet_total", 0)
        for row in centres
    )
    with_reasons = sum(1 for row in rows if row.get("reasons"))
    inconsistent = any(
        bool(row.get("operational")) != (not row.get("reasons")) for row in rows
    )
    found = []
    if (
        (total is not None and total != len(rows))
        or by_site > len(rows)
        or covered_over
        or (grounded is not None and grounded != with_reasons)
        or inconsistent
    ):
        found.append(
            (
                "I11",
                {
                    "kpi": total,
                    "rows": len(rows),
                    "sites": by_site,
                    "grounded": grounded,
                    "with_reasons": with_reasons,
                },
            )
        )
    found.extend(_can_operate_violations(payload, rows, centres))
    return found


def _can_operate_violations(payload, rows, centres):
    """LV-470: I13 — «pueden operar» es una sola cuenta en la 3, la 5.1 y el resumen.

    K = drones operativos (sin motivos) nombrados en un permiso vigente de su faena.
    Lo que suman las faenas de la cobertura (`fleet_covered`) es K (las filas sin faena
    no cuentan; si alguna faena con drones no está en la tabla, la suma sólo puede ser
    menor), y K ≤ operativos ≤ total de la flota. Sin las llaves, no se evalúa.
    """
    if not rows or "permit" not in rows[0]:
        return []
    keyed = bool(centres) and all("fleet_covered" in row for row in centres)
    can_operate = sum(
        1 for row in rows if not row.get("reasons") and row.get("permit") == "in_force"
    )
    operational = sum(1 for row in rows if not row.get("reasons"))
    by_site = sum(row.get("fleet_covered", 0) for row in centres)
    # LV-477 (4): se compara contra los drones de las faenas que la hoja **dibuja**; un
    # dron de una faena sin operación (o sin faena) ya no apaga la comparación entera.
    # Cuánto de K debe contar el de una faena cerrada es pregunta de negocio abierta.
    drawn = {row.get("code") for row in centres}
    can_operate_drawn = sum(
        1
        for row in rows
        if not row.get("reasons")
        and row.get("permit") == "in_force"
        and row.get("cost_centre") in drawn
    )
    if (
        can_operate > operational
        or operational > len(rows)
        or (keyed and by_site > can_operate)
        or (keyed and by_site != can_operate_drawn)
    ):
        return [
            (
                "I13",
                {
                    "sites": by_site,
                    "can_operate": can_operate,
                    "operational": operational,
                    "fleet": len(rows),
                },
            )
        ]
    return []


def _habilitation_violations(payload):
    """LV-472: I14 e I15, sólo con `meta.layout >= 3` y flota (los congelados no).

    **I14** — las fechas y la cuenta por faena salen de los permisos:

    - Σ «pueden operar» de las faenas de la hoja = K de la flota (si todas las faenas con
      drones están en la hoja);
    - un dron «puede operar» ⇔ algún permiso vigente de su faena lo nombra (`named_in`);
    - `named_until` es el vencimiento más tardío de esos permisos y no es anterior al corte;
    - `enabled_until` de cada faena es el más tardío de sus permisos vigentes y no es
      anterior al corte.

    **I15** — la lista de acciones cubre exacto: todo dron con motivo o sin permiso vigente
    que lo nombre, y toda faena con operación sin permiso vigente, aparece **una vez**, y
    nada más.
    """
    meta = payload.get("meta") or {}
    if (meta.get("layout") or 1) < LAYOUT_HABILITATION or not fleet_sheet.has_layout3(
        payload
    ):
        return []
    rows = (payload.get("fleet_status") or {}).get("rows") or []
    centres = payload.get("cost_centres") or []
    permits = [p for p in payload.get("permits") or [] if p.get("in_force")]
    try:
        cutoff = date.fromisoformat(meta.get("cutoff"))
    except (TypeError, ValueError):
        cutoff = None
    until_of = {}
    expiry_of_centre = {}
    for row in permits:
        until_of[row["folio"]] = row.get("valid_until")
        if row.get("valid_until"):
            expiry_of_centre[row["cost_centre"]] = max(
                expiry_of_centre.get(row["cost_centre"], ""), row["valid_until"]
            )
    found = []

    can_operate = sum(1 for row in rows if fleet_sheet.can_operate_row(row))
    sites = fleet_sheet.habilitation_rows(payload)
    by_site = sum(row["can_operate_count"] for row in sites)
    # LV-477 (4): contra las faenas que la hoja dibuja (ver I13), sin saltarse la suma.
    drawn = {row.get("code") for row in centres}
    can_operate_drawn = sum(
        1
        for row in rows
        if fleet_sheet.can_operate_row(row) and row.get("cost_centre") in drawn
    )
    bad_named = 0
    for row in rows:
        named = row.get("named_in") or []
        dates = [until_of.get(folio) for folio in named]
        expected = max((d for d in dates if d), default=None)
        if (
            bool(named) != (row.get("permit") == "in_force")
            or row.get("named_until") != expected
            or (
                cutoff
                and row.get("named_until")
                and date.fromisoformat(row["named_until"]) < cutoff
            )
        ):
            bad_named += 1
    bad_enabled = 0
    for row in centres:
        expected = expiry_of_centre.get(row["code"])
        if row.get("enabled_until") != expected or (
            cutoff and expected and date.fromisoformat(expected) < cutoff
        ):
            bad_enabled += 1
    if by_site != can_operate_drawn or bad_named or bad_enabled:
        found.append(
            (
                "I14",
                {
                    "sites": by_site,
                    "can_operate": can_operate,
                    "dates": bad_named + bad_enabled,
                },
            )
        )

    in_force_by_site = {}
    for row in permits:
        in_force_by_site[row["cost_centre"]] = (
            in_force_by_site.get(row["cost_centre"], 0) + 1
        )
    wanted_drones = [
        row.get("registration") for row in rows if not fleet_sheet.can_operate_row(row)
    ]
    drones_by_site = {}
    for row in rows:
        drones_by_site[row.get("cost_centre")] = (
            drones_by_site.get(row.get("cost_centre"), 0) + 1
        )
    # LV-477 (3): también la faena con permiso vigente y sin un solo dron.
    wanted_sites = [
        row["code"]
        for row in centres
        if not in_force_by_site.get(row["code"]) or not drones_by_site.get(row["code"])
    ]
    actions = fleet_sheet.action_rows(payload)
    drone_rows = [row["registration"] for row in actions if row["registration"]]
    site_rows = [row["cost_centre"] for row in actions if not row["registration"]]
    missing = sum(1 for code in wanted_drones if drone_rows.count(code) == 0) + sum(
        1 for code in wanted_sites if site_rows.count(code) == 0
    )
    repeated = sum(1 for code in set(drone_rows) if drone_rows.count(code) > 1) + sum(
        1 for code in set(site_rows) if site_rows.count(code) > 1
    )
    extra = sum(1 for code in set(drone_rows) if code not in wanted_drones) + sum(
        1 for code in set(site_rows) if code not in wanted_sites
    )
    if missing or repeated or extra:
        found.append(
            ("I15", {"missing": missing, "repeated": repeated, "extra": extra})
        )
    return found


def _incident_violations(payload):
    """LV-463: I12, sólo si el payload trae `incident_log`. Las filas son los incidentes
    del indicador y los «con daño» / «con lesiones» son esas mismas filas marcadas."""
    log = payload.get("incident_log")
    if log is None:
        return []
    rows = log.get("rows") or []
    count = _value(payload, "incidents")
    damage = _value(payload, "incidents_with_damage")
    injuries = _value(payload, "incidents_with_injuries")
    with_damage = sum(1 for row in rows if row.get("property_damage"))
    with_injuries = sum(1 for row in rows if row.get("injuries"))
    if (
        (count is not None and count != len(rows))
        or (damage is not None and (damage != with_damage or damage > len(rows)))
        or (
            injuries is not None and (injuries != with_injuries or injuries > len(rows))
        )
    ):
        return [
            (
                "I12",
                {
                    "kpi": count,
                    "rows": len(rows),
                    "damage": damage,
                    "injuries": injuries,
                },
            )
        ]
    return []


def _manual_violations(payload):
    """LV-445: I9 e I10, sólo si el payload trae la sección 5. Con `None` no se evalúa:
    «Pendiente» no es una cifra que pueda descuadrar."""
    manual = payload.get("manual")
    if not manual:
        return []
    found = []

    def num(node):
        return node.get("value") if isinstance(node, dict) else None

    # I9: las filas suman el total, y las tres clases —en plazo, fuera de plazo y sin
    # evaluar— son todos los REG-016.
    missions = manual.get("missions") or {}
    kpis = missions.get("kpis") or {}
    total = num(kpis.get("records_total"))
    parts = [
        num(kpis.get(key))
        for key in ("records_on_time", "records_late", "records_not_assessable")
    ]
    rows = [row.get("records") for row in missions.get("rows") or []]
    if total is not None and None not in parts and None not in rows:
        if sum(rows) != total or sum(parts) != total:
            found.append(
                ("I9", {"total": total, "rows": sum(rows), "parts": sum(parts)})
            )

    # I10: los cuatro estados de la LVE-002 son toda la flota, y la lista de
    # faltantes son las aeronaves que no están vigentes.
    inspections = manual.get("inspections") or {}
    ikpis = inspections.get("kpis") or {}
    fleet = num(ikpis.get("fleet"))
    states = [
        num(ikpis.get(key)) for key in ("in_force", "lapsed", "undated", "missing")
    ]
    if fleet is not None and None not in states:
        gaps = len(inspections.get("gaps") or [])
        if sum(states) != fleet or gaps != fleet - states[0]:
            found.append(("I10", {"fleet": fleet, "states": sum(states), "gaps": gaps}))
    return found


def _layout5_violations(payload):
    """I16 a I19, sólo con `meta.layout >= 5`.

    **I16** — en cada CC con operación, los drones vinculados son los que evalúa la flota.
    **I18** — los drones listados por CC suman los vinculados.
    **I19** — las matrículas listadas en un permiso son las que el permiso nombra.
    **I17** — la columna de este informe en «Cierre del año» repite las cifras del payload.
    """
    if ((payload.get("meta") or {}).get("layout") or 1) < LAYOUT_YEAR:
        return []
    found = []
    linked = payload.get("linked_drones")
    if linked is not None:
        fleet = {}
        for row in (payload.get("fleet_status") or {}).get("rows") or []:
            code = row.get("cost_centre")
            if code:
                fleet[code] = fleet.get(code, 0) + 1
        # Los dos recuentos parten de la misma definición en un CC con operación.
        short = sorted(
            centre["code"]
            for centre in payload.get("cost_centres") or []
            if linked.get(centre["code"], 0) != fleet.get(centre["code"], 0)
        )
        if short:
            found.append(("I16", {"sites": ", ".join(short)}))
    sites = payload.get("site_drones")
    if sites is not None:
        counts = {code: len(site["drones"]) for code, site in sites.items()}
        differing = sorted(
            code
            for code in set(counts) | set(linked or {})
            if counts.get(code, 0) != (linked or {}).get(code, 0)
        )
        if differing:
            found.append(("I18", {"sites": ", ".join(differing)}))
        named = {
            row.get("folio"): sorted(row.get("aircraft") or [])
            for key in ("permits", "upcoming_permits")
            for row in payload.get(key) or []
        }
        wrong = sorted(
            entry["folio"]
            for site in sites.values()
            for entry in site["permits"]
            if entry["folio"] and entry["aircraft"] != named.get(entry["folio"])
        )
        if wrong:
            found.append(("I19", {"permits": ", ".join(wrong)}))
    year = payload.get("year_close")
    if year:
        current = series_values(payload)
        differing = sum(
            1
            for month in year.get("months") or []
            if month.get("source") == "this_report"
            for key, value in current.items()
            if month["values"].get(key) != value
        )
        if differing:
            found.append(("I17", {"count": differing}))
    return found


def check(payload):
    """Las invariantes rotas, ya redactadas (para el aviso de pantalla)."""
    return [_message(code, data) for code, data in violations(payload)]


def _message(code, data):
    if code == "I1":
        return _(
            "The coverage figure says %(kpi)s cost centres with operation but the "
            "table lists %(rows)s."
        ) % {"kpi": data["kpi"], "rows": data["rows"]}
    if code == "I2":
        return _(
            "The figure “cost centres without a permit in force” (%(kpi)s) does "
            "not match the table (%(rows)s)."
        ) % {"kpi": data["kpi"], "rows": data["rows"]}
    if code == "I3":
        return (
            _(
                "The permits in force do not add up: %(rows)s in the coverage table "
                "plus %(outside)s outside it, against %(kpi)s in the figure and "
                "%(permits)s in the list."
            )
            % data
        )
    if code == "I4":
        return (
            _(
                "The permits awaiting the DGAC do not add up: %(rows)s in the coverage "
                "table plus %(outside)s outside it, against %(kpi)s in the figure and "
                "%(permits)s in the list."
            )
            % data
        )
    if code == "I5":
        return (
            _(
                "These cost centres have permits but are in neither the coverage table "
                "nor the block of centres without operation: %(codes)s."
            )
            % data
        )
    if code == "I6":
        return (
            _("The first expiry shown for %(code)s is not that of its earliest permit.")
            % data
        )
    if code == "I7":
        return (
            _(
                "The figure “%(key)s” (%(kpi)s) does not match what the rows give "
                "(%(rows)s)."
            )
            % data
        )
    if code == "I9":
        return (
            _(
                "The Operations Manual section does not add up: %(rows)s REG-016 in "
                "the rows and %(parts)s in on-time, late and not-assessable, against "
                "%(total)s in the figure."
            )
            % data
        )
    if code == "I10":
        return (
            _(
                "The LVE-002 states add up to %(states)s aircraft and the list names "
                "%(gaps)s without a current inspection, against a fleet of %(fleet)s."
            )
            % data
        )
    if code == "I11":
        return (
            _(
                "The fleet does not add up: the figure says %(kpi)s aircraft, the "
                "list has %(rows)s, the sites add up to %(sites)s, and the figure "
                "of not operational aircraft (%(grounded)s) does not match the "
                "list (%(with_reasons)s)."
            )
            % data
        )
    if code == "I13":
        return (
            _(
                "The drones that can operate do not add up: the sites add up to "
                "%(sites)s and the fleet list has %(can_operate)s, out of "
                "%(operational)s operational drones in a fleet of %(fleet)s."
            )
            % data
        )
    if code == "I14":
        return (
            _(
                "The habilitation figures do not add up: the sites add up to "
                "%(sites)s drones that can operate and the fleet list has "
                "%(can_operate)s, and %(dates)s dates do not match the permits in "
                "force."
            )
            % data
        )
    if code == "I16":
        return (
            _(
                "The linked drones and the drones in the fleet differ in these "
                "cost centres: %(sites)s."
            )
            % data
        )
    if code == "I18":
        return (
            _(
                "The drones listed by cost centre do not add up to the linked "
                "drones in: %(sites)s."
            )
            % data
        )
    if code == "I19":
        return (
            _(
                "The drones listed for these permits are not the ones the permit "
                "names: %(permits)s."
            )
            % data
        )
    if code == "I17":
        return (
            _(
                "%(count)s figures of the year-end section do not match the figures "
                "of this report."
            )
            % data
        )
    if code == "I15":
        return (
            _(
                "The list of what to resolve does not cover the fleet and the sites "
                "exactly: %(missing)s missing, %(repeated)s repeated and %(extra)s "
                "that should not be there."
            )
            % data
        )
    if code == "I12":
        return (
            _(
                "The incidents do not add up: the figure says %(kpi)s, the log has "
                "%(rows)s; with damage %(damage)s and with injuries %(injuries)s do "
                "not match the log."
            )
            % data
        )
    return (
        _("The list of permits has rows that fit no block (%(permits)s in total).")
        % data
    )
