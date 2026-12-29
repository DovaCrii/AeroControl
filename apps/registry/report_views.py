"""Fleet and personnel roster: on-screen plus PDF / XLSX / CSV (LV-145).

Same shape as the compliance report next door -- a mixin that resolves the
filters from the query string, one view per output, and every number read from
a single data module (`catastro.py`) so the four cannot disagree.

The PDF wears the corporate letterhead from LV-144; this is the report that
letterhead was built shared for.
"""

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy
from django.views.generic import TemplateView, View

from apps.compliance.digest import bucket_for
from reportlab.lib.pagesizes import A4, landscape

from apps.core import pdf as corepdf
from apps.core.exports import display_value
from apps.core.views import ModelPermissionRequiredMixin
from apps.reporting.export import (
    CSV_TYPE,
    XLSX_TYPE,
    Table,
    cost_center_filter,
    dated_filename,
    download,
    to_csv,
    to_xlsx,
)
from apps.core.tenancy import scope_queryset_to_visible_tenants
from .catastro import (
    AIRCRAFT_CENTRED,
    AIRCRAFT_EXPIRY_COLUMN,
    AIRCRAFT_HEADERS,
    OPERATOR_CENTRED,
    OPERATOR_EXPIRY_COLUMN,
    OPERATOR_HEADERS,
    CatastroFilters,
    aircraft_expiries,
    aircraft_rows,
    build_catastro,
    closing_total,
    conclusion,
    contract_rows,
    contract_table,
    figures,
    pending,
    pending_table,
    CONTRACT_HEADERS,
    operator_expiries,
    operator_rows,
    totals_sentence,
)
from .models import Aircraft, CostCenter
from .selectors import cost_center_universe, universe_sentence

FILENAME_STEM = "aerocontrol-catastro"
PENDING_HEADERS = (
    _lazy("Status"),
    _lazy("Record"),
    _lazy("What it is"),
    _lazy("Cost center"),
    _lazy("Expired / expires"),
)

# LV-167: **horizontal** (LV-355 F2: A4, el único papel de los informes). Con la columna de vigencia la flota pasa a nueve
# columnas, y en vertical (525.6 pt útiles) la matrícula y el número de serie se
# cortaban -- justo los dos datos con los que se identifica una aeronave. En
# horizontal hay 755.5 pt útiles en A4 (705.6 en Carta), y los anchos se reparten a mano en vez de dejarlos a las
# partes iguales de reportlab: "Año" necesita 34 pt y "Modelo" ciento doce, y con
# columnas iguales la página se gasta en las cortas y las largas cortan a tres
# líneas.
# Ancho útil de A4 horizontal: 841.89 pt menos los dos márgenes laterales de la
# cabecera única (pps.core.pdf.SIDE_MARGIN, 43.2 pt). Las proporciones son las que
# LV-167 eligió a mano; sólo se escalan para llenar la hoja.
# LV-523: los anchos son **pesos**; `apps.core.pdf.grid_table` los reparte sobre el
# ancho útil real de la hoja, así que ya no hay una constante de ancho que mantener
# aquí.
# Anchos ya ajustados al ancho útil de la hoja apaisada (suman el marco: lo vigila
# `test_the_roster_tables_fill_the_a4_landscape_frame`).
AIRCRAFT_COL_WIDTHS = corepdf.fit_widths(
    [72, 58, 112, 74, 112, 34, 66, 60, 117.6], landscape(A4)
)
OPERATOR_COL_WIDTHS = corepdf.fit_widths([190, 100, 100, 130, 85, 100.6], landscape(A4))
# Lo que `CondPageBreak` exige libre bajo el título de una tabla: el título, el
# encabezado y un par de filas.
FIRST_ROWS_SPACE = 90


class CatastroMixin(ModelPermissionRequiredMixin):
    """Requires **both** view permissions, because the report has two halves.

    `ModelPermissionRequiredMixin` derives a single permission from `model` and
    `permission_action`; this document carries a fleet table and a personnel
    table, and someone holding `view_aircraft` without `view_operator` must not
    be handed the personnel one. `PermissionRequiredMixin` requires *all* of
    what `get_permission_required` returns, and the mixin already brings the
    right `handle_no_permission` (anonymous to the login page, authenticated
    without the permission to a 403).
    """

    # Kept for the mixin's contract and for anyone reading the class; the
    # permission tuple below is what actually gates the view.
    model = Aircraft
    permission_action = "view"

    def get_permission_required(self):
        return ("registry.view_aircraft", "registry.view_operator")

    def filters_for(self, request):
        cost_center = cost_center_filter(request.GET, request.user)
        # An unknown status is "no status filter", not an empty roster: the value
        # comes from a query string, and a stale bookmark should not answer
        # "you have no aircraft".
        status = request.GET.get("status", "")
        if status not in {code for code, _label in Aircraft.STATUS_CHOICES}:
            status = ""
        return CatastroFilters(
            cost_center=cost_center,
            status=status,
            include_terminal=request.GET.get("include_terminal") == "1",
            include_archived=request.GET.get("include_archived") == "1",
        )

    def catastro_for(self, request):
        return build_catastro(request.user, self.filters_for(request))

    def sheet_for(self, request, catastro):
        """LV-524: lo que abre la hoja (conclusión, cifras, acciones, por faena)."""
        contracts = contract_rows(request.user, catastro)
        todo = pending(catastro)
        return {
            "conclusion": conclusion(catastro, todo),
            "figures": figures(catastro, contracts, todo),
            "pending": todo,
            "contracts": contracts,
        }


def display_rows(rows):
    return [[display_value(cell) for cell in row] for row in rows]


class CatastroReportView(CatastroMixin, TemplateView):
    template_name = "registry/catastro.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        catastro = self.catastro_for(self.request)
        context.update(
            catastro=catastro,
            sheet=self.sheet_for(self.request, catastro),
            # Object and row side by side: the cells come from the same
            # `*_rows` the PDF prints, so the screen and the paper cannot drift
            # apart, while the object still supplies the link to the ficha.
            # LV-523: las filas traen la fecha como `date`; la pantalla la escribe DD-MM-AAAA.
            aircraft_table=list(
                zip(catastro["aircraft"], display_rows(aircraft_rows(catastro)))
            ),
            operator_table=list(
                zip(catastro["operators"], display_rows(operator_rows(catastro)))
            ),
            aircraft_headers=AIRCRAFT_HEADERS,
            operator_headers=OPERATOR_HEADERS,
            aircraft_centred=AIRCRAFT_CENTRED,
            operator_centred=OPERATOR_CENTRED,
            sentences=totals_sentence(catastro),
            closing=closing_total(catastro),
            # LV-355 F2 (S10): el universo, bajo cada tabla.
            universe=universe_sentence(cost_center_universe(self.request.user)),
            title=_("Fleet and personnel roster"),
            cost_centers=scope_queryset_to_visible_tenants(
                CostCenter.objects.filter(is_active=True), self.request.user
            ).order_by("code"),
            statuses=Aircraft.STATUS_CHOICES,
            filter_params=self.request.GET,
            export_query=self.request.GET.urlencode(),
        )
        return context


class CatastroReportPdfView(CatastroMixin, View):
    def get(self, request):
        from django.utils.html import escape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import CondPageBreak, PageBreak, Paragraph, Spacer

        catastro = self.catastro_for(request)
        sheet = self.sheet_for(request, catastro)
        page = landscape(A4)
        styles = corepdf.executive_stylesheet()
        title = str(_("AeroControl — Fleet and personnel roster"))
        letterhead = corepdf.Letterhead(
            title=title,
            reference=corepdf.derived_reference("CAT", catastro["as_of"]),
            generated_on=catastro["as_of"],
        )

        def urgency(expiries, column):
            """El color de urgencia de la celda de vigencia, fila por fila.

            LV-167: **la misma escala que el panel y el digest** -- una fecha
            ámbar en pantalla es ámbar en el papel. El tramo lo calcula acá con
            `bucket_for`, que es el dueño de los cortes, y `catastro.py` sólo
            entrega las fechas: que el padrón importara `apps.compliance` para
            colorear una celda sería atarlo al cumplimiento por el color.

            Un nulo **no entra en ningún tramo** y por lo tanto no se pinta: es
            la lección de `LV-29`, un nulo es "nunca se ingresó" y no "vigente".

            Y acá se ve por qué `urgency_commands` toma **rangos**: esto pinta
            una celda por fila (cada fila tiene su fecha y su tramo), mientras el
            informe de cumplimiento pinta columnas enteras. Cualquiera de las dos
            orientaciones fijada en el helper habría tenido que reescribirse.
            """
            today = catastro["as_of"]
            return corepdf.urgency_commands(
                (bucket_for(expiry, today), (column, index), (column, index))
                for index, expiry in enumerate(expiries, start=1)
                if expiry is not None
            )

        def table(headers, rows, widths, empty_message, extra=(), right=()):
            """`grid_table`: celdas `Paragraph` (el texto largo envuelve), anchos fijos
            sobre el ancho útil de la hoja y **sin `neutralize`** (LV-523, R4: un
            PDF no ejecuta fórmulas, y un apóstrofo impreso es ruido)."""
            if not rows:
                return Paragraph(escape(str(empty_message)), styles["Normal"])
            return corepdf.grid_table(
                headers,
                rows,
                styles,
                weights=widths,
                pagesize=page,
                extra=extra,
                right=right,
            )

        # LV-523 (R7): el título de cada tabla **no se pega a la tabla entera**
        # (`keepWithNext` del estilo), porque una tabla que cabe en una hoja pero no
        # en lo que queda de la primera se iba entera a la segunda y la primera
        # quedaba con dos líneas. Aquí el título sólo exige sitio para él y para las
        # primeras filas (`CondPageBreak`): la tabla empieza donde hay lugar y sigue
        # en la hoja siguiente con su encabezado repetido.
        flowing = ParagraphStyle("HeadingFlowing", parent=styles["Heading2"])
        flowing.keepWithNext = 0

        def heading(text):
            return [
                CondPageBreak(FIRST_ROWS_SPACE),
                Paragraph(escape(str(text)), flowing),
            ]

        elements = [Paragraph(escape(title), styles["Title"])]
        for sentence in totals_sentence(catastro):
            elements.append(Paragraph(escape(str(sentence)), styles["Normal"]))
        elements.append(Spacer(1, 8))

        # LV-524: la primera hoja lleva conclusión, cifras y acciones; las listas
        # completas empiezan en la siguiente.
        opening = sheet["conclusion"]
        elements.append(Paragraph(escape(str(opening["headline"])), styles["Heading2"]))
        if opening["detail"]:
            elements.append(Paragraph(escape(str(opening["detail"])), styles["Normal"]))
        elements.append(Spacer(1, 6))
        elements.append(corepdf.figure_row(sheet["figures"], styles, page))
        elements.extend(heading(_("What to resolve")))
        todo = sheet["pending"]
        elements.append(
            table(
                [str(h) for h in PENDING_HEADERS],
                pending_table(todo),
                [62, 170, 100, 70, 80],
                _("Nothing expired or about to expire."),
                right={4},
            )
        )
        if todo["more"]:
            elements.append(
                Paragraph(
                    escape(_("and %(more)s more.") % {"more": todo["more"]}),
                    styles["Normal"],
                )
            )
        elements.extend(heading(_("By cost center")))
        elements.append(
            table(
                [str(h) for h in CONTRACT_HEADERS],
                contract_table(sheet["contracts"]),
                [60, 250, 80, 80],
                _("No cost centers to report."),
                right={2, 3},
            )
        )
        elements.append(PageBreak())

        # Escaped like every other Paragraph, catalog string or not: an "&" in a
        # translation is the same crash as an "&" in a manufacturer name.
        elements.extend(heading(_("Fleet")))
        elements.append(
            table(
                AIRCRAFT_HEADERS,
                aircraft_rows(catastro),
                AIRCRAFT_COL_WIDTHS,
                _("No aircraft registered."),
                urgency(aircraft_expiries(catastro), AIRCRAFT_EXPIRY_COLUMN),
                right={5, AIRCRAFT_EXPIRY_COLUMN},
            )
        )
        # LV-164 (pedido del usuario, 2026-08-27): el personal arranca en hoja
        # nueva. Son dos padrones de cosas distintas, y en un documento que se
        # entrega cada tabla se lee —y se fotocopia, y se firma— por separado.
        # El título no queda huérfano al pie (`CondPageBreak`); el salto es la
        # decisión editorial, no el parche.
        elements.append(PageBreak())
        elements.extend(heading(_("Personnel")))
        elements.append(
            table(
                OPERATOR_HEADERS,
                operator_rows(catastro),
                OPERATOR_COL_WIDTHS,
                _("No operators registered."),
                urgency(operator_expiries(catastro), OPERATOR_EXPIRY_COLUMN),
                right={OPERATOR_EXPIRY_COLUMN},
            )
        )

        # LV-172: el total de cierre, al final del documento y no sólo en el
        # encabezado. Con la flota y el personal ocupando varias páginas, quien
        # recibe el catastro termina de leer a varias páginas del número que lo
        # resume -- y es al final donde se comprueba que no se cortó nada. Va en
        # negrita, que es lo que lo separa de las notas al pie de cada tabla.
        elements.append(Spacer(1, 12))
        elements.append(
            Paragraph(
                f"<b>{escape(str(closing_total(catastro)))}</b>", styles["Normal"]
            )
        )

        # LV-167: horizontal. Ver el comentario de los anchos: con nueve columnas
        # la vertical cortaba la matrícula y el número de serie.
        return corepdf.pdf_response(
            elements,
            letterhead,
            dated_filename(FILENAME_STEM, catastro["as_of"], "pdf"),
            pagesize=page,
        )


def _tables(catastro, contracts):
    return [
        Table(
            headers=tuple(AIRCRAFT_HEADERS),
            rows=tuple(aircraft_rows(catastro)),
            sheet="Flota",
            heading=_("Fleet"),
        ),
        Table(
            headers=tuple(OPERATOR_HEADERS),
            rows=tuple(operator_rows(catastro)),
            sheet="Personal",
            heading=_("Personnel"),
        ),
        Table(
            headers=tuple(CONTRACT_HEADERS),
            rows=tuple(contract_table(contracts)),
            sheet="Por faena",
            heading=_("By cost center"),
        ),
    ]


class CatastroReportXlsxView(CatastroMixin, View):
    def get(self, request):
        catastro = self.catastro_for(request)
        content = to_xlsx(
            _tables(catastro, contract_rows(request.user, catastro)),
            preamble=[str(s) for s in totals_sentence(catastro)],
        )
        return download(
            content,
            XLSX_TYPE,
            dated_filename(FILENAME_STEM, catastro["as_of"], "xlsx"),
        )


class CatastroReportCsvView(CatastroMixin, View):
    def get(self, request):
        catastro = self.catastro_for(request)
        content = to_csv(
            _tables(catastro, contract_rows(request.user, catastro)),
            preamble=[[_("Fleet and personnel roster")]]
            + [[sentence] for sentence in totals_sentence(catastro, iso=True)],
            trailing_blank=True,
        )
        return download(
            content,
            CSV_TYPE,
            dated_filename(FILENAME_STEM, catastro["as_of"], "csv"),
        )
