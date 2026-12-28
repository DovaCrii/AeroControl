"""LV-625..LV-627: la base de la carga de documentos (huella, huérfanos, empresa).

Archivos sintéticos; el almacenamiento apunta a `tmp_path`.
"""

import hashlib

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Document, DocumentType
from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.registry.models import Aircraft

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4 carta ficticia"
OTHER_PDF = b"%PDF-1.4 otra carta ficticia"
TODAY = timezone.localdate()


@pytest.fixture(autouse=True)
def documents_root(settings, tmp_path):
    settings.DOCUMENTS_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def doc_type():
    return DocumentType.objects.create(
        name="Carta", code="test-letter", requires_expiry=False
    )


@pytest.fixture
def mine():
    return OperationalTenant.objects.create(name="Mia", slug="mia")


@pytest.fixture
def theirs():
    return OperationalTenant.objects.create(name="Otra", slug="otra")


def aircraft(tenant, registration="TST-1"):
    return Aircraft.objects.create(
        registration=registration,
        type="Multirotor",
        model="TEST",
        manufacturer="Maker",
        tenant=tenant,
    )


def stored_files(root):
    return [path for path in root.rglob("*") if path.is_file()]


def _payload(doc_type, plane):
    return {
        "entity_type": str(ContentType.objects.get_for_model(Aircraft).pk),
        "object_id": str(plane.pk),
        "doc_type": str(doc_type.pk),
        "issue_date": TODAY.isoformat(),
    }


def bulk(client, doc_type, plane, *contents):
    files = [
        SimpleUploadedFile(f"file{index}.pdf", data)
        for index, data in enumerate(contents)
    ]
    return client.post(
        reverse("document-bulk-upload"), {**_payload(doc_type, plane), "files": files}
    )


def single(client, doc_type, plane, data=PDF):
    return client.post(
        reverse("document-create"),
        {**_payload(doc_type, plane), "file": SimpleUploadedFile("a.pdf", data)},
    )


def foreign_copy(doc_type, theirs):
    plane = aircraft(theirs, "TST-9")
    return Document.objects.create(
        tenant=theirs,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=plane.pk,
        doc_type=doc_type,
        title="SECRETO DE OTRA EMPRESA",
        file_path="compliance/otra/carta.pdf",
        issue_date=TODAY,
        content_sha256=hashlib.sha256(PDF).hexdigest(),
    )


def test_the_batch_records_the_fingerprint_of_each_file(doc_type, mine):
    client = login_as("add_document", member_of=mine)

    response = bulk(client, doc_type, aircraft(mine), PDF, OTHER_PDF)

    assert response.status_code == 302
    assert set(Document.objects.values_list("content_sha256", flat=True)) == {
        hashlib.sha256(data).hexdigest() for data in (PDF, OTHER_PDF)
    }


def test_identical_files_in_one_batch_are_stored_once(doc_type, mine, documents_root):
    client = login_as("add_document", member_of=mine)

    bulk(client, doc_type, aircraft(mine), PDF, PDF)

    assert Document.objects.count() == 2
    assert len(stored_files(documents_root)) == 1


def test_a_failure_on_the_second_file_leaves_no_orphan(
    doc_type, mine, documents_root, monkeypatch
):
    original, seen = Document.save, []

    def save(self, *args, **kwargs):
        if "file_path" in (kwargs.get("update_fields") or ()):
            seen.append(self.pk)
            if len(seen) == 2:
                raise DatabaseError("falla provocada")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Document, "save", save)
    client = login_as("add_document", member_of=mine)
    client.raise_request_exception = False

    response = bulk(client, doc_type, aircraft(mine), PDF, OTHER_PDF)

    assert response.status_code == 500
    assert Document.objects.count() == 0
    assert stored_files(documents_root) == []


@pytest.mark.parametrize("upload", [single, bulk])
def test_the_document_belongs_to_its_records_company(upload, doc_type, mine):
    client = login_as("add_document", member_of=mine)
    plane = aircraft(mine)

    upload(client, doc_type, plane, PDF)

    assert Document.objects.get().tenant_id == mine.pk


@pytest.mark.parametrize("upload", [single, bulk])
def test_another_companys_copy_is_neither_named_nor_reused(
    upload, doc_type, mine, theirs
):
    foreign = foreign_copy(doc_type, theirs)
    client = login_as("add_document", member_of=mine)

    response = upload(client, doc_type, aircraft(mine), PDF)

    assert response.status_code == 302
    document = Document.objects.exclude(pk=foreign.pk).get()
    assert document.file_path != foreign.file_path
    page = client.get(response.url)
    texts = " ".join(str(message) for message in page.context["messages"])
    assert foreign.title not in texts


@pytest.mark.parametrize("upload", [single, bulk])
def test_a_copy_of_the_same_company_is_reused_and_named(
    upload, doc_type, mine, documents_root
):
    client = login_as("add_document", member_of=mine)
    plane = aircraft(mine)
    single(client, doc_type, plane)
    first = Document.objects.get()

    response = upload(client, doc_type, plane, PDF)

    second = Document.objects.exclude(pk=first.pk).get()
    assert second.file_path == first.file_path
    assert len(stored_files(documents_root)) == 1
    texts = " ".join(str(m) for m in client.get(response.url).context["messages"])
    assert first.title in texts
