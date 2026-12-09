"""LV-481 (PR A): la ficha de la faena usa la sección compartida de documentos.

Lo que se afirma: la pestaña «Documentos» dibuja el menú «Subir…» por tipo y
«Subir varios» como las demás fichas; subir un «Informe de incidente» llega al
formulario con el tipo y la faena ya elegidos (pestaña -> «Subir…» -> tipo: tres
clics); cada tipo de la lista sale del catálogo sembrado; sin `view_document` la
pestaña no se dibuja; sin `add_document` no hay botones y el destino da 403; y una
faena de otra organización no se prellena. Datos ficticios (CC48x).
"""

import re
from datetime import date

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from django.utils import translation

from apps.compliance.models import Document, DocumentType
from apps.compliance.upload_context import (
    SUGGESTED_TYPE_CODES,
    suggested_upload_types,
)
from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.registry.models import CostCenter

KEY = ("registry", "costcenter")
READ = ("view_costcenter", "view_document")
WRITE = (*READ, "add_document")


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


@pytest.fixture
def catalog(db):
    call_command("seed_document_types")


def _centre(code="CC481", **kwargs):
    return CostCenter.objects.create(code=code, name=f"Faena {code}", **kwargs)


def _html(client, centre):
    response = client.get(
        reverse("costcenter-detail", args=[centre.pk]), HTTP_ACCEPT_LANGUAGE="en"
    )
    assert response.status_code == 200
    return response.content.decode()


def _incident_link(html):
    match = re.search(r'<a [^>]*data-upload-type="incident-report"[^>]*>', html)
    assert match, "the menu has no «Informe de incidente» entry"
    return re.search(r'href="([^"]+)"', match.group(0)).group(1).replace("&amp;", "&")


class TestSuggestedTypes:
    def test_every_code_is_a_seeded_active_type(self, catalog):
        """Un código que no está en el catálogo no sale en el menú, y ninguno de la
        lista queda mudo: todos existen en el sembrado."""
        codes = SUGGESTED_TYPE_CODES[KEY]
        assert "incident-report" in codes
        seeded = set(
            DocumentType.objects.filter(code__in=codes, is_active=True).values_list(
                "code", flat=True
            )
        )
        assert seeded == set(codes)

    def test_the_menu_follows_the_map_order(self, catalog):
        content_type = ContentType.objects.get_for_model(CostCenter)
        menu = [e["code"] for e in suggested_upload_types(content_type)]
        assert menu == SUGGESTED_TYPE_CODES[KEY]

    def test_a_code_missing_from_the_catalog_is_left_out(self, catalog):
        DocumentType.objects.filter(code="flight-request").delete()
        content_type = ContentType.objects.get_for_model(CostCenter)
        menu = [e["code"] for e in suggested_upload_types(content_type)]
        assert "flight-request" not in menu
        assert "incident-report" in menu


class TestTheTab:
    def test_it_draws_the_shared_section(self, catalog):
        centre = _centre()
        Document.objects.create(
            content_type=ContentType.objects.get_for_model(CostCenter),
            object_id=centre.pk,
            doc_type=DocumentType.objects.get(code="incident-report"),
            title="Informe ficticio",
            issue_date=date(2026, 11, 30),
            file_path="x",
        )
        html = _html(login_as(*WRITE), centre)
        assert "data-upload-menu" in html
        assert reverse("document-bulk-upload") in html
        pane = html.split('id="tab-documents"')[1]
        assert "Issued" in pane and "Expiry" in pane
        assert "30-11-2026" in pane
        assert "View" in pane
        # La pestaña conserva su id una sola vez (no hay una segunda sección).
        assert html.count('id="tab-documents"') == 1
        assert 'colspan="99"' not in pane

    def test_incident_report_is_one_menu_click_from_the_form(self, catalog):
        """Criterio: pestaña (1) -> «Subir…» (2) -> tipo (3) y el formulario llega con
        el tipo y la faena puestos."""
        centre = _centre()
        client = login_as(*WRITE)
        link = _incident_link(_html(client, centre))
        assert link.startswith(reverse("document-create"))

        response = client.get(link)
        assert response.status_code == 200
        initial = response.context["form"].initial
        assert (
            initial["doc_type"] == DocumentType.objects.get(code="incident-report").pk
        )
        assert str(initial["object_id"]) == str(centre.pk)
        assert str(initial["entity_type"]) == str(
            ContentType.objects.get_for_model(CostCenter).pk
        )

    def test_without_view_document_the_tab_is_absent(self, catalog):
        html = _html(login_as("view_costcenter"), _centre())
        assert 'id="tab-documents"' not in html
        assert "data-upload-menu" not in html

    def test_without_add_document_there_are_no_buttons(self, catalog):
        centre = _centre()
        client = login_as(*READ)
        html = _html(client, centre)
        assert 'id="tab-documents"' in html
        assert "data-upload-menu" not in html
        assert reverse("document-create") not in html
        assert reverse("document-bulk-upload") not in html
        assert client.get(reverse("document-create")).status_code == 403

    def test_another_tenant_is_not_prefilled(self, catalog):
        mine = OperationalTenant.objects.create(name="Mine", slug="mine-481")
        theirs = OperationalTenant.objects.create(name="Theirs", slug="theirs-481")
        foreign = _centre("CC482", tenant=theirs)
        client = login_as(*WRITE, member_of=mine)
        link = (
            f"{reverse('document-create')}?entity_type="
            f"{ContentType.objects.get_for_model(CostCenter).pk}"
            f"&object_id={foreign.pk}&doc_type=incident-report"
        )

        initial = client.get(link).context["form"].initial
        assert "object_id" not in initial
        assert "entity_type" not in initial
