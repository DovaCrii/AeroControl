"""R3: el informe mensual RPA, visible dentro de la aplicación.

Una sola pantalla que dibuja las cinco hojas A4 del documento emitido. Sirve dos
casos y **dice cuál está mirando**:

- **Un `ReportRun` congelado** del período: se dibuja su `payload` tal como
  quedó guardado. Es lo que hace posible que un informe de agosto siga diciendo
  en diciembre lo que decía en agosto.
- **Sin informe congelado**: se construye el payload al vuelo y se rotula como
  vista previa. Congelar y aprobar es `R5`; verlo no depende de eso.

⚠️ **La distinción se declara en la pantalla y no es cosmética.** Un borrador
que alguien imprima y firme creyéndolo emitido es el peor resultado posible de
esta vista, y la diferencia entre uno y otro no se ve en el papel: las mismas
cinco páginas, las mismas cifras. Por eso el aviso va arriba y fuera de la
impresión.
"""

import re
from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.formats import date_format
from django.utils.translation import gettext as _, ngettext
from django.views.generic import TemplateView, View

from apps.core.audit import add_audit_sibling, set_audit_context
from apps.core.dates import parse_safe_month
from apps.core.views import (
    ModelPermissionRequiredMixin,
    ModelViewPermissionRequiredMixin,
)
from apps.reporting.brief import brief_sheet
from apps.reporting.builder import build, month_bounds
from apps.reporting.checks import grouped_pre_issue_warnings
from apps.reporting.fleet_sheet import manual_section_number
from apps.reporting.forms import (
    FINDING_TEXT_MAX,
    ActionFormSet,
    CorrectionForm,
    EarlyFreezeForm,
    FindingFormSet,
    PeriodNoteForm,
)
from apps.reporting.models import ReportRun
from apps.reporting.stages import report_stages
from apps.reporting.summary import executive_summary, executive_summary_v2

# Cuatro dígitos de año y dos de mes, exactos. Partir por el guion y confiar en
# `int()` acepta `26-8` y devuelve **el año 26**: un informe fechado dieciocho
# siglos atrás, con su portada y su código, y sin nada que avise. Un formato que
# se ensancha en silencio es peor que uno que rechaza.
PERIOD = re.compile(r"^(\d{4})-(\d{2})$")


def previous_month(today):
    """El mes cerrado anterior a `today`.

    Es el período por defecto porque un informe mensual describe un mes
    terminado: abrir la pantalla el 2 de septiembre y encontrar septiembre a
    medio correr invita a leer como cierre lo que todavía se está moviendo.
    """
    first, _last = month_bounds(today)
    return date.fromordinal(first.toordinal() - 1).replace(day=1)


def parse_period(raw, today):
    """`?period=YYYY-MM` → el primer día de ese mes.

    Una cadena que no es un mes cae al período por defecto en vez de reventar:
    el parámetro llega de un `<input type="month">` y de enlaces pegados a mano,
    y un 500 por un mes mal escrito no le dice nada a nadie.
    """
    match = PERIOD.match(raw or "")
    if not match:
        return previous_month(today)
    # Mes 00 o 13, o un año que desborda la aritmética de meses (0001, 9999).
    return parse_safe_month(raw) or previous_month(today)


class MonthlyReportView(ModelViewPermissionRequiredMixin, TemplateView):
    """Las cinco hojas del informe del período pedido.

    Lectura pura: ni congela, ni aprueba, ni escribe nada. El permiso es el de
    ver el informe (`reporting.view_reportrun`) y no un `LoginRequiredMixin` a
    secas, como manda el contrato de permisos de `AGENTS.md` para toda vista de
    lectura — y acá pesa más que en otras: la pantalla nombra faenas, cifras de
    cobertura y el estado de habilitación de cada una.
    """

    template_name = "reporting/monthly_report.html"
    model = ReportRun

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        period = parse_period(self.request.GET.get("period"), today)
        # Sin `?revision=`, la última del período. LV-531: las anteriores se abren con
        # su número, de sólo lectura, dibujadas desde su payload (sin recalcular).
        runs = list(ReportRun.objects.filter(period=period).order_by("-revision"))
        requested = self.request.GET.get("revision")
        if requested is None:
            run = runs[0] if runs else None
        else:
            run = next((r for r in runs if str(r.revision) == requested), None)
            if run is None:
                raise Http404(_("This period has no such revision."))
        is_latest = bool(run) and run.pk == runs[0].pk
        # LV-640: en el panel van primero la emitida vigente, el borrador abierto y la que
        # se está mirando; el resto es historial. Sin consultas nuevas.
        in_force = next(
            (r for r in runs if r.status == ReportRun.STATUS_APPROVED), None
        )
        draft = next((r for r in runs if r.status == ReportRun.STATUS_DRAFT), None)
        revisions_main = list(dict.fromkeys(r for r in (in_force, draft, run) if r))
        revisions_replaced = [r for r in runs if r not in revisions_main]
        if run:
            payload, missing = run.payload, run.missing_fields
        else:
            payload, missing = build(period)

        context.update(
            {
                "run": run,
                "revisions": runs,
                "revision_query": "" if requested is None else f"&revision={requested}",
                "revisions_main": revisions_main,
                "revisions_replaced": revisions_replaced,
                # La emitida que vale: la aprobada (no hay más de una sin reemplazar).
                "in_force_run": in_force,
                # LV-531: lo congelado que nunca se aprobó, sea o no la primera emisión,
                # en el papel sería idéntico a lo emitido: se marca «BORRADOR».
                "unissued": bool(run)
                and run.approved_at is None
                and run.status != ReportRun.STATUS_APPROVED,
                "payload": payload,
                "missing_fields": missing,
                "period_date": period,
                # Las fechas del payload vienen en ISO porque el payload es
                # JSON. Se convierten **desde el payload** y no desde la base:
                # un informe congelado tiene que fechar lo que congeló, no lo
                # que la consulta devolvería hoy.
                "cutoff_date": _iso(payload.get("meta", {}).get("cutoff")),
                "covers_from": _iso(
                    payload.get("meta", {}).get("covers", {}).get("from")
                ),
                "covers_to": _iso(payload.get("meta", {}).get("covers", {}).get("to")),
                "revision_label": (
                    _("Revision %(number)s") % {"number": run.revision}
                    if run
                    else _("Draft")
                ),
            }
        )
        # LV-378: la observación escrita ocupa lo que ocupa su texto; el diseño 2 lo
        # descuenta del techo de la última hoja de permisos.
        context.update(
            self._sheets(
                payload,
                run.period_note if run else "",
                run.manual_note if run else "",
                run.findings if run else [],
            )
        )
        # LV-260: la hoja ejecutiva, calculada del payload y no de la base.
        context["summary"] = executive_summary(payload)
        # LV-378: la del diseño 2 (se dibuja con `meta.layout == 2`); LV-473: el diseño 3
        # trae la suya, que suma lo de «Faenas que pueden volar hoy».
        layout = (payload.get("meta") or {}).get("layout") or 1
        if layout == 2:
            context["summary_v2"] = executive_summary_v2(payload)
        elif layout >= 3:
            # LV-474: la hoja 2 en pirámide invertida; los hallazgos escritos (que no
            # viven en el payload) entran ya recortados para que la hoja no desborde.
            from .summary import executive_summary_v3

            context["summary_v3"] = executive_summary_v3(
                payload, run.findings if run else []
            )
        # LV-265: lo que conviene mirar antes de emitir, sólo en pantalla.
        previous = ReportRun.previous_month_run(period)
        grouped = grouped_pre_issue_warnings(payload, run, previous)
        context["warnings"] = [text for _group, text, _target in grouped]
        # LV-528: las etapas del borrador y lo que falta para aprobar, sólo en pantalla.
        _first, end = month_bounds(period)
        context["freeze_available_from"] = end if end > today else None
        context["stages"] = report_stages(
            run, grouped, len(context["missing_fields"] or [])
        )
        # LV-375: el botón del corte anticipado sólo existe donde la vía lo acepta.
        context["can_issue_early"] = self._can_issue_early(period, run, today)
        # LV-531: la corrección, sólo sobre la última revisión aprobada de un mes cerrado.
        context["can_correct"] = (
            is_latest
            and run.status == ReportRun.STATUS_APPROVED
            and end <= today
            and self.request.user.has_perms(ReportRevisionCreate.PERMISSIONS)
        )
        return context

    def _can_issue_early(self, period, run, today):
        """Mes en curso (con días por delante), sin informe o con un anticipado en
        borrador, y quien mira tiene el permiso propio. Sin permiso no se dibuja, pero
        la vista de destino lo vuelve a exigir: esto es sólo la cortesía."""
        _first, end = month_bounds(period)
        if not (period == today.replace(day=1) and today < end):
            return False
        if run is not None and not (run.is_early_cutoff and run.is_editable):
            return False
        return self.request.user.has_perm("reporting.issue_early_reportrun")

    @staticmethod
    def _sheets(payload, period_note="", manual_note="", findings=()):
        """El reparto de las tablas en hojas, y la numeración del documento.

        ⚠️ **La numeración se asigna acá, en un solo lugar.** Antes cada plantilla
        de página traía su número escrito a mano (`page=3`) y el pie decía
        «de 5» literal — cierto para el informe emitido de agosto, y falso en
        cuanto la tabla necesita una hoja más. Dos sitios decidiendo la
        numeración es cómo un documento termina con dos hojas numeradas igual.

        Las hojas fijas son cuatro —portada, resumen, y las dos últimas— y en
        medio van tantas como pidan los permisos.
        """
        from .pagination import CLOSING_PX, ROW_BASE_PX, row_px, sheets_for

        permits = payload.get("permits") or []
        in_force = [row for row in permits if row.get("in_force")]
        not_in_force = [row for row in permits if not row.get("in_force")]
        # ⚠️ LV-378: **«en trámite» es `requested`, no «todo lo que no está
        # vigente».** `awaiting` era lo segundo, así que un permiso aprobado cuya
        # vigencia ya pasó y que nadie cerró se imprimía como «Solicitudes en
        # trámite · En proceso» —una afirmación falsa en un papel firmado—. Va a
        # su propio bloque, «Vencidos sin cerrar». Para un payload sin esos
        # permisos (todos los emitidos hasta hoy) el resultado es idéntico.
        awaiting = [row for row in not_in_force if row.get("status") == "requested"]
        lapsed = [row for row in not_in_force if row.get("status") != "requested"]
        # El bloque de "en trámite" cierra la sección junto a la observación y la
        # leyenda, así que su alto se descuenta del techo de la última hoja: si
        # no, cinco solicitudes en trámite volverían a empujar el cierre fuera.
        # Se mide fila por fila como las otras, más su rótulo, que ocupa una
        # escasa.
        closing = CLOSING_PX + sum(row_px(row) for row in awaiting)
        if awaiting:
            closing += ROW_BASE_PX
        closing += sum(row_px(row) for row in lapsed)
        if lapsed:
            closing += ROW_BASE_PX

        first_permit_page = 3
        # LV-378: los informes de diseño 2 reparten **faenas**, no permisos, con su
        # propio estimador de alto (medido en el navegador). Los emitidos antes
        # siguen repartiéndose como siempre.
        layout = (payload.get("meta") or {}).get("layout") or 1
        if layout >= 3:
            # LV-473: el diseño 3 reemplaza permisos por faena, cobertura y flota por la
            # sección «Habilitación por Centro de Costo» (hoja 3 en adelante).
            return MonthlyReportView._sheets_v3(
                payload, period_note, manual_note, findings
            )
        if layout >= 2:
            permit_sheets = MonthlyReportView._permit_sheets_v2(
                payload, first_permit_page, period_note
            )
        else:
            permit_sheets = sheets_for(in_force, closing_px=closing)
            for offset, sheet in enumerate(permit_sheets):
                sheet["page"] = first_permit_page + offset
                # `index`/`of` son de la **sección**, no del documento: el rótulo
                # de la tabla dice "hoja 2 de 3 de la sección" mientras el pie
                # dice "Página 4 de 6". Son dos cuentas distintas y confundirlas
                # es cómo alguien cree que le falta media sección.
                sheet["index"] = offset + 1
                sheet["of"] = len(permit_sheets)
                # El total de la sección, repetido en cada hoja: es lo que vuelve
                # detectable un recorte (ver la advertencia de `pagination.py`).
                sheet["total"] = len(in_force)
                # Las solicitudes en trámite van en la última hoja de la sección,
                # que es donde el documento emitido las tenía.
                sheet["awaiting"] = awaiting if sheet["last"] else []
                sheet["lapsed"] = lapsed if sheet["last"] else []
        after = first_permit_page + len(permit_sheets)
        # LV-260: el plan compacto comparte hoja con la cobertura cuando los dos
        # bloques caben, medidos (`pagination.plan_fits_with_coverage`). Si no,
        # el plan va a su hoja — igual de compacto.
        from .pagination import plan_fits_with_coverage

        plan = payload.get("plan") or {}
        matrix_rows = len((plan.get("matrix") or {}).get("rows") or []) or 4
        if layout >= 2:
            return MonthlyReportView._tail_v2(
                payload, permit_sheets, after, matrix_rows, manual_note
            )
        plan_joins = plan_fits_with_coverage(
            len(payload.get("cost_centres") or []), matrix_rows
        )
        coverage_page = after
        plan_page = None if plan_joins else after + 1
        last_fixed = coverage_page if plan_joins else plan_page

        # LV-248: el anexo con la nómina, que la tabla de permisos dejó de listar.
        # Vigentes y en trámite, en el mismo orden que la sección 2, para que un
        # folio se encuentre en las dos hojas en la misma posición. Sin ningún
        # nombre cargado no se emite: una hoja anexa de puros guiones le diría al
        # lector que falta algo que nunca existió.
        from .pagination import ROSTER_FIRST_ROW_TOP_PX, roster_row_px

        roster = in_force + not_in_force
        roster_sheets = []
        if any(row.get("operators") for row in roster):
            roster_sheets = sheets_for(
                roster,
                closing_px=0,
                estimate=roster_row_px,
                first_top=ROSTER_FIRST_ROW_TOP_PX,
            )
            for offset, sheet in enumerate(roster_sheets):
                sheet["page"] = last_fixed + 1 + offset
                sheet["index"] = offset + 1
                sheet["of"] = len(roster_sheets)
                sheet["total"] = len(roster)
        return {
            "permit_sheets": permit_sheets,
            "coverage_page": coverage_page,
            "plan_page": plan_page,
            "plan_joins_coverage": plan_joins,
            "coverage_section": "coverage_plan" if plan_joins else "coverage",
            "roster_sheets": roster_sheets,
            "total_pages": last_fixed + len(roster_sheets),
        }

    @staticmethod
    def _sheets_v3(payload, period_note="", manual_note="", findings=()):
        """LV-473: el reparto y la numeración del diseño 3.

        Portada, resumen (hoja 2), **sección 2 «Habilitación por Centro de Costo»**
        (`hab_sheets`), sección 3 «Vencimientos y trámites» (`permit_sheets`), el Manual si el
        payload lo trae, los incidentes, el Anexo A (registro permiso a permiso) y, hasta
        `REPORT_PLAN_ANNEX_UNTIL` (LV-478), el Anexo B (plan de normalización). La numeración
        de secciones no tiene huecos: 1, 2, 3, 4 (Manual, si hay) y la de incidentes.
        """
        from .fleet_sheet import habilitation_blocks, habilitation_info
        from .groups import permit_groups
        from .pagination import hab_sheets, permit_sheets_v3
        from .templatetags.report_svg import strip_height

        first_page = 3
        hab = hab_sheets(habilitation_blocks(payload), first_page=first_page)
        info = habilitation_info(payload)
        for sheet in hab:
            sheet["info"] = info

        groups = permit_groups(payload)
        permit_sheets = permit_sheets_v3(
            groups, period_note, strip_height(groups["operating"])
        )
        permits_first = first_page + len(hab)
        for offset, sheet in enumerate(permit_sheets):
            sheet["page"] = permits_first + offset
            sheet["index"] = offset + 1
            sheet["of"] = len(permit_sheets)
            sheet["summary"] = groups
            sheet["strip_uid"] = f"strip-{offset + 1}"

        plan = payload.get("plan") or {}
        matrix_rows = len((plan.get("matrix") or {}).get("rows") or []) or 4
        context = MonthlyReportView._tail_v2(
            payload,
            permit_sheets,
            permits_first + len(permit_sheets),
            matrix_rows,
            manual_note,
            layout3=True,
        )
        context["hab_sheets"] = hab
        if ((payload.get("meta") or {}).get("layout") or 1) >= 5:
            from .v5 import compose as compose_v5

            return compose_v5(payload, context, groups, period_note, findings)
        if ((payload.get("meta") or {}).get("layout") or 1) >= 4:
            # LV-525: el diseño 4 reparte las mismas secciones sin abrir una hoja por cada una.
            from .flow import compose

            return compose(payload, context, groups, period_note)
        return context

    @staticmethod
    def _tail_v2(
        payload, permit_sheets, after, matrix_rows, manual_note="", layout3=False
    ):
        """LV-378: la cobertura, el plan y el anexo del diseño 2.

        Misma lógica que la de siempre —el plan compacto comparte hoja con la cobertura
        si caben, medidos— con las alturas **del diseño 2** (letra de 8,5 pt, barra
        apilada y bloque de faenas sin operación) y el anexo «registro permiso a
        permiso», que lista todos los permisos con su N° DGAC y sus operadores.
        """
        from .fleet_sheet import annex_structure
        from .groups import register_rows
        from .pagination import (
            V2_ROSTER_CONTINUATION_TOP_PX,
            V2_ROSTER_FIRST_TOP_PX,
            V2_ROSTER_NOTE_PX,
            V2_SAFETY_PX,
            plan_fits_with_coverage_v2,
            roster_row_px_v2,
            roster_row_px_v3,
            sheets_for,
        )

        outside = [
            row
            for row in payload.get("outside_centres") or []
            # LV-459 (A6): también las que sólo tienen trámites o un aprobado que
            # aún no empieza: la línea «+ Sin operación» las dibuja.
            if row.get("permits_in_force")
            or row.get("permits_awaiting")
            or row.get("permits_not_started")
        ]
        annexed = layout3 and annex_structure(payload)
        if annexed:
            # LV-473: no hay hoja de cobertura. LV-478: el plan ya no es la hoja `after`:
            # es el Anexo B, la última hoja del documento (se numera al final, más abajo).
            plan_joins, coverage_page, plan_page = False, None, None
            last_fixed = after - 1
        elif layout3:
            # LV-473: los informes de diseño 3 anteriores a `REPORT_PLAN_ANNEX_FROM` (ya
            # emitidos) conservan el plan como sección 4, siempre en su hoja, `after`.
            plan_joins, coverage_page, plan_page = False, None, after
            last_fixed = plan_page
        else:
            plan_joins = plan_fits_with_coverage_v2(
                len(payload.get("cost_centres") or []), matrix_rows, len(outside)
            )
            coverage_page = after
            plan_page = None if plan_joins else after + 1
            last_fixed = coverage_page if plan_joins else plan_page

        # LV-445: la sección del Manual (Act. 19) va después del plan (diseño 3: de los permisos) y antes del anexo,
        # y **sólo si el payload congelado trae la llave `manual`**: los informes
        # emitidos antes no la traen y conservan su paginación y sus hojas.
        manual_sheets = []
        if payload.get("manual"):
            from .pagination import (
                FOOTER_TOP_PX,
                V2_CONTINUATION_TOP_PX,
                V2_MANUAL_FIRST_TOP_PX,
                manual_closing_px,
                manual_row_px,
            )

            manual_rows = (payload["manual"].get("missions") or {}).get("rows") or []
            # Primero sólo la tabla; después se mira si lo que la cierra cabe debajo
            # de la última fila. Si no cabe, va a una hoja propia **sin filas**: es
            # mejor que dejar una sola faena huérfana en una hoja de continuación
            # sólo para arrastrar el cierre.
            manual_sheets = sheets_for(
                manual_rows,
                closing_px=0,
                estimate=manual_row_px,
                first_top=V2_MANUAL_FIRST_TOP_PX,
                continuation_top=V2_CONTINUATION_TOP_PX,
                safety=V2_SAFETY_PX,
            )
            gaps = len((payload["manual"].get("inspections") or {}).get("gaps") or [])
            tail = manual_sheets[-1]
            used = (
                V2_MANUAL_FIRST_TOP_PX
                if len(manual_sheets) == 1
                else V2_CONTINUATION_TOP_PX
            ) + sum(manual_row_px(row) for row in tail["rows"])
            if (
                used + manual_closing_px(manual_note, gaps) + V2_SAFETY_PX
                > FOOTER_TOP_PX
            ):
                tail["last"] = False
                manual_sheets.append({"rows": [], "first": False, "last": True})
            for offset, sheet in enumerate(manual_sheets):
                sheet["page"] = last_fixed + 1 + offset
                sheet["index"] = offset + 1
                sheet["of"] = len(manual_sheets)
                sheet["total"] = len(manual_rows)
            last_fixed += len(manual_sheets)

        # LV-464: la sección 6 (flota al corte e incidentes), después del Manual y antes
        # del anexo, **sólo si el payload trae las llaves de LV-463** y hay algo que
        # decir (un equipo fuera de servicio o un incidente): sin eso no hay hoja y los
        # informes emitidos antes conservan su paginación.
        from .fleet_sheet import fleet_blocks, incident_blocks, plan_annex_printed
        from .pagination import fleet_sheets

        # LV-473: en el diseño 3 la flota ya está en la sección 2; esta hoja sólo trae los
        # incidentes (y los registrados tarde).
        blocks = incident_blocks(payload) if layout3 else fleet_blocks(payload)
        fleet_sheets_v2 = fleet_sheets(blocks, first_page=last_fixed + 1)
        last_fixed += len(fleet_sheets_v2)

        # El anexo lista **todos** los permisos (vigentes, en trámite y vencidos sin
        # cerrar), con o sin operadores: es el registro, y su total declarado es el de
        # la invariante I8.
        rows = register_rows(payload)
        roster_sheets = sheets_for(
            rows,
            closing_px=V2_ROSTER_NOTE_PX,  # la nota de debajo de la tabla
            estimate=roster_row_px_v3 if layout3 else roster_row_px_v2,
            first_top=V2_ROSTER_FIRST_TOP_PX,
            continuation_top=V2_ROSTER_CONTINUATION_TOP_PX,
            safety=V2_SAFETY_PX,
        )
        for offset, sheet in enumerate(roster_sheets):
            # LV-475: la nota del ○ sólo si la hoja trae una faena sin operación (la misma
            # condición con la que la plantilla dibuja el ○).
            sheet["has_outside"] = any(
                not row.get("in_operation") for row in sheet["rows"]
            )
            sheet["page"] = last_fixed + 1 + offset
            sheet["index"] = offset + 1
            sheet["of"] = len(roster_sheets)
            sheet["total"] = len(rows)
        total_pages = last_fixed + (len(roster_sheets) if rows else 0)
        if annexed and plan_annex_printed(payload):
            # LV-478: el Anexo B (el plan de normalización) cierra el documento, después del
            # Anexo A. Con el período fuera de `REPORT_PLAN_ANNEX_UNTIL` no hay hoja.
            total_pages += 1
            plan_page = total_pages
        return {
            "permit_sheets": permit_sheets,
            "coverage_page": coverage_page,
            "plan_page": plan_page,
            "plan_joins_coverage": plan_joins,
            "coverage_section": "coverage_plan_v2" if plan_joins else "coverage_v2",
            "manual_sheets": manual_sheets,
            "fleet_sheets": fleet_sheets_v2,
            "roster_sheets": roster_sheets if rows else [],
            "total_pages": total_pages,
            "annex_structure": annexed,
        }

    @staticmethod
    def _permit_sheets_v2(payload, first_page, period_note=""):
        """LV-378: las hojas de la sección 2 del diseño 2, repartidas por **faena**.

        La unidad que no se parte es la faena (su cabecera, sus sublíneas y sus
        folios), con el alto que estima `pagination.group_px`; el cierre de la última
        hoja descuenta lo que va debajo (sin operación, en trámite, vencidos sin
        cerrar y la observación). La tira de vencimientos —que ocupa la parte alta
        de la primera hoja— ya está en `V2_FIRST_TOP_PX`.

        Cada hoja trae el resumen de **toda** la sección (`summary`): el rótulo
        declara los totales en cada una, que es lo que vuelve detectable un recorte
        (`overflow: hidden` recorta en silencio) junto con la invariante I8.
        """
        from .groups import permit_groups
        from .pagination import (
            V2_CONTINUATION_TOP_PX,
            V2_SAFETY_PX,
            closing_px_v2,
            group_px,
            sheets_for,
            v2_first_top_px,
        )
        from .templatetags.report_svg import strip_height

        groups = permit_groups(payload)
        closing = closing_px_v2(groups, period_note)
        sheets = sheets_for(
            groups["operating"],
            closing_px=closing,
            estimate=group_px,
            first_top=v2_first_top_px(strip_height(groups["operating"])),
            continuation_top=V2_CONTINUATION_TOP_PX,
            safety=V2_SAFETY_PX,
        )
        for offset, sheet in enumerate(sheets):
            sheet["groups"] = sheet.pop("rows")
            sheet["page"] = first_page + offset
            sheet["index"] = offset + 1
            sheet["of"] = len(sheets)
            sheet["summary"] = groups
            sheet["strip_uid"] = f"strip-{offset + 1}"
            last = sheet["last"]
            sheet["outside"] = groups["outside"] if last else []
            sheet["awaiting"] = groups["awaiting"] if last else []
            sheet["filed"] = groups["filed"] if last else []
            sheet["upcoming"] = groups["upcoming"] if last else []
            sheet["lapsed"] = groups["lapsed"] if last else []
        return sheets


class ExecutiveBriefView(MonthlyReportView):
    """LV-235: el **Dato Ejecutivo**, la hoja de una página, generada.

    Pedido del usuario con la plantilla en papel a la vista: *"el otro lo genero
    de forma automática de manera diferente, yo lo voy llenando"*.

    **Hereda de `MonthlyReportView` a propósito y no repite su contexto.** Es una
    segunda salida del **mismo payload**: dos recolecciones separadas es cómo la
    hoja de una página y el informe de cinco empiezan a decir cifras distintas
    del mismo mes, que es lo que `LV-188` costó y lo que `collect_kpis` ya evita
    contando sobre las filas recolectadas.

    Lo único que agrega son las dos vistas del mismo dato que esta hoja pide y el
    informe largo no: cuántas faenas están habilitadas (la plantilla lo pide como
    indicador propio) y las solicitudes en trámite como lista.
    """

    template_name = "reporting/executive_brief.html"
    #: LV-524: la hoja nueva; la de siempre queda para lo congelado antes.
    sheet_template_name = "reporting/executive_brief_sheet.html"

    def get_template_names(self):
        if self.payload.get("linked_drones") is None:
            return [self.template_name]
        return [self.sheet_template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        payload = context["payload"]
        centres = payload.get("cost_centres") or []
        context["habilitados"] = sum(
            1 for row in centres if row.get("permits_in_force")
        )
        # Las solicitudes en trámite, desde las mismas filas de permisos que la
        # página 3 dibuja. `status` es el reconstruido **al corte** (`LV-233`),
        # así que un permiso aprobado en septiembre sigue apareciendo como
        # trámite en el informe de agosto, que es lo que ese mes decía.
        context["awaiting"] = [
            row
            for row in (payload.get("permits") or [])
            if row.get("status") == "requested"
        ]
        # Las acciones viven en el `ReportRun`, no en el payload: son narrativa,
        # como los hallazgos. Sin informe congelado no hay dónde escribirlas, y
        # la hoja lo dice en vez de dibujar una tabla vacía.
        context["actions"] = context["run"].actions if context["run"] else []
        self.payload = payload
        if payload.get("linked_drones") is not None:
            # El documento se entrega en español, como el informe mensual.
            with translation.override("es"):
                context["sheet"] = brief_sheet(payload)
        return context


def _iso(value):
    """Una fecha ISO del payload como `date`, o `None` si no la trae.

    `None` y no "hoy": una plantilla que recibe la fecha de hoy donde faltaba la
    del corte imprime un informe fechado hoy sin que nada avise.
    """
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


class ReportDraftCreate(ModelPermissionRequiredMixin, View):
    """Congela el borrador del período, que es lo que habilita escribir en él.

    **La narrativa necesita dónde vivir.** Se guarda en el `ReportRun` porque es
    parte del documento —un informe aprobado tiene que seguir diciendo lo que
    decía, redacción incluida—, así que antes de escribir hay que crear la fila.

    **Es un paso explícito y no un efecto secundario de guardar el texto**, y
    ésa es la decisión: congelar el payload es el acto que separa "esto se mueve
    con la base" de "esto es el informe de agosto". Que ocurriera de refilón al
    escribir el primer hallazgo dejaría la cifra congelada en un instante que
    nadie eligió.

    Crea sólo el borrador de la revisión 0. Regenerar, comparar y aprobar es
    `R5`; esto es la mitad que `LV-227` necesita para existir.
    """

    model = ReportRun
    permission_action = "add"

    def post(self, request):
        raw = request.POST.get("period")
        if raw and parse_safe_month(raw) is None:
            # Falling back to the previous month would freeze a report nobody asked for.
            messages.error(request, _("That is not a valid period."))
            return redirect("monthly-report")
        period = parse_period(raw, timezone.localdate())
        # **El mismo `freeze` que usa el trabajo programado** (`R5`), no una
        # copia: dos caminos que congelan por separado es cómo el informe que
        # genera el timer y el que genera una persona empiezan a diferir.
        try:
            run, created = ReportRun.freeze(period, request.user.get_username())
        except ValidationError as refused:
            # LV-233: el mes todavía no terminó. Se dice y se vuelve a la
            # pantalla, que sigue mostrando la vista previa en vivo -- mirar el
            # mes en curso está bien; lo que no se puede es convertirlo en
            # documento.
            messages.error(request, refused.messages[0])
            return redirect(f"{reverse('monthly-report')}?period={period:%Y-%m}")
        if not created:
            # La respuesta correcta a "ya existe" no es devolverlo callando:
            # quien apretó el botón dos veces tiene que saber cuál de las dos
            # cosas pasó.
            messages.info(
                request,
                _(
                    "This period already had a report: opening revision "
                    "%(revision)s (%(status)s)."
                )
                % {"revision": run.revision, "status": run.get_status_display()},
            )
        else:
            set_audit_context(request, run, action="create")
            messages.success(
                request,
                _(
                    "Draft frozen (revision %(revision)s). The figures no longer "
                    "change; you can write the findings and the observation."
                )
                % {"revision": run.revision},
            )
        return redirect(f"{reverse('monthly-report')}?period={period:%Y-%m}")


def early_confirmation(cutoff, end):
    """El texto de confirmación del corte anticipado, **traducido acá**.

    LV-198: `{% translate %}` no traduce un literal que lleva `%(algo)s`, y éste lleva
    la fecha y los días. Se arma en la vista y va por contexto a `data-confirm`.
    """
    days = max((end - cutoff).days, 0)
    return ngettext(
        "Cutoff on %(cutoff)s; %(days)d day of the month remains. The report will "
        "be marked as an early cutoff and the closing revision that replaces it "
        "will be issued on %(closing)s. Continue?",
        "Cutoff on %(cutoff)s; %(days)d days of the month remain. The report will "
        "be marked as an early cutoff and the closing revision that replaces it "
        "will be issued on %(closing)s. Continue?",
        days,
    ) % {
        "cutoff": f"{cutoff:%d-%m-%Y}",
        "days": days,
        "closing": date_format(end + timedelta(days=1), "DATE_FORMAT"),
    }


class ReportEarlyFreeze(ModelPermissionRequiredMixin, View):
    """LV-375: congela el **mes en curso** con corte hoy, a pedido y con motivo.

    Permiso propio (`issue_early_reportrun`), **no** `add`/`change`: emitir con el mes
    abierto es una decisión de quien responde ante la DGAC, y quien tiene `add` o
    `change` redacta la narrativa pero no la toma. Sólo se ofrece **hoy** como corte;
    el modelo valida el resto. Congela, nunca aprueba: aprobar sigue siendo la vista de
    siempre.
    """

    model = ReportRun
    permission_action = "issue_early"
    template_name = "reporting/early_freeze_form.html"

    @staticmethod
    def _period(request):
        raw = request.POST.get("period") or request.GET.get("period")
        today = timezone.localdate()
        if not PERIOD.match(raw or ""):
            return today.replace(day=1)
        return parse_period(raw, today)

    def _render(self, request, period, form):
        today = timezone.localdate()
        _first, end = month_bounds(period)
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "period_date": period,
                "cutoff": today,
                "confirm_text": early_confirmation(today, end),
            },
        )

    def get(self, request):
        return self._render(request, self._period(request), EarlyFreezeForm())

    def post(self, request):
        period = self._period(request)
        form = EarlyFreezeForm(request.POST)
        if not form.is_valid():
            return self._render(request, period, form)
        today = timezone.localdate()
        back = f"{reverse('monthly-report')}?period={period:%Y-%m}"
        try:
            run, created = ReportRun.freeze(
                period,
                request.user.get_username(),
                early_cutoff=today,
                reason=form.cleaned_data["reason"],
            )
        except ValidationError as refused:
            messages.error(request, refused.messages[0])
            return redirect(back)
        if not created:
            messages.info(
                request, _("This early cutoff already existed; opening the latest one.")
            )
            return redirect(back)
        _first, end = month_bounds(period)
        set_audit_context(
            request,
            run,
            action="create",
            metadata={
                "early_cutoff": today.isoformat(),
                "days_remaining": (end - today).days,
                "reason": form.cleaned_data["reason"],
                "replaced_revision": run.revision - 1 if run.revision else None,
            },
        )
        messages.success(
            request,
            _(
                "Early-cutoff draft frozen. The closing revision will be issued when "
                "the month ends."
            ),
        )
        return redirect(back)


class ReportRevisionCreate(ModelPermissionRequiredMixin, View):
    """LV-531: «Emitir revisión N+1» sobre un informe aprobado.

    Pide `change_reportrun` (corregir un informe) **y** `add_reportrun` (crea una
    fila). Las reglas viven en `ReportRun.issue_correction`; acá sólo se pide el
    motivo y se audita. El GET no escribe nada.
    """

    PERMISSIONS = ("reporting.change_reportrun", "reporting.add_reportrun")

    model = ReportRun
    permission_action = "change"
    template_name = "reporting/correction_form.html"

    def get_permission_required(self):
        return self.PERMISSIONS

    def get(self, request, pk):
        run = get_object_or_404(ReportRun, pk=pk)
        refusal = run.correction_refusal()
        if refusal:
            messages.error(request, refusal)
            return redirect(f"{reverse('monthly-report')}?period={run.period:%Y-%m}")
        return self._render(request, run, CorrectionForm())

    def post(self, request, pk):
        run = get_object_or_404(ReportRun, pk=pk)
        form = CorrectionForm(request.POST)
        if not form.is_valid():
            return self._render(request, run, form)
        back = f"{reverse('monthly-report')}?period={run.period:%Y-%m}"
        reason = form.cleaned_data["reason"]
        try:
            draft = run.issue_correction(request.user.get_username(), reason)
        except ValidationError as refused:
            messages.error(request, refused.messages[0])
            return redirect(back)
        set_audit_context(
            request,
            draft,
            action="create",
            metadata={"reason": reason, "corrects_revision": run.revision},
        )
        messages.success(
            request,
            _(
                "Draft of revision %(revision)s created with the figures recalculated "
                "today. Review the narrative and approve it."
            )
            % {"revision": draft.revision},
        )
        return redirect(back)

    def _render(self, request, run, form):
        next_revision = run.revision + 1
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "run": run,
                "next_revision": next_revision,
                "confirm_text": _(
                    "A draft of revision %(next)s will be created with the figures "
                    "recalculated today. Revision %(current)s is not modified. "
                    "Continue?"
                )
                % {"next": next_revision, "current": run.revision},
            },
        )


class ReportNarrativeUpdate(ModelPermissionRequiredMixin, View):
    """Los hallazgos y la observación del período, escritos a mano.

    **Un informe aprobado no se edita**: es el documento que se envió, y
    reescribirlo dejaría a la DGAC con una copia que ya no existe de este lado.
    Se comprueba con `is_editable`, la misma propiedad que el modelo ya definía
    — no con una condición nueva que pueda desviarse de ella.
    """

    model = ReportRun
    permission_action = "change"

    def get(self, request, pk):
        run = get_object_or_404(ReportRun, pk=pk)
        if not run.is_editable:
            return self._refuse(request, run)
        return self._render(
            request, run, self._note(run), self._findings(run), self._actions(run)
        )

    @staticmethod
    def _refuse(request, run):
        messages.error(
            request,
            _(
                "An approved report is not edited. To correct it, revision "
                "%(next)s is issued from the report screen, with a reason."
            )
            % {"next": run.revision + 1},
        )
        return redirect(f"{reverse('monthly-report')}?period={run.period:%Y-%m}")

    def post(self, request, pk):
        run = get_object_or_404(ReportRun, pk=pk)
        if not run.is_editable:
            return self._refuse(request, run)

        note = self._note(run, request.POST)
        findings = self._findings(run, request.POST)
        actions = self._actions(run, request.POST)
        if not (note.is_valid() and findings.is_valid() and actions.is_valid()):
            return self._render(request, run, note, findings, actions)

        run = note.save(commit=False)
        run.findings = findings.entries
        run.actions = actions.entries
        # `full_clean` y no sólo `save`: la comprobación de forma vive en el
        # modelo justamente para que ningún camino la esquive, y la vista es un
        # camino más.
        run.full_clean()
        run.save(
            update_fields=[
                "period_note",
                "manual_note",
                "findings",
                "actions",
                "updated_at",
            ]
        )
        set_audit_context(request, run, action="update")
        messages.success(request, _("Saved successfully."))
        if findings.truncated_count:
            # LV-474: sin JS (o con un POST a mano) no hay contador; el servidor recorta y lo dice.
            messages.warning(
                request,
                _(
                    "Some finding texts were cut to %(max)s characters, the most the "
                    "summary sheet shows."
                )
                % {"max": FINDING_TEXT_MAX},
            )
        return redirect(f"{reverse('monthly-report')}?period={run.period:%Y-%m}")

    @staticmethod
    def _note(run, data=None):
        return PeriodNoteForm(data, instance=run)

    @staticmethod
    def _findings(run, data=None):
        return FindingFormSet(data, initial=run.findings, prefix="findings")

    @staticmethod
    def _actions(run, data=None):
        """LV-235: las acciones del Dato Ejecutivo, en la misma pantalla.

        Se escriben acá y no en una vista propia porque son **la misma
        naturaleza** que los hallazgos —narrativa del informe, escrita por quien
        firma— y separarlas habría dado dos formularios que guardan sobre la
        misma fila, con dos oportunidades de pisarse.
        """
        return ActionFormSet(data, initial=run.actions, prefix="actions")

    @staticmethod
    def _render(request, run, note, findings, actions):
        layout = (run.payload.get("meta") or {}).get("layout") or 1
        return render(
            request,
            "reporting/narrative_form.html",
            {
                "permits_section": 3 if layout >= 3 else 2,
                "manual_section": manual_section_number(run.payload),
                "run": run,
                "note_form": note,
                "finding_formset": findings,
                "action_formset": actions,
            },
        )


class ReportCompareView(ModelViewPermissionRequiredMixin, TemplateView):
    """LV-251: qué cambió entre este informe y el anterior.

    El pedido del 2026-09-08 que quedó pendiente: *"lo que se modifica y los cambios
    más claro"*. Dos comparaciones, elegibles con `?against=`: la **revisión
    anterior** del mismo mes (qué corrigió esta revisión) y el **mes anterior** (cómo
    se movió la operación). Sin parámetro, la revisión si existe —es la pregunta que
    lleva a alguien a abrir una revisión 1— y si no, el mes.

    Permiso de **lectura**: comparar no escribe nada, y quien puede ver el informe
    puede ver en qué cambió.
    """

    model = ReportRun
    template_name = "reporting/compare.html"

    def get_context_data(self, **kwargs):
        from .compare import (
            baselines_for,
            compare_kpis,
            compare_flight,
            compare_narrative,
            compare_permits,
            layout_change,
        )

        context = super().get_context_data(**kwargs)
        run = get_object_or_404(ReportRun, pk=self.kwargs["pk"])
        baselines = baselines_for(run)
        against = self.request.GET.get("against")
        if against not in baselines or baselines[against] is None:
            against = "revision" if baselines["revision"] else "month"
        baseline = baselines[against]
        context.update(
            run=run,
            baselines=baselines,
            against=against,
            baseline=baseline,
            # LV-375: las fechas de corte de los dos lados, de sus payloads: un
            # anticipado y su cierre difieren justamente en eso.
            run_cutoff=_iso(run.payload.get("meta", {}).get("cutoff")),
            baseline_cutoff=(
                _iso(baseline.payload.get("meta", {}).get("cutoff"))
                if baseline
                else None
            ),
        )
        if baseline is not None:
            kpis = compare_kpis(baseline.payload, run.payload)
            context.update(
                kpis=kpis,
                changed_count=sum(1 for row in kpis if row["changed"]),
                permits=compare_permits(baseline.payload, run.payload),
                # LV-477: lo del diseño 3 (faenas que vuelan, drones, «habilitada hasta»).
                flight=compare_flight(baseline.payload, run.payload),
                narrative=compare_narrative(baseline, run),
                # LV-378: «Formato del documento: v1 → v2» cuando difiere.
                layouts=layout_change(baseline.payload, run.payload),
            )
        return context


class ReportTemplateUpdate(ModelPermissionRequiredMixin, View):
    """LV-249: los bloques editables del informe — portada, fases y matriz.

    Pedido del usuario: *"tomar otras plantillas más fáciles de modificar"*. Lo que
    se edita acá es lo que hasta ahora exigía tocar el código: la portada
    (`collect_meta`), las fases del plan (`PLAN_PHASES`) y la matriz de exigibilidad,
    que tenía SEP–DIC escrito a mano en la plantilla.

    Mismo permiso que la narrativa (`change_reportrun`): quien puede redactar el
    informe puede ajustar sus textos fijos. No se inventa un permiso nuevo para
    cuatro filas.

    ⚠️ **Editar acá no cambia ningún informe congelado**: los bloques se copian al
    payload al congelar, y un informe congelado se dibuja desde su payload. Cambia
    la vista previa y los que se congelen de aquí en adelante. La pantalla lo dice,
    porque es exactamente lo que alguien se preguntaría antes de guardar.
    """

    model = ReportRun
    permission_action = "change"

    def get(self, request):
        template = self._template()
        return self._render(request, *self._forms(template))

    def post(self, request):
        template = self._template()
        cover, phases, rows = self._forms(template, request.POST)
        if not (cover.is_valid() and phases.is_valid() and rows.is_valid()):
            return self._render(request, cover, phases, rows)

        from django.db import transaction

        with transaction.atomic():
            cover.save()
            self._save_archiving(phases)
            self._save_archiving(rows)
        set_audit_context(request, template, action="update")
        messages.success(
            request,
            _(
                "Saved. The preview and the reports frozen from now on use these "
                "texts; reports already frozen keep theirs."
            ),
        )
        return redirect("monthly-report-template")

    @staticmethod
    def _template():
        """El bloque vigente, creándolo con los textos de fábrica si la base no lo
        tiene sembrado — una pantalla de edición que no abre por falta de datos no
        sirve para cargarlos."""
        from .builder import FACTORY_COVER
        from .models import ReportTemplate

        template = ReportTemplate.current()
        if template is None:
            template = ReportTemplate.objects.create(**FACTORY_COVER, plan_lede="")
        return template

    @staticmethod
    def _forms(template, data=None):
        from .forms import ExigibilityRowFormSet, PlanPhaseFormSet, ReportTemplateForm

        # Las columnas de la matriz son las fases **ya guardadas**: una fase que se
        # agrega en este mismo envío suma su columna al guardar, no antes.
        saved_phases = list(template.active_phases())
        return (
            ReportTemplateForm(data, instance=template, prefix="cover"),
            PlanPhaseFormSet(
                data,
                instance=template,
                queryset=template.active_phases(),
                prefix="phases",
            ),
            ExigibilityRowFormSet(
                data,
                instance=template,
                queryset=template.active_matrix_rows(),
                prefix="rows",
                form_kwargs={"phases": saved_phases},
            ),
        )

    @staticmethod
    def _save_archiving(formset):
        """Guarda el formset **archivando** lo marcado para borrar.

        `AGENTS.md`: nunca se borran filas, se archivan. Y acá importa más que en
        otro lado: una fase borrada de la base haría que un informe **no congelado**
        de un mes pasado cambiara su plan al regenerarse, sin rastro de que existió.
        """
        instances = formset.save(commit=False)
        for obj in formset.deleted_objects:
            obj.is_active = False
            obj.save(update_fields=["is_active", "updated_at"])
        for obj in instances:
            obj.full_clean()
            obj.save()

    @staticmethod
    def _render(request, cover, phases, rows):
        return render(
            request,
            "reporting/template_form.html",
            {"cover_form": cover, "phase_formset": phases, "row_formset": rows},
        )


class ReportApprove(ModelPermissionRequiredMixin, View):
    """R5: aprobar es lo que convierte el borrador en el documento emitido.

    **Lo hace una persona y nunca el trabajo programado.** El informe va firmado
    ante la DGAC: un timer que aprobara en nombre de alguien estaría firmando, y
    la fecha y el nombre que quedan en la fila son evidencia de quién respondió
    por esas cifras.

    Aprobar **cierra** el informe: deja de ser editable y una corrección nace
    como revisión siguiente (`ReportRevisionCreate` o `--force` del comando). Por eso no se re-aprueba —
    el guard vive en `ReportRun.approve` y no acá, para que el admin y el shell
    tropiecen con el mismo.

    ⚠️ **Hoy alcanza con `change_reportrun`**, o sea que quien redacta la
    narrativa puede además aprobarla. Para una evidencia ISO eso es una pregunta
    de segregación de funciones y **no la decide el código**: separarla exige un
    permiso propio y decidir a qué rol va, que es del usuario. Anotado en la
    fila; mientras tanto, la auditoría registra quién aprobó.
    """

    model = ReportRun
    permission_action = "change"

    def post(self, request, pk):
        run = get_object_or_404(ReportRun, pk=pk)
        try:
            replaced = run.approve(request.user.get_username())
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            set_audit_context(request, run, action="approve")
            for older in replaced:
                add_audit_sibling(request, older, action="update")
            messages.success(
                request,
                _(
                    "Report approved (revision %(revision)s). It is now an issued "
                    "document: it is no longer edited."
                )
                % {"revision": run.revision},
            )
        return redirect(f"{reverse('monthly-report')}?period={run.period:%Y-%m}")
