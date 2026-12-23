from django.urls import path

from apps.reporting.views import (
    ExecutiveBriefView,
    MonthlyReportView,
    ReportApprove,
    ReportCompareView,
    ReportDraftCreate,
    ReportEarlyFreeze,
    ReportNarrativeUpdate,
    ReportRevisionCreate,
    ReportTemplateUpdate,
)

urlpatterns = [
    path("monthly/", MonthlyReportView.as_view(), name="monthly-report"),
    # LV-235: la hoja de una página, del mismo payload y con el mismo permiso de
    # lectura: nombra las mismas faenas y su habilitación.
    path(
        "monthly/brief/",
        ExecutiveBriefView.as_view(),
        name="monthly-report-brief",
    ),
    path("monthly/draft/", ReportDraftCreate.as_view(), name="monthly-report-draft"),
    # LV-375: congelar el mes en curso con corte anticipado (permiso propio).
    path(
        "monthly/early/",
        ReportEarlyFreeze.as_view(),
        name="monthly-report-early",
    ),
    # LV-249: los bloques editables — portada, fases del plan y matriz.
    path(
        "monthly/template/",
        ReportTemplateUpdate.as_view(),
        name="monthly-report-template",
    ),
    path(
        "monthly/<uuid:pk>/narrative/",
        ReportNarrativeUpdate.as_view(),
        name="monthly-report-narrative",
    ),
    # LV-251: qué cambió contra la revisión anterior o contra el mes anterior.
    path(
        "monthly/<uuid:pk>/compare/",
        ReportCompareView.as_view(),
        name="monthly-report-compare",
    ),
    # LV-531: la revisión siguiente de un informe aprobado.
    path(
        "monthly/<uuid:pk>/revision/",
        ReportRevisionCreate.as_view(),
        name="monthly-report-revision",
    ),
    path(
        "monthly/<uuid:pk>/approve/",
        ReportApprove.as_view(),
        name="monthly-report-approve",
    ),
]
