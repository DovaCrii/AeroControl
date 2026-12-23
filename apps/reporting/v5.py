"""Diseño 5 del informe mensual: el reparto en hojas y lo que dibuja cada una.

Parte del reparto del diseño 3 (`views._sheets_v3`) y sigue la regla del 4 (`flow.py`): cada
sección empieza donde terminó la anterior sólo si así ahorra una hoja. Todo sale del payload;
no consulta la base ni toca los diseños 1 a 4. Las alturas son estimaciones por exceso y
`test_informe_v5.py` las mide en Edge.
"""

from datetime import date

from .fleet_sheet import (
    action_rows,
    can_operate_row,
    fleet_section_number,
    fmt_date,
    habilitation_blocks,
    habilitation_info,
    habilitation_rows,
    has_layout3,
    incident_blocks,
)
from . import named_drones
from .flow import ROSTER_MIN_ROWS, _Flow, _numbered
from .pagination import (
    V2_AWAITING_ROW_PX,
    V2_BLOCK_TITLE_PX,
    V2_CONTINUATION_TOP_PX,
    V2_FLEET_FIRST_TOP_PX,
    V2_LAPSED_ROW_PX,
    V2_OUTSIDE_ROW_PX,
    V2_ROSTER_CONTINUATION_TOP_PX,
    V2_ROSTER_FIRST_TOP_PX,
    V2_ROSTER_NOTE_PX,
    V2_SAFETY_PX,
    V2_SECTION_GAP_PX,
    V3_CONCENTRATION_PX,
    V3_HAB_CONTINUATION_TOP_PX,
    V3_HAB_FIRST_TOP_PX,
    V3_PERMITS_TOP_PX,
    fleet_sheets,
    fleet_unit_px,
    hab_sheets,
    hab_site_px,
    hab_unit_px,
    observation_px,
    roster_row_px_v3,
    sheets_for,
)
from .recommendations import RULES
from .summary import SYMBOL, executive_summary_v3, summary_findings
from .year_close import SERIES

MAX_ACTIONS = 5
MAX_RECOMMENDATIONS = 5

#: Alto libre para los hallazgos de la hoja 2 con filas y recomendaciones de un renglón
#: (medido en Edge). Lo que no cabe se imprime en el Anexo C.
FINDINGS_BUDGET_PX = 228

#: Ancho de la celda de drones: la columna «Drones vinculados» le quita sitio a las pastillas.
HAB_PILL_AREA_PX = 204
#: Filas de la carta Gantt que van juntas; una faena no se parte.
GANTT_ROWS = 20
GANTT_DAYS = 90
#: Filas de CC por hoja en la tabla de días con permiso vigente.
YEAR_SITES_PER_SHEET = 24

LINK_ROW_PX = 19
LINK_HEAD_PX = 58
LINK_OUTSIDE_PX = 36
COMMIT_ROW_PX = 19
COMMIT_HEAD_PX = 56

MONTHS = [
    "",
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]


def month_name(period):
    try:
        return MONTHS[int(str(period).split("-")[1])]
    except (IndexError, ValueError):
        return ""


def year_section_number(payload):
    """El número del cierre del año: el que sigue a la última sección que se imprime."""
    last = fleet_section_number(payload)
    return last + 1 if incident_blocks(payload) else last


# -- Hoja 2 -----------------------------------------------------------------------------

#: G1: (llave, símbolo, rótulo singular, rótulo plural).
STATES = (
    ("flies", "●", "puede volar", "pueden volar"),
    ("partial", "▲", "vuela en parte", "vuelan en parte"),
    ("no_drone", "◆", "sin dron disponible", "sin dron disponible"),
    ("waiting", "○", "espera permiso", "esperan permiso"),
    ("no_permit", "✕", "sin permiso", "sin permiso"),
)
_STATE_OF = {"operates": "flies", "partial": "partial", "blocked": "no_drone"}


def state_counts(sites):
    """G1: los CC por estado, desde las filas de habilitación. Suman todos los CC."""
    counts = dict.fromkeys((key for key, *_rest in STATES), 0)
    for site in sites:
        if site["verdict"] == "no_permit":
            key = "waiting" if site["permits_awaiting"] else "no_permit"
        else:
            key = _STATE_OF.get(site["verdict"], "no_drone")
        counts[key] += 1
    return [
        {
            "key": key,
            "symbol": symbol,
            "count": counts[key],
            "word": one if counts[key] == 1 else many,
        }
        for key, symbol, one, many in STATES
    ]


def _verdict(sites, cutoff, incomplete):
    total = len(sites)
    flying = sum(1 for s in sites if s["verdict"] in ("operates", "partial"))
    when = f" al {fmt_date(cutoff)}"
    if not total:
        return "nominal", "Sin Centros de Costo con operación RPA registrados."
    if not flying:
        tone, head = "critical", "Sin operación"
    elif flying == total and not incomplete:
        tone, head = "nominal", "Operación completa"
    else:
        tone, head = "warning", "Operación parcial"
    return tone, f"{head}: {flying} de {total} Centros de Costo pueden volar{when}."


_CARD_NAMES = {
    "flying": ("Centros de Costo que pueden volar", "Con operación RPA al corte"),
}


def _all_findings(findings):
    """Todos los hallazgos escritos, recortados como en la hoja 2 y en su mismo orden."""
    entries = sorted(
        (f for f in findings or [] if isinstance(f, dict)),
        key=lambda f: f.get("severity") != "critical",
    )
    out = []
    for start in range(0, len(entries), 5):
        out += summary_findings(entries[start : start + 5])["items"]
    return out


def _sheet_two_findings(actions, recommendations, cards, findings):
    """`(los que van en la hoja 2, los que pasan al Anexo C)`: según lo que dejen libre las
    acciones y recomendaciones de dos renglones."""
    budget = FINDINGS_BUDGET_PX
    budget -= 15 * sum(len(a["issue"]) > 50 or len(a["action"]) > 36 for a in actions)
    budget -= 16 * sum((len(r["text"]) - 1) // 115 for r in recommendations)
    budget -= 20 * any(card.get("delta") for card in cards)
    items = _all_findings(findings)
    shown = 0
    for item in items[:5]:
        lines = -(-(len(item["title"]) + len(item["text"]) + 2) // 108)
        budget -= 15 * lines + 7
        if budget < (0 if shown + 1 == len(items) else 18):
            break
        shown += 1
    return items[:shown], items[shown:]


def summary(payload, findings=None):
    """La hoja «Estado al cierre de {mes}», o `None` sin el estado de la flota."""
    if not has_layout3(payload):
        return None
    meta = payload.get("meta") or {}
    base = executive_summary_v3(payload, findings)
    sites = habilitation_rows(payload)
    states = state_counts(sites)
    by_key = {s["key"]: s["count"] for s in states}
    tone, text = _verdict(sites, meta.get("cutoff"), bool(by_key.get("partial")))
    cards = []
    for card in base["cards"]:
        name, note = _CARD_NAMES.get(card["key"], (card["name"], card["note"]))
        cards.append({**card, "name": name, "note": note.replace("faena", "CC")})
    actions = action_rows(payload)
    recommendations = payload.get("recommendations") or []
    open_period = meta.get("in_progress") or meta.get("early_cutoff")
    shown_actions = base["actions"][:MAX_ACTIONS]
    shown_findings, more_findings = _sheet_two_findings(
        shown_actions, recommendations[:MAX_RECOMMENDATIONS], cards, findings
    )
    return {
        "title": f"Estado al {fmt_date(meta.get('cutoff'))}"
        if open_period
        else f"Estado al cierre de {month_name(meta.get('period'))}",
        "tone": tone,
        "symbol": SYMBOL[tone] if tone != "warning" else "▲",
        "verdict": text,
        "cause_line": base["cause_line"],
        "cards": cards,
        "states": states,
        "actions": [
            {
                **a,
                "owner_role": a["owner_role"].replace(
                    "Administrador de contrato", "Adm. de contrato"
                ),
            }
            for a in shown_actions
        ],
        "actions_more": max(len(actions) - MAX_ACTIONS, 0),
        "recommendations": recommendations[:MAX_RECOMMENDATIONS],
        "recommendations_more": max(len(recommendations) - MAX_RECOMMENDATIONS, 0),
        "findings": {"items": shown_findings, "more": len(more_findings)},
        "findings_more": more_findings,
    }


# -- Sección 2: drones vinculados y compromisos -----------------------------------------


def link_rows(payload):
    """G2: por CC con operación, los drones vinculados partidos en cuatro. `rest` son los
    vinculados que no están en la flota que este informe evalúa."""
    linked = payload.get("linked_drones") or {}
    by_code = {}
    for row in (payload.get("fleet_status") or {}).get("rows") or []:
        by_code.setdefault(row.get("cost_centre"), []).append(row)
    out = []
    for centre in payload.get("cost_centres") or []:
        code = centre.get("code")
        total = linked.get(code, 0)
        fleet = by_code.get(code, [])
        if not total and not fleet:
            continue
        can = sum(1 for r in fleet if can_operate_row(r))
        down = sum(1 for r in fleet if r.get("reasons"))
        out.append(
            {
                "code": code,
                "linked": total,
                "can": can,
                "unnamed": len(fleet) - can - down,
                "down": down,
                "rest": max(total - len(fleet), 0),
            }
        )
    return out


def outside_links(payload):
    """Los CC sin operación que tienen drones vinculados: `[(código, n)]`."""
    operating = {row.get("code") for row in payload.get("cost_centres") or []}
    return sorted(
        (code, n)
        for code, n in (payload.get("linked_drones") or {}).items()
        if n and code not in operating
    )


#: Líneas de un CC que van juntas; uno con más se parte en bloques con «continuación».
NAMED_LINES = 12
NAMED_HEAD_PX = 76
NAMED_SITE_PX = 26
NAMED_LINE_PX = 20


def named_blocks(payload):
    """Un bloque por CC: cuántos drones tiene y a cuáles se les pidió permiso."""
    sites = payload.get("site_drones")
    if not sites:
        return []
    operating = {row.get("code") for row in payload.get("cost_centres") or []}
    out = []
    for code, site in sites.items():
        rows = named_drones.lines(sites, code)
        for start in range(0, len(rows) or 1, NAMED_LINES):
            out.append(
                {
                    "kind": "named",
                    "code": code,
                    "count": len(site["drones"]),
                    "operating": code in operating,
                    "part": bool(start),
                    "lines": rows[start : start + NAMED_LINES],
                }
            )
    return out


def _named_px(block):
    total = NAMED_SITE_PX
    for line in block["lines"]:
        if line["state"] == "elsewhere":
            text = ", ".join(f"{r} en {', '.join(p)}" for r, p in line["drones"])
        else:
            text = ", ".join(line["aircraft"])
        total += NAMED_LINE_PX + 15 * (max(len(text) - 1, 0) // 58)
    return total


def _section_two_blocks(payload):
    linked = payload.get("linked_drones") or {}
    blocks = habilitation_blocks(payload)
    for block in blocks:
        if block["kind"] == "site":
            block["linked"] = linked.get(block["code"], 0)
    extra = named_blocks(payload)
    links = link_rows(payload)
    has_rest = any(row["rest"] for row in links)
    extra += [{"kind": "links", "has_rest": has_rest, **row} for row in links]
    outside = outside_links(payload)
    if outside:
        extra.append({"kind": "links", "outside": outside})
    commitments = payload.get("commitments") or {}
    against = month_name(commitments.get("against"))
    extra += [
        {"kind": "commit", "against": against, **row}
        for row in commitments.get("rows") or []
    ]
    seen = set()
    for block in extra:
        block["head"] = block["kind"] not in seen
        seen.add(block["kind"])
    return blocks + extra


def _unit_px(block):
    title = block.get("head") or block.get("repeat_head")
    kind = block["kind"]
    if kind == "site":
        base = hab_unit_px(block) - hab_site_px(block)
        return base + hab_site_px(block, HAB_PILL_AREA_PX)
    if kind == "named":
        return _named_px(block) + (NAMED_HEAD_PX if title else 0)
    if kind == "links":
        row = LINK_OUTSIDE_PX if block.get("outside") else LINK_ROW_PX
        return row + (LINK_HEAD_PX if title else 0)
    if kind == "commit":
        lines = max(1, -(-len(block.get("issue") or "") // 60))
        return COMMIT_ROW_PX + 14 * (lines - 1) + (COMMIT_HEAD_PX if title else 0)
    return hab_unit_px(block)


# -- Sección 3: la carta Gantt ----------------------------------------------------------


def gantt_rows(payload):
    """G3: una fila por CC con permiso vigente: sus permisos por fecha de vencimiento."""
    try:
        cutoff = date.fromisoformat((payload.get("meta") or {}).get("cutoff"))
    except (TypeError, ValueError):
        return []
    by_code = {}
    for row in payload.get("permits") or []:
        if (
            row.get("in_force")
            and row.get("in_operation", True)
            and row.get("valid_until")
        ):
            by_code.setdefault(row["cost_centre"], []).append(row)
    out = []
    for code, rows in by_code.items():
        permits = sorted(
            (
                {
                    "folio": row["folio"],
                    "until": row["valid_until"],
                    "days": (date.fromisoformat(row["valid_until"]) - cutoff).days,
                    "band": row.get("band") or "nominal",
                }
                for row in rows
            ),
            key=lambda p: (p["days"], p["folio"]),
        )
        out.append({"code": code, "permits": permits})
    return sorted(out, key=lambda r: (r["permits"][0]["days"], r["code"]))


def gantt_row_px(row):
    return 6 + 15 * max(1, -(-len(row["permits"]) // 2))


def gantt_px(rows):
    return 44 + sum(gantt_row_px(row) for row in rows)


_PERMIT_BLOCK_ROWS = {
    "outside": V2_OUTSIDE_ROW_PX,
    "awaiting": V2_AWAITING_ROW_PX,
    "filed": V2_AWAITING_ROW_PX,
    "upcoming": V2_AWAITING_ROW_PX,
    "lapsed": V2_LAPSED_ROW_PX,
}


def _permit_units(payload, groups):
    rows = gantt_rows(payload)
    units = [
        {
            "kind": "gantt",
            "rows": rows[i : i + GANTT_ROWS],
            "cutoff": (payload.get("meta") or {}).get("cutoff"),
        }
        for i in range(0, len(rows), GANTT_ROWS)
    ] or [{"kind": "gantt", "rows": [], "cutoff": None}]
    for kind in _PERMIT_BLOCK_ROWS:
        if groups.get(kind):
            units.append({"kind": kind, "rows": groups[kind]})
    return units + [{"kind": "concentration"}, {"kind": "observation"}]


def _permit_px(unit, note_px):
    kind = unit["kind"]
    if kind == "gantt":
        return gantt_px(unit["rows"]) + V2_SECTION_GAP_PX
    if kind == "concentration":
        return V3_CONCENTRATION_PX
    if kind == "observation":
        return note_px
    return (
        V2_BLOCK_TITLE_PX
        + _PERMIT_BLOCK_ROWS[kind] * len(unit["rows"])
        + V2_SECTION_GAP_PX
    )


# -- Cierre del año y Anexo C -----------------------------------------------------------


def year_view(payload):
    """La sección «Cierre del año»: las series como tabla y los CC repartidos en hojas."""
    year = payload.get("year_close")
    if not year:
        return None
    months = year["months"]
    rows = []
    for key, label in SERIES:
        values = [m["values"].get(key) for m in months]
        top = max((v for v in values if v is not None), default=0)
        rows.append(
            {
                "label": label,
                "cells": [
                    {
                        "value": value,
                        "width": 0
                        if value is None or not top
                        else round(44 * value / top, 1),
                        "missing": months[i]["source"] == "missing",
                    }
                    for i, value in enumerate(values)
                ],
            }
        )
    sites = [
        {**s, "width": round(300 * s["days"] / year["days_total"], 1)}
        for s in year["permit_days"]
    ]
    return {
        **year,
        "columns": [
            {**m, "name": month_name(m["period"]).capitalize()} for m in months
        ],
        "missing": [
            month_name(m["period"]) for m in months if m["source"] == "missing"
        ],
        "series": rows,
        "sheets": [
            {"sites": sites[i : i + YEAR_SITES_PER_SHEET], "first": i == 0}
            for i in range(0, len(sites), YEAR_SITES_PER_SHEET)
        ]
        or [{"sites": [], "first": True}],
    }


def _annex_blocks(payload, findings=()):
    recommendations = payload.get("recommendations") or []
    blocks = [
        {"kind": "how", "px": 190},
        {"kind": "rules", "px": 56 + 17 * len(RULES) + 20},
    ]
    for number, item in enumerate(
        recommendations[MAX_RECOMMENDATIONS:], MAX_RECOMMENDATIONS + 1
    ):
        lines = -(-len(item["text"]) // 100)
        first = number == MAX_RECOMMENDATIONS + 1
        blocks.append(
            {
                "kind": "rec",
                "number": number,
                "head": first,
                "px": 6 + 16 * lines + (34 if first else 0),
                **item,
            }
        )
    more = (summary(payload, findings) or {}).get("findings_more") or []
    for index, item in enumerate(more):
        lines = -(-(len(item["title"]) + len(item["text"]) + 2) // 100)
        blocks.append(
            {
                **item,
                "kind": "finding",
                "head": not index,
                "px": 6 + 16 * lines + (34 if not index else 0),
            }
        )
    return blocks


# -- El documento -----------------------------------------------------------------------


def compose(payload, context, groups, period_note="", findings=()):
    """El contexto de reparto del diseño 5 a partir del que armó el diseño 3 (`context`)."""
    from .groups import register_rows

    flow = _Flow()
    info = habilitation_info(payload)
    blocks = _section_two_blocks(payload)
    hab = []
    if blocks:
        hab = flow.add(
            "reporting/v5/_habilitation.html",
            lambda top: hab_sheets(blocks, first_top=top, estimate=_unit_px),
            V3_HAB_FIRST_TOP_PX,
            V3_HAB_CONTINUATION_TOP_PX,
            lambda sheet: sum(_unit_px(block) for block in sheet["rows"]),
            rows=2,
        )
        _numbered(hab)
        for sheet in hab:
            sheet["info"] = info

    units = _permit_units(payload, groups)
    note_px = observation_px(period_note)
    permits = flow.add(
        "reporting/v5/_permits.html",
        lambda top: sheets_for(
            units,
            closing_px=0,
            estimate=lambda unit: _permit_px(unit, note_px),
            first_top=top,
            continuation_top=V3_PERMITS_TOP_PX,
            safety=V2_SAFETY_PX,
        ),
        V3_PERMITS_TOP_PX,
        V3_PERMITS_TOP_PX,
        lambda sheet: sum(_permit_px(unit, note_px) for unit in sheet["rows"]),
    )
    _numbered(permits)
    for sheet in permits:
        sheet["summary"] = groups

    plan_old = None if context["annex_structure"] else flow.fixed("plan")

    manual = context["manual_sheets"]
    for sheet in manual:
        sheet["flow_page"] = flow.fixed("manual", sheet)

    fleet = []
    incidents = incident_blocks(payload)
    if incidents:
        fleet = flow.add(
            "reporting/v3/_page8_incidents.html",
            lambda top: fleet_sheets(incidents, first_top=top),
            V2_FLEET_FIRST_TOP_PX,
            V2_CONTINUATION_TOP_PX,
            lambda sheet: sum(fleet_unit_px(block) for block in sheet["rows"]),
        )
        _numbered(fleet)

    year = year_view(payload)
    year_sheets = []
    if year:
        for sheet in year["sheets"]:
            sheet["flow_page"] = flow.fixed("year", sheet)
            year_sheets.append(sheet)

    roster = []
    rows = register_rows(payload)
    if rows:
        roster = flow.add(
            "reporting/v3/_page_roster.html",
            lambda top: sheets_for(
                rows,
                closing_px=V2_ROSTER_NOTE_PX,
                estimate=roster_row_px_v3,
                first_top=top,
                continuation_top=V2_ROSTER_CONTINUATION_TOP_PX,
                safety=V2_SAFETY_PX,
            ),
            V2_ROSTER_FIRST_TOP_PX,
            V2_ROSTER_CONTINUATION_TOP_PX,
            lambda sheet: (
                sum(roster_row_px_v3(row) for row in sheet["rows"])
                + (V2_ROSTER_NOTE_PX if sheet["last"] else 0)
            ),
            rows=ROSTER_MIN_ROWS,
        )
        _numbered(roster)
        for sheet in roster:
            sheet["total"] = len(rows)
            sheet["has_outside"] = any(not r.get("in_operation") for r in sheet["rows"])

    plan_annex = None
    if context["annex_structure"] and context["plan_page"]:
        plan_annex = flow.fixed("plan_annex")

    # Anexo C (o B cuando ya no hay plan: las letras no dejan huecos).
    letter = "C" if plan_annex else "B"
    how = sheets_for(
        _annex_blocks(payload, findings),
        closing_px=0,
        estimate=lambda block: block["px"],
        first_top=170,
        continuation_top=170,
        safety=V2_SAFETY_PX,
    )
    _numbered(how)
    for sheet in how:
        sheet["flow_page"] = flow.fixed("how", sheet)

    for number, page in enumerate(flow.pages, 3):  # 1 portada, 2 estado
        page["page"] = number
    for sheet in [*hab, *permits, *manual, *fleet, *year_sheets, *roster, *how]:
        sheet["page"] = sheet["flow_page"]["page"]
    plan = plan_old or plan_annex

    return {
        **context,
        "flow_pages": flow.pages,
        "hab_sheets": hab,
        "permit_sheets": permits,
        "fleet_sheets": fleet,
        "roster_sheets": roster,
        "how_sheets": how,
        "year": year,
        "year_number": year_section_number(payload) if year else None,
        "how_letter": letter,
        "rules": RULES,
        "plan_page": plan["page"] if plan else None,
        "total_pages": 2 + len(flow.pages),
    }
