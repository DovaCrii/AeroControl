"""LV-665: la resolución JAC se reconoce por su contenido desde cualquier carga.

PDF y datos sintéticos (los de `test_lv620`); faenas y aeronaves ficticias.
"""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import translation

from apps.compliance.models import Document, DocumentType
from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry import jac_reader
from apps.registry import test_lv620_jac_resolution as lv620
from apps.registry.jac_views import propose_aircraft
from apps.registry.models import CostCenter, JacInsuranceResolution

END, START, TODAY = lv620.END, lv620.START, lv620.TODAY
aircraft, client_with, confirm = lv620.aircraft, lv620.client_with, lv620.confirm
pdf_file, resolution_pdf = lv620.pdf_file, lv620.resolution_pdf
pending_files, _pdf, _lines = lv620.pending_files, lv620._pdf, lv620._lines
doc_type, documents_root = lv620.doc_type, lv620.documents_root

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def english(settings):
    settings.LANGUAGE_CODE = "en"
    with translation.override("en"):
        yield


@pytest.fixture
def other_type():
    return DocumentType.objects.create(
        name="Carta del mandante", code="client-letter", requires_expiry=False
    )


@pytest.fixture
def centre():
    return CostCenter.objects.create(code="CC801", name="Faena ficticia")


def ct(model):
    return str(ContentType.objects.get_for_model(model).pk)


def post(client, record, data, doc_type=None, *, url=None, htmx=False, **extra):
    payload = {
        "file": pdf_file(data),
        "entity_type": ct(type(record)) if record else "",
        "object_id": str(record.pk) if record else "",
        "doc_type": str(doc_type.pk) if doc_type else "",
        "issue_date": "",
        "expiry_date": "",
        **extra,
    }
    headers = {"HTTP_HX_REQUEST": "true"} if htmx else {}
    return client.post(url or reverse("document-create"), payload, **headers)


def reviewed(client, response):
    assert response.status_code == 302, response.content.decode()
    assert response.url == reverse("jac-resolution-review")
    return client.get(response.url)


def messages_of(response):
    return [str(message) for message in get_messages(response.wsgi_request)]


# --- Lector ----------------------------------------------------------------------


class TestStrongRecognition:
    def test_a_resolution_is_a_strong_match(self):
        proposal, strong = jac_reader.recognize_pdf(resolution_pdf())

        assert strong is True
        assert proposal.dgac_registries == ("1.234",)

    @pytest.mark.parametrize(
        "text",
        [
            # Sin el encabezado.
            "APRUEBA SEGUROS RPA RESUELVO: REGISTRO D.G.A.C. : 1.234",
            # Sin término de vigencia ni registro.
            "APRUEBA SEGUROS RPA RESOLUCIÓN EXENTA Nº 9 RESUELVO: nada",
            # Otra resolución exenta.
            "RESOLUCIÓN EXENTA Nº 9 RESUELVO: REGISTRO D.G.A.C. : 1.234",
        ],
    )
    def test_anything_less_is_not(self, text):
        assert not jac_reader.is_strong_match(text, jac_reader.read_resolution(text))

    def test_several_registries_leave_the_single_one_empty(self):
        found = jac_reader.read_resolution(
            "\n".join(_lines(registry="1.234, 1.235 y RPA-1236"))
        )

        assert found.dgac_registries == ("1.234", "1.235", "1236")
        assert found.dgac_registry is None
        assert "dgac_registry" not in found.missing()

    def test_a_serial_that_matches_nothing_falls_back_to_the_registry(self, doc_type):
        plane = aircraft(serial_number="SERIE999")
        client = client_with()
        lines = _lines()
        lines.insert(lines.index("RESUELVO:") + 4, "N° DE SERIE : OTRA123")
        proposal = jac_reader.read_resolution("\n".join(lines))

        assert proposal.serial_number == "OTRA123"
        assert propose_aircraft(client.user, proposal) == plane


# --- Desde cualquier carga -------------------------------------------------------


class TestFromAnyUpload:
    def test_from_a_cost_center_without_choosing_a_type(
        self, doc_type, centre, documents_root
    ):
        plane = aircraft(cost_center=centre)
        aircraft("RPA-0001")
        client = client_with()

        page = reviewed(client, post(client, centre, resolution_pdf()))

        assert Document.objects.count() == 0
        assert len(pending_files(documents_root)) == 1
        assert page.context["form"].initial["aircraft"] == plane
        # Los drones de la faena van primero y los demás siguen disponibles.
        groups = [
            label
            for label, _options in page.context["form"].fields["aircraft"].choices
            if label
        ]
        assert groups == ["Aircraft of CC801", "Other aircraft"]
        assert "data-jac-other-cost-center" not in page.content.decode()
        assert confirm(client, page).status_code == 302
        assert Document.objects.get().content_object == plane

    @pytest.mark.parametrize("name", ["document-create", "document-bulk-upload"])
    def test_the_browser_lets_the_file_go_without_a_type(self, name, doc_type):
        body = client_with().get(reverse(name)).content.decode()

        select = body.split('name="doc_type"')[1].split(">")[0]
        assert "required" not in select.split()

    def test_a_drone_of_another_cost_center_is_announced(self, doc_type, centre):
        aircraft()
        client = client_with()

        page = reviewed(client, post(client, centre, resolution_pdf()))

        assert "data-jac-other-cost-center" in page.content.decode()
        done = confirm(client, page)
        assert any("CC801" in text for text in messages_of(done))

    def test_the_modal_is_sent_to_the_review(self, doc_type, centre):
        client = client_with()

        response = post(client, centre, resolution_pdf(), htmx=True)

        assert response.status_code == 204
        assert response["HX-Redirect"] == reverse("jac-resolution-review")
        assert Document.objects.count() == 0

    def test_another_chosen_type_is_said_and_can_be_kept(
        self, doc_type, other_type, centre, documents_root
    ):
        client = client_with()
        page = reviewed(client, post(client, centre, resolution_pdf(), other_type))
        body = page.content.decode()
        assert "data-jac-chosen-type" in body and "data-jac-keep" in body

        kept = client.post(
            reverse("jac-resolution-cancel"),
            {"token": lv620.token_of(page), "keep": "1"},
        )

        assert pending_files(documents_root) == []
        assert kept.url.startswith(f"{reverse('document-create')}?")
        assert "skip_recognition=1" in kept.url and str(centre.pk) in kept.url
        form_page = client.get(kept.url).content.decode()
        assert 'name="skip_recognition" value="1"' in form_page
        saved = post(
            client,
            centre,
            resolution_pdf(),
            other_type,
            skip_recognition="1",
            issue_date=str(TODAY),
        )
        assert saved.status_code == 302 and saved.url != reverse(
            "jac-resolution-review"
        )
        document = Document.objects.get()
        assert (document.content_object, document.doc_type) == (centre, other_type)

    def test_an_ordinary_pdf_is_saved_as_chosen(self, doc_type, other_type, centre):
        client = client_with()

        response = post(
            client,
            centre,
            _pdf(["Carta cualquiera"]),
            other_type,
            issue_date=str(TODAY),
        )

        assert response.status_code == 302
        assert Document.objects.get().doc_type == other_type

    def test_a_record_of_another_company_is_not_taken(self, doc_type, documents_root):
        mine = OperationalTenant.objects.create(name="Mia", slug="mia")
        other = OperationalTenant.objects.create(name="Otra", slug="otra")
        foreign = CostCenter.objects.create(code="CC802", name="Ajena", tenant=other)
        client = client_with(member_of=mine)

        response = post(client, foreign, resolution_pdf())

        assert response.status_code == 200
        assert pending_files(documents_root) == []
        assert Document.objects.count() == 0

    def test_without_view_aircraft_it_is_saved_and_said(self, doc_type, other_type):
        centre = CostCenter.objects.create(code="CC803", name="Ficticia")
        client = login_as("add_document")

        response = post(
            client, centre, resolution_pdf(), other_type, issue_date=str(TODAY)
        )

        assert response.status_code == 302
        assert Document.objects.count() == 1
        assert any("view aircraft" in text for text in messages_of(response))

    def test_dates_preloaded_from_a_permit_are_not_typed(self, doc_type, centre):
        plane = aircraft()
        permit = FlightPermission.objects.create(
            cost_center=centre,
            status="approved",
            permission_number="P-665",
            purpose="Survey",
            location="Sitio ficticio",
            valid_from=TODAY - timedelta(days=90),
            valid_until=TODAY + timedelta(days=9),
        )
        client = client_with("view_flightpermission")
        url = (
            f"{reverse('document-create')}?entity_type={ct(FlightPermission)}"
            f"&object_id={permit.pk}"
        )

        response = post(
            client,
            plane,
            resolution_pdf(),
            url=url,
            issue_date=str(permit.valid_from),
            expiry_date=str(permit.valid_until),
        )

        initial = reviewed(client, response).context["form"].initial
        assert initial["expiry_date"] == END
        assert initial["issue_date"] == lv620.SIGNED

    def test_several_registries_propose_nobody_and_are_listed(self, doc_type, centre):
        plane = aircraft()
        aircraft("RPA-1235")
        client = client_with()
        data = lv620._signed(_pdf(_lines(registry="1.234 y 1.235")))

        page = reviewed(client, post(client, centre, data))

        assert page.context["form"].initial["aircraft"] is None
        assert 'data-jac-registry="several"' in page.content.decode()
        assert confirm(client, page, aircraft=str(plane.pk)).status_code == 302


# --- Subir varios ----------------------------------------------------------------


def bulk(client, record, files, doc_type):
    return client.post(
        reverse("document-bulk-upload"),
        {
            "entity_type": ct(type(record)),
            "object_id": str(record.pk),
            "doc_type": str(doc_type.pk),
            "files": files,
            "issue_date": str(TODAY),
        },
    )


def test_a_single_file_in_the_batch_goes_to_the_review(doc_type, other_type, centre):
    client = client_with()

    response = bulk(client, centre, [pdf_file(resolution_pdf())], other_type)

    assert response.url == reverse("jac-resolution-review")
    assert Document.objects.count() == 0


def test_several_files_are_saved_and_the_resolutions_named(
    doc_type, other_type, centre
):
    client = client_with()

    response = bulk(
        client,
        centre,
        [
            pdf_file(resolution_pdf(), "resolucion-ficticia.pdf"),
            SimpleUploadedFile("carta.pdf", _pdf(["Carta"])),
        ],
        other_type,
    )

    assert response.status_code == 302
    assert Document.objects.count() == 2
    assert JacInsuranceResolution.objects.count() == 0
    warnings = [t for t in messages_of(response) if "JAC" in t]
    assert len(warnings) == 1
    assert "resolucion-ficticia.pdf" in warnings[0]
    assert "carta.pdf" not in warnings[0]
