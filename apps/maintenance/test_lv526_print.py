"""LV-526: la ficha de mantención impresa no se corta con textos sin espacios."""

from datetime import date

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from apps.compliance.models import Document, DocumentType
from apps.core.testing import login_as
from apps.maintenance.models import MaintenanceRecord
from apps.operations.test_lv427_flight_log_analysis import centre  # noqa: F401
from apps.registry.models import Aircraft
from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _pdf_of

TOKEN = "CERTIFICADOFICTICIOSINESPACIOS0123456789" * 3


@pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome para imprimir")
def test_the_documents_table_keeps_all_its_columns(db, centre, tmp_path):  # noqa: F811
    pytest.importorskip("pypdf")
    from pypdf import PdfReader

    aircraft = Aircraft.objects.create(
        registration="RPA-9001",
        serial_number="SN-9001",
        type="RPA",
        model="Modelo Z",
        manufacturer="DJI",
        cost_center=centre,
    )
    record = MaintenanceRecord.objects.create(
        aircraft=aircraft,
        maintenance_type=MaintenanceRecord._meta.get_field("maintenance_type").choices[
            0
        ][0],
        description="Inspección ficticia",
        notes=TOKEN,
        certificate_number=TOKEN[
            : MaintenanceRecord._meta.get_field("certificate_number").max_length
        ],
        scheduled_date=date(2026, 12, 1),
    )
    doc_type, _ = DocumentType.objects.get_or_create(
        code="x-cert", defaults={"name": "Certificado ficticio"}
    )
    Document.objects.create(
        content_type=ContentType.objects.get_for_model(MaintenanceRecord),
        object_id=record.pk,
        doc_type=doc_type,
        title=f"Certificado_{TOKEN}.pdf",
        file_path="x.pdf",
        issue_date=date(2026, 12, 1),
        expiry_date=date(2027, 12, 1),
    )
    client = login_as("view_maintenancerecord", "view_document")
    html = client.get(reverse("maintenance-detail", args=[record.pk])).content.decode()

    reader = PdfReader(str(_pdf_of(html, tmp_path)))
    found = []
    for page in reader.pages:
        width = float(page.mediabox.width)

        def visit(text, cm, tm, _font, _size, width=width):
            if "01-12-2027" in text:
                found.append((tm[4] * cm[0] + tm[5] * cm[2] + cm[4], width))

        page.extract_text(visitor_text=visit)

    assert found, "la columna «Vencimiento» de Documentos no salió impresa"
    assert all(x < width - 30 for x, width in found), found
