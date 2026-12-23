"""LV-525: el reparto del diseño 4 — las secciones del 3, una a continuación de otra.

El diseño 3 abre una hoja por sección, así que casi todas quedan a medio llenar. Aquí cada
sección empieza donde terminó la anterior **si cabe su primera unidad**, y sigue en las hojas
que haga falta con el mismo reparto (y las mismas alturas medidas) de `pagination.py`. No
cambia ninguna cifra ni el dibujo de las secciones: se reusan sus plantillas
(`templatetags/report_flow.py`). La portada, el resumen, el Manual y el plan conservan su
hoja propia.

Todas las alturas son estimaciones por exceso: el cuerpo de la hoja recorta lo que no cabe
(`overflow: hidden`), así que un error tiene que dejar aire y nunca faltar.
`test_lv525_layout4.py` lo mide en Edge.
"""

from .pagination import (
    FOOTER_TOP_PX,
    V2_CONTINUATION_TOP_PX,
    V2_FLEET_FIRST_TOP_PX,
    V2_ROSTER_CONTINUATION_TOP_PX,
    V2_ROSTER_FIRST_TOP_PX,
    V2_ROSTER_NOTE_PX,
    V2_SAFETY_PX,
    V3_HAB_CONTINUATION_TOP_PX,
    V3_HAB_FIRST_TOP_PX,
    V3_PERMITS_TOP_PX,
    fleet_sheets,
    fleet_unit_px,
    hab_sheets,
    hab_unit_px,
    observation_px,
    permit_sheets_v3,
    permit_unit_px_v3,
    roster_row_px_v3,
    sheets_for,
)

#: Dónde empieza el cuerpo de una hoja (medido en Edge: 82 px).
BODY_TOP_PX = 82
#: La separación entre dos secciones de la misma hoja y la nota de fuente que cierra cada una.
SEGMENT_GAP_PX = 22
SEGMENT_NOTE_PX = 40
#: Lo que una sección que empieza a media hoja tiene que meter, como poco, para partirse.
ROSTER_MIN_ROWS = 3


class _Flow:
    """Las hojas que se van armando. `open` es la hoja donde todavía cabe otra sección."""

    def __init__(self):
        self.pages = []
        self.open = None

    def fixed(self, kind, sheet=None):
        """Una hoja propia: nada se le pega detrás."""
        self.pages.append({"kind": kind, "sheet": sheet})
        self.open = None
        return self.pages[-1]

    def add(self, template, paginate, default_top, continuation_top, height, rows=1):
        """Agrega una sección. `paginate(first_top)` la reparte; `height(sheet)` suma lo que
        ocupan sus unidades. Devuelve las hojas de la sección, cada una con su `flow_page`.

        Sólo se pega a la hoja anterior si así **ahorra una hoja**: partir una tabla para
        dejar el mismo número de páginas no llena nada y la hace más difícil de leer."""
        page, sheets = self.open, None
        if page is not None:
            top = page["used"] + SEGMENT_GAP_PX + default_top - BODY_TOP_PX
            sheets = paginate(top)
            head = sheets[0]
            fits = top + height(head) + V2_SAFETY_PX <= FOOTER_TOP_PX
            # Una tabla no se deja empezada con una o dos filas sueltas al pie.
            stub = len(sheets) > 1 and len(head["rows"]) < rows
            alone = len(paginate(default_top))
            sheets = paginate(top)  # el reparto marca sus bloques: se deja el de `top`
            head = sheets[0]
            saves = len(sheets) - 1 < alone
            if not (fits and saves) or stub:
                page, sheets = None, None
        if sheets is None:
            sheets, top = paginate(default_top), default_top
        for index, sheet in enumerate(sheets):
            if index or page is None:
                page = {"kind": "flow", "segments": []}
                self.pages.append(page)
            page["segments"].append({"template": template, "sheet": sheet})
            start = top if index == 0 else continuation_top
            page["used"] = start + height(sheet) + SEGMENT_NOTE_PX
            sheet["flow_page"] = page
        self.open = page
        return sheets


def _numbered(sheets):
    for index, sheet in enumerate(sheets, 1):
        sheet["index"], sheet["of"] = index, len(sheets)


def compose(payload, context, groups, period_note=""):
    """El contexto de reparto del diseño 4 a partir del que armó el diseño 3 (`context`)."""
    from .fleet_sheet import habilitation_blocks, habilitation_info, incident_blocks
    from .groups import register_rows
    from .templatetags.report_svg import strip_height

    flow = _Flow()

    info = habilitation_info(payload)
    blocks = habilitation_blocks(payload)
    hab = []
    if blocks:
        hab = flow.add(
            "reporting/v3/_page3_habilitation.html",
            lambda top: hab_sheets(blocks, first_top=top),
            V3_HAB_FIRST_TOP_PX,
            V3_HAB_CONTINUATION_TOP_PX,
            lambda sheet: sum(hab_unit_px(block) for block in sheet["rows"]),
            rows=2,
        )
        _numbered(hab)
        for sheet in hab:
            sheet["info"] = info

    strip = strip_height(groups["operating"])
    note_px = observation_px(period_note)
    permits = flow.add(
        "reporting/v3/_page4_permits.html",
        lambda top: permit_sheets_v3(groups, period_note, strip, first_top=top),
        V3_PERMITS_TOP_PX,
        V3_PERMITS_TOP_PX,
        lambda sheet: sum(
            permit_unit_px_v3(unit, strip, note_px) for unit in sheet["rows"]
        ),
    )
    _numbered(permits)
    for number, sheet in enumerate(permits, 1):
        sheet.update(summary=groups, strip_uid=f"strip-{number}")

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
            sheet["has_outside"] = any(
                not row.get("in_operation") for row in sheet["rows"]
            )

    plan_annex = None
    if context["annex_structure"] and context["plan_page"]:
        plan_annex = flow.fixed("plan_annex")

    for number, page in enumerate(flow.pages, 3):  # 1 portada, 2 resumen
        page["page"] = number
    for sheet in [*hab, *permits, *manual, *fleet, *roster]:
        sheet["page"] = sheet["flow_page"]["page"]
    plan = plan_old or plan_annex

    return {
        **context,
        "flow_pages": flow.pages,
        "hab_sheets": hab,
        "permit_sheets": permits,
        "fleet_sheets": fleet,
        "roster_sheets": roster,
        "plan_page": plan["page"] if plan else None,
        "total_pages": 2 + len(flow.pages),
    }
