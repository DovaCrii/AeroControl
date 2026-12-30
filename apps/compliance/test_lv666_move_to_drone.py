"""LV-666: mover un documento a una aeronave y reemplazar una resolución JAC."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse

from apps.compliance.models import Document, DocumentType
from apps.compliance.storage import get_document_storage
from apps.core.models import AuditEvent, OperationalTenant
from apps.core.testing import login_as
from apps.geo.models import GeoPlan
from apps.registry import test_lv620_jac_resolution as lv620
from apps.registry.models import CostCenter, JacInsuranceResolution

END, SIGNED, TODAY = lv620.END, lv620.SIGNED, lv620.TODAY
aircraft, client_with, confirm = lv620.aircraft, lv620.client_with, lv620.confirm
pdf_file, resolution_pdf, _pdf = lv620.pdf_file, lv620.resolution_pdf, lv620._pdf
doc_type, documents_root = lv620.doc_type, lv620.documents_root

pytestmark = pytest.mark.django_db

MOVE = ("view_aircraft", "change_document", "view_document")


@pytest.fixture
def other_type():
    return DocumentType.objects.create(
        name="Carta del mandante", code="client-letter", requires_expiry=False
    )


@pytest.fixture
def centre():
    return CostCenter.objects.create(code="CC804", name="Faena ficticia")


def stored(record, kind, data=None, name="a", **extra):
    path = f"lv666/{name}.pdf"
    from django.core.files.uploadedfile import SimpleUploadedFile

    get_document_storage().save(path, SimpleUploadedFile("a.pdf", data or _pdf(["x"])))
    extra.setdefault("tenant_id", record.tenant_id)
    return Document.objects.create(
        title="Papel ficticio",
        doc_type=kind,
        content_type=ContentType.objects.get_for_model(record),
        object_id=record.pk,
        file_path=path,
        content_sha256="0" * 64,
        **extra,
    )


def url_of(document):
    return reverse("document-assign-aircraft", args=[document.pk])


def move(client, document, plane):
    return client.post(url_of(document), {"aircraft": str(plane.pk)})


def test_the_same_row_moves_and_both_ends_are_audited(other_type, centre):
    plane = aircraft()
    document = stored(centre, other_type)
    client = login_as(*MOVE)

    detail = client.get(reverse("document-detail", args=[document.pk]))
    assert url_of(document) in detail.content.decode()
    response = move(client, document, plane)

    assert response.status_code == 302
    assert Document.objects.count() == 1
    document.refresh_from_db()
    assert document.content_object == plane
    assert document.file_path == "lv666/a.pdf"
    event = AuditEvent.objects.get(action="document_reassigned")
    assert event.metadata["from"]["id"] == str(centre.pk)
    assert event.metadata["to"]["id"] == str(plane.pk)
    assert AuditEvent.objects.get(action="document_moved_out").object_id == str(
        centre.pk
    )
    assert AuditEvent.objects.get(action="document_moved_in").object_id == str(plane.pk)


@pytest.mark.parametrize("missing", ["change_document", "view_aircraft"])
def test_moving_needs_both_permissions(missing, other_type, centre):
    plane = aircraft()
    document = stored(centre, other_type)
    client = login_as(*[p for p in MOVE if p != missing])

    assert client.get(url_of(document)).status_code == 403
    assert move(client, document, plane).status_code == 403
    detail = client.get(reverse("document-detail", args=[document.pk]))
    assert url_of(document) not in detail.content.decode()
    document.refresh_from_db()
    assert document.content_object == centre


def test_another_company_is_out_of_reach(other_type, centre):
    mine = OperationalTenant.objects.create(name="Mia", slug="mia")
    other = OperationalTenant.objects.create(name="Otra", slug="otra")
    foreign_centre = CostCenter.objects.create(code="CC805", name="A", tenant=other)
    foreign = stored(foreign_centre, other_type)
    client = login_as(*MOVE, member_of=mine)

    assert client.get(url_of(foreign)).status_code == 404
    assert client.post(url_of(foreign)).status_code == 404
    own_centre = CostCenter.objects.create(code="CC806", name="B", tenant=mine)
    document = stored(own_centre, other_type, name="b")
    response = move(client, document, aircraft(tenant=other))
    assert response.status_code == 200
    document.refresh_from_db()
    assert document.content_object == own_centre


def assert_refused(document, plane):
    client = login_as(*MOVE)
    before = (document.content_type_id, document.object_id)

    detail = client.get(reverse("document-detail", args=[document.pk]))
    assert url_of(document) not in detail.content.decode()
    assert client.get(url_of(document)).status_code == 302
    assert move(client, document, plane).status_code == 302
    document.refresh_from_db()
    assert (document.content_type_id, document.object_id) == before


def test_an_old_version_is_refused(other_type, centre):
    document = stored(centre, other_type, is_current_version=False)
    assert_refused(document, aircraft())


def test_an_operational_record_is_refused(centre):
    record_type = DocumentType.objects.create(
        name="Bitácora", code="x-log", is_operational_record=True
    )
    assert_refused(stored(centre, record_type), aircraft())


def test_a_document_a_plan_uses_is_refused(other_type, centre):
    document = stored(centre, other_type)
    client = login_as("add_geoplan")
    GeoPlan.objects.create(
        title="Plan ficticio",
        cost_center=centre,
        created_by=client.user,
        source_document=document,
    )
    assert_refused(document, aircraft())


def test_a_resolution_is_reread_and_the_same_row_updated(doc_type, centre):
    plane = aircraft()
    document = stored(centre, doc_type, resolution_pdf())
    document.content_sha256 = ""
    document.save(update_fields=["content_sha256"])
    # Sin `add_document`: mover modifica, no crea.
    client = login_as(*MOVE, "change_aircraft")

    response = move(client, document, plane)

    assert response.url == reverse("jac-resolution-review")
    document.refresh_from_db()
    assert document.content_object == centre
    page = client.get(response.url)
    assert page.context["form"].initial["expiry_date"] == END
    assert "data-jac-moving" in page.content.decode()
    done = confirm(client, page)
    assert done.status_code == 302
    assert Document.objects.count() == 1
    document.refresh_from_db()
    assert document.content_object == plane
    assert (document.issue_date, document.expiry_date) == (SIGNED, END)
    assert document.file_path == "lv666/a.pdf"
    assert JacInsuranceResolution.objects.get().document == document
    plane.refresh_from_db()
    assert plane.insurance_expiry == END
    assert AuditEvent.objects.get(action="document_moved_out").object_id == str(
        centre.pk
    )


def test_a_paper_filed_as_something_else_becomes_a_resolution(
    doc_type, other_type, centre
):
    plane = aircraft()
    document = stored(centre, other_type, resolution_pdf())
    client = login_as(*MOVE)

    page = client.get(move(client, document, plane).url)
    assert confirm(client, page).status_code == 302

    document.refresh_from_db()
    assert (document.doc_type, document.content_object) == (doc_type, plane)
    # Sin `change_aircraft` el papel se mueve y el seguro queda pendiente.
    plane.refresh_from_db()
    assert plane.insurance_expiry is None


def old_resolution(doc_type, plane):
    return stored(
        plane,
        doc_type,
        issue_date=TODAY - timedelta(days=360),
        expiry_date=TODAY + timedelta(days=5),
    )


def replace(client, document, doc_type, data, **extra):
    payload = {
        "file": pdf_file(data),
        "entity_type": str(document.content_type_id),
        "object_id": str(document.object_id),
        "doc_type": str(doc_type.pk),
        "title": "Nueva",
        "issue_date": "",
        "expiry_date": "",
        **extra,
    }
    return client.post(reverse("document-replace", args=[document.pk]), payload)


def test_replacing_a_resolution_does_not_inherit_the_old_dates(doc_type):
    plane = aircraft()
    document = old_resolution(doc_type, plane)
    client = login_as(*MOVE, "change_aircraft")

    form = client.get(reverse("document-replace", args=[document.pk])).context["form"]
    assert not form.initial.get("expiry_date")
    assert not form.initial.get("issue_date")

    response = replace(client, document, doc_type, resolution_pdf())

    assert response.url == reverse("jac-resolution-review")
    assert Document.objects.count() == 1
    page = client.get(response.url)
    assert page.context["form"].initial["expiry_date"] == END
    done = confirm(client, page)
    new = Document.objects.get(is_current_version=True)
    assert done.url == reverse("document-detail", args=[new.pk])
    assert (new.expiry_date, new.content_object) == (END, plane)
    assert new.jac_resolution.policy_number == "5555"
    document.refresh_from_db()
    assert document.is_current_version is False
    plane.refresh_from_db()
    assert plane.insurance_expiry == END


def test_an_unreadable_replacement_asks_for_the_dates(doc_type):
    plane = aircraft()
    document = old_resolution(doc_type, plane)
    client = login_as(*MOVE)

    page = client.get(replace(client, document, doc_type, _pdf(["foto"])).url)

    assert not page.context["form"].initial.get("expiry_date")
    assert confirm(client, page).status_code == 200
    assert Document.objects.count() == 1
