"""Compliance status report: on-screen plus CSV / XLSX / DOCX exports.

Follows the Workboard report pattern (same freeze-panes/auto-filter XLSX and
controlled-template DOCX), and reads its numbers from apps.compliance.reports
so the screen, the spreadsheet and the executive email cannot disagree.
"""

from datetime import datetime, timedelta

from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.utils.translation import gettext_lazy as _lazy
from django.views.generic import TemplateView, View

from apps.core.exports import display_value
from apps.core.tenancy import scope_queryset_to_visible_tenants
from apps.core.views import ModelViewPermissionRequiredMixin, lookup_by_pk
from apps.registry.models import CostCenter
from apps.reporting.export import (
    CSV_TYPE,
    DOCX_TYPE,
    XLSX_TYPE,
    Table,
    cost_center_filter,
    dated_filename,
    download,
    to_csv,
    to_docx,
    to_xlsx,
)
from apps.registry.selectors import cost_center_universe, universe_sentence
from .digest import BUCKETS
from .models import Document, DocumentType
from .reports import (
    ALERT_HEADERS,
    COST_CENTER_HEADERS,
    alert_rows,
    build_compliance_report,
    compare_periods,
    compliance_conclusion,
    cost_center_rows,
    latest_snapshot_before,
    pending_items,
    pending_summary,
    previous_period,
    totals_from_snapshot,
)

FILENAME_STEM = "aerocontrol-cumplimiento"


def _parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class ComplianceReportMixin(ModelViewPermissionRequiredMixin):
    """Resolves the shared filters, kept in the URL like the other reports."""

    model = Document
    permission_action = "view"

    def _filters(self, request):
        # Same timezone as the report's own period bounds; see reports.py.
        end = _parse_date(request.GET.get("end")) or timezone.localdate()
        start = _parse_date(request.GET.get("start")) or (end - timedelta(days=30))
        cost_center = cost_center_filter(request.GET, request.user)
        doc_type = None
        if request.GET.get("doc_type"):
            doc_type = lookup_by_pk(
                DocumentType.objects.filter(is_active=True), request.GET["doc_type"]
            )
        return start, end, cost_center, doc_type

    def report_for(self, request):
        start, end, cost_center, doc_type = self._filters(request)
        return build_compliance_report(
            start=start,
            end=end,
            cost_center=cost_center,
            doc_type=doc_type,
            user=request.user,
        )

    def sheet_for(self, request, report, comparison, snapshot):
        """LV-524: lo que abre la hoja: la conclusión y qué hay que resolver."""
        _start, _end, cost_center, doc_type = self._filters(request)
        previous = None
        if snapshot is not None:
            previous = next(
                row["previous"] for row in comparison if row.get("key") == "expired"
            )
        items = pending_items(request.user, cost_center, doc_type)
        return {
            "conclusion": compliance_conclusion(report, previous),
            "pending": pending_summary(report, items),
        }

    def report_and_comparison_for(self, request):
        """R6.4: the current report plus the same current-vs-previous-period
        reading the executive email already sends -- so the web page and the
        inbox tell the same story about the same numbers instead of the web
        page only showing the raw counters.

        R7.7: when a stored snapshot exists from before the period, the
        documentary counters of "previous" come from **it** instead of from a
        recomputation. Without that substitution those three counters are
        always evaluated "as of today" whatever period is asked for, so the
        comparison could only ever read "no change" -- the finding R6.4
        documented and left open. The resolution stats keep coming from the
        recomputed report, because those *do* honour start/end correctly.

        Degrades on purpose: no snapshot (fresh install, or the job never ran)
        means the previous behaviour, not an error.
        """
        start, end, cost_center, doc_type = self._filters(request)
        current = build_compliance_report(
            start=start,
            end=end,
            cost_center=cost_center,
            doc_type=doc_type,
            user=request.user,
        )
        prev_start, prev_end = previous_period(start, end)
        previous = build_compliance_report(
            start=prev_start,
            end=prev_end,
            cost_center=cost_center,
            doc_type=doc_type,
            user=request.user,
        )
        snapshot = None
        # A doc_type filter narrows the report in a way the snapshot does not
        # record (snapshots are unfiltered), so comparing against one would be
        # apples to oranges. Only substitute when the view is unfiltered by type.
        if doc_type is None:
            snapshot = latest_snapshot_before(
                start, cost_center=cost_center, user=request.user
            )
        if snapshot is not None:
            previous["totals"] = totals_from_snapshot(snapshot)
        return current, compare_periods(current, previous), snapshot


class ComplianceReportView(ComplianceReportMixin, TemplateView):
    template_name = "compliance/report.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        report, comparison, snapshot = self.report_and_comparison_for(self.request)
        context.update(
            report=report,
            comparison=comparison,
            sheet=self.sheet_for(self.request, report, comparison, snapshot),
            # R7.7: the template says *where* the comparison baseline came
            # from. "Compared with the previous period" is misleading when
            # there is no history and both sides are the same instant.
            comparison_baseline=snapshot,
            # LV-355 F2: las cifras de permisos son **de hoy** (`permit_counts(today)`),
            # y el informe mensual cuenta al corte: la etiqueta lo dice (S7).
            permits_as_of=_("as of %(date)s")
            % {"date": report["generated_on"].strftime("%d-%m-%Y")},
            # LV-355 F2 (S10): el universo de la tabla por faena.
            universe=universe_sentence(cost_center_universe(self.request.user)),
            title=_("Compliance status report"),
            cost_centers=scope_queryset_to_visible_tenants(
                CostCenter.objects.filter(is_active=True), self.request.user
            ).order_by("code"),
            document_types=DocumentType.objects.filter(is_active=True).order_by("name"),
            filter_params=self.request.GET,
            export_query=self.request.GET.urlencode(),
        )
        return context


def _summary_sentence(report):
    """La frase de resumen del PDF y del Word: una sola, con el acumulado a 30 días.

    LV-523: «14 de 18 documentos están al día», no «documentos vigentes están al
    día» (vigente y al día son lo mismo, y la frase lo decía dos veces); el
    porcentaje con coma decimal y el vencimiento como la suma de los tres tramos.
    """
    totals = report["totals"]
    return _(
        "%(valid)s of %(total)s documents are up to date (%(pct)s%%). "
        "%(expired)s expired, %(due)s expiring within %(horizon)s days."
    ) % {
        "valid": totals["valid"],
        "total": totals["total"],
        "pct": display_value(totals["valid_pct"]),
        "expired": totals["expired"],
        "due": totals["due_horizon"],
        "horizon": report["horizon_days"],
    }


def _total_row(report):
    totals = report["totals"]
    return (
        _("TOTAL"),
        "",
        "—" if totals["drones"] is None else totals["drones"],
        totals["total"],
        totals["valid"],
        totals["valid_pct"],
        totals["expired"],
        totals["due_7"],
        totals["due_15"],
        totals["due_30"],
    )


PENDING_HEADERS = (
    _lazy("Status"),
    _lazy("Record"),
    _lazy("What it is"),
    _lazy("Cost center"),
    _lazy("Expired / expires"),
)


def _drones_label(count):
    return ngettext("linked drone", "linked drones", count or 0)


def _figures(report):
    """Las cuatro cifras de la primera hoja: `[(valor, rótulo)]`."""
    totals = report["totals"]
    if totals["total"]:
        up_to_date = _("%(valid)s of %(total)s") % {
            "valid": totals["valid"],
            "total": totals["total"],
        }
        share = _("up to date (%(pct)s%%)") % {
            "pct": display_value(totals["valid_pct"])
        }
    else:
        up_to_date, share = _("No data"), _("up to date")
    drones = totals["drones"]
    return [
        (up_to_date, share),
        (
            str(totals["expired"]),
            ngettext("expired item", "expired items", totals["expired"]),
        ),
        (
            str(totals["due_horizon"]),
            _("expire within %(days)s days") % {"days": report["horizon_days"]},
        ),
        ("—" if drones is None else str(drones), _drones_label(drones)),
    ]


def _pending_rows(sheet):
    return [
        [row["status"], row["record"], row["what"], row["code"], row["date"]]
        for row in sheet["pending"]["rows"]
    ]


def _more_text(sheet):
    more = sheet["pending"]["more"]
    return _("and %(more)s more.") % {"more": more} if more else ""


def _summary_table(report):
    return Table(
        headers=tuple(COST_CENTER_HEADERS),
        rows=tuple(cost_center_rows(report)),
        sheet="Resumen",
        footer=_total_row(report),
    )


def _alerts_table(report):
    return Table(
        headers=tuple(ALERT_HEADERS),
        rows=tuple(alert_rows(report)),
        sheet="Alertas abiertas",
        heading=_("Open alerts"),
    )


class ComplianceReportCsvView(ComplianceReportMixin, View):
    def get(self, request):
        report = self.report_for(request)
        content = to_csv(
            [_summary_table(report), _alerts_table(report)],
            preamble=[
                [_("Compliance status report")],
                [_("Generated"), report["generated_on"].isoformat()],
            ],
        )
        return download(
            content,
            CSV_TYPE,
            dated_filename(FILENAME_STEM, report["generated_on"], "csv"),
        )


class ComplianceReportXlsxView(ComplianceReportMixin, View):
    def get(self, request):
        report = self.report_for(request)
        content = to_xlsx([_summary_table(report), _alerts_table(report)])
        return download(
            content,
            XLSX_TYPE,
            dated_filename(FILENAME_STEM, report["generated_on"], "xlsx"),
        )


def build_report_workbook_bytes(report):
    """XLSX bytes for a prepared report, for attaching to the executive email."""
    return to_xlsx(
        [
            Table(
                headers=tuple(COST_CENTER_HEADERS),
                rows=tuple(cost_center_rows(report)),
                sheet="Resumen",
            )
        ]
    )


class ComplianceReportDocxView(ComplianceReportMixin, View):
    def get(self, request):
        report, comparison, snapshot = self.report_and_comparison_for(request)
        sheet = self.sheet_for(request, report, comparison, snapshot)
        conclusion = sheet["conclusion"]
        period = report["period"]
        resolution = report["resolution"]
        blocks = [
            (
                "paragraph",
                _("Period analysed: %(start)s to %(end)s")
                % {
                    "start": display_value(period["start"]),
                    "end": display_value(period["end"]),
                },
            ),
            ("heading", conclusion["headline"]),
            ("paragraph", _summary_sentence(report)),
            (
                "paragraph",
                " · ".join(f"{value} {label}" for value, label in _figures(report)),
            ),
            ("heading", _("What to resolve")),
            (
                (
                    "table",
                    Table(
                        headers=tuple(str(h) for h in PENDING_HEADERS),
                        rows=tuple(_pending_rows(sheet)),
                    ),
                )
                if sheet["pending"]["rows"]
                else ("paragraph", _("Nothing expired or about to expire."))
            ),
            *([("paragraph", _more_text(sheet))] if _more_text(sheet) else []),
            ("heading", _("By cost center")),
            (
                "table",
                Table(
                    headers=tuple(COST_CENTER_HEADERS),
                    rows=tuple(cost_center_rows(report)),
                ),
            ),
            ("heading", _("Alert resolution in the period")),
            (
                "paragraph",
                _("%(count)s alerts resolved, %(days)s days on average.")
                % {
                    "count": resolution["resolved_count"],
                    "days": display_value(resolution["avg_days"]),
                }
                if resolution["resolved_count"]
                else _("No alerts were resolved in this period."),
            ),
            ("heading", _("Open alerts")),
            (
                ("table", _alerts_table(report))
                if report["open_alerts"]
                else ("paragraph", _("No open alerts."))
            ),
        ]
        from apps.core.pdf import derived_reference

        # LV-523 (R8): membrete (logo, referencia y corte) y número de página, como el PDF.
        content = to_docx(
            _("AeroControl — Compliance status report"),
            blocks,
            as_of=report["generated_on"],
            reference=derived_reference("CUM", report["generated_on"]),
        )
        return download(
            content,
            DOCX_TYPE,
            dated_filename(FILENAME_STEM, report["generated_on"], "docx"),
        )


class ComplianceReportPdfView(ComplianceReportMixin, View):
    """R6.4: a printable, one-file report -- CSV/XLSX/DOCX all need the
    receiving app installed; a PDF opens the same everywhere and is what
    ISO auditors expect to be handed. Built with reportlab (pure Python,
    no system package like Cairo/Pango or wkhtmltopdf on the Ubuntu VM
    deploy) rather than rendering the HTML template.

    LV-144: wears the corporate letterhead from `apps.core.pdf`. The furniture
    changed -- logo, brand palette, footer, "page X of Y" -- and the content did
    not, bar one deletion: the body's own "Generated:" line went, because the
    letterhead now prints that date on *every* page and two of them on page one
    reads like a bug."""

    def get(self, request):
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, Spacer

        from apps.core import pdf as corepdf

        report, comparison, snapshot = self.report_and_comparison_for(request)
        sheet = self.sheet_for(request, report, comparison, snapshot)
        conclusion = sheet["conclusion"]
        styles = corepdf.executive_stylesheet()
        title = str(_("AeroControl — Compliance status report"))
        letterhead = corepdf.Letterhead(
            title=title, reference=corepdf.derived_reference("CUM")
        )
        elements = [
            Paragraph(title, styles["Title"]),
            Paragraph(
                str(_("Period analysed: %(start)s to %(end)s"))
                % {
                    "start": display_value(report["period"]["start"]),
                    "end": display_value(report["period"]["end"]),
                },
                styles["Normal"],
            ),
            Spacer(1, 0.2 * inch),
        ]

        def add_table(heading, headers, rows, empty_message, weights, right, extra=()):
            """LV-523 (R1): `grid_table` fija los anchos sobre el ancho útil y
            envuelve el texto; antes `Table(data)` dejaba que la tabla por faena
            midiera lo que pidiera su contenido y se saliera de la hoja."""
            elements.append(Paragraph(str(heading), styles["Heading2"]))
            if rows:
                elements.append(
                    corepdf.grid_table(
                        headers,
                        rows,
                        styles,
                        weights=weights,
                        extra=extra,
                        right=right,
                    )
                )
            else:
                elements.append(Paragraph(str(empty_message), styles["Normal"]))
            elements.append(Spacer(1, 0.25 * inch))

        # LV-524: conclusión, cifras y acciones en la primera hoja.
        elements.append(Paragraph(escape(conclusion["headline"]), styles["Heading2"]))
        elements.append(
            Paragraph(escape(str(_summary_sentence(report))), styles["Normal"])
        )
        elements.append(Spacer(1, 0.12 * inch))
        figures = _figures(report)
        elements.append(corepdf.figure_row(figures, styles))
        elements.append(Spacer(1, 0.2 * inch))

        add_table(
            _("What to resolve"),
            [str(h) for h in PENDING_HEADERS],
            _pending_rows(sheet),
            _("Nothing expired or about to expire."),
            weights=[62, 150, 140, 62, 70],
            right={4},
        )
        if _more_text(sheet):
            elements.append(Paragraph(escape(_more_text(sheet)), styles["Normal"]))

        # LV-144: the last four columns of COST_CENTER_HEADERS *are* the
        # digest's buckets, in the digest's own order, so each is tinted with
        # the colour its dates already carry on the dashboard -- a "3" under
        # Vencidos reads red on paper too. Derived from BUCKETS rather than
        # written as 5..8: a fifth bucket adds a fifth column, and
        # `test_lv144_report_pdf_letterhead` pins the alignment so the
        # derivation cannot quietly tint the wrong columns.
        centers = cost_center_rows(report)
        bucket_keys = [key for key, _bound in BUCKETS]
        first_bucket_column = len(COST_CENTER_HEADERS) - len(bucket_keys)
        add_table(
            _("By cost center"),
            COST_CENTER_HEADERS,
            centers,
            _("No cost centers to report."),
            # Código, nombre, drones, documentos, vigentes, % vigentes, vencidos y tramos.
            weights=[52, 94, 58, 62, 48, 48, 50, 44, 44, 46],
            right=set(range(2, len(COST_CENTER_HEADERS))),
            extra=corepdf.urgency_commands(
                (
                    key,
                    (first_bucket_column + offset, 1),
                    (first_bucket_column + offset, len(centers)),
                )
                for offset, key in enumerate(bucket_keys)
            ),
        )

        add_table(
            _("Compared with the previous period"),
            [_("KPI"), _("This period"), _("Change"), _("Previous period")],
            # LV-523 (R4): la variación ya viene escrita (`0`, `+2`, `−1`) y no pasa
            # por `neutralize`: un PDF no ejecuta fórmulas, y el apóstrofo salía impreso.
            [
                [row["label"], row["current"], row["delta_text"], row["previous"]]
                for row in comparison
            ],
            _("No comparison available."),
            weights=[200, 80, 80, 90],
            right={1, 2, 3},
        )
        resolution = report["resolution"]
        elements.append(
            Paragraph(str(_("Alert resolution in the period")), styles["Heading2"])
        )
        if resolution["resolved_count"]:
            elements.append(
                Paragraph(
                    str(_("%(count)s alerts resolved, %(days)s days on average."))
                    % {
                        "count": resolution["resolved_count"],
                        "days": display_value(resolution["avg_days"]),
                    },
                    styles["Normal"],
                )
            )
        else:
            elements.append(
                Paragraph(
                    str(_("No alerts were resolved in this period.")), styles["Normal"]
                )
            )
        elements.append(Spacer(1, 0.25 * inch))

        add_table(
            _("Open alerts"),
            ALERT_HEADERS,
            alert_rows(report),
            _("No open alerts."),
            weights=[150, 70, 150, 60, 60],
            right={3, 4},
        )

        # LV-524: un espaciador al final basta para abrir una hoja en blanco.
        while isinstance(elements[-1], Spacer):
            elements.pop()

        return corepdf.pdf_response(
            elements,
            letterhead,
            dated_filename(FILENAME_STEM, report["generated_on"], "pdf"),
        )
