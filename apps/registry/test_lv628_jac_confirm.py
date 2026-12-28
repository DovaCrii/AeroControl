"""LV-628: la resolución JAC guardada sin permiso sólo se aplica confirmándola."""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse

from apps.compliance.models import Document
from apps.core.models import AuditEvent, OperationalTenant
from apps.core.testing import login_as
from apps.registry.insurance import sync_insurance_expiry
from apps.registry.models import Aircraft
from apps.registry import test_lv620_jac_resolution as lv620

END, FLOW_PERMS, TODAY = lv620.END, lv620.FLOW_PERMS, lv620.TODAY
aircraft, client_with, confirm = lv620.aircraft, lv620.client_with, lv620.confirm
pdf_file, resolution_pdf, review = lv620.pdf_file, lv620.resolution_pdf, lv620.review
# Las mismas fixtures (la de `documents_root` es `autouse`).
doc_type, documents_root = lv620.doc_type, lv620.documents_root

pytestmark = pytest.mark.django_db

OLD = TODAY + timedelta(days=30)
APPLY_PERMS = ("view_aircraft", "change_aircraft", "view_document")


def held(doc_type, **extra):
    """Una aeronave con un seguro viejo y una resolución subida sin permiso."""
    plane = aircraft(insurance_expiry=OLD, insurance_status="active", **extra)
    client = login_as(*FLOW_PERMS, member_of=extra.get("tenant"))
    assert confirm(client, review(client, resolution_pdf(), plane)).status_code == 302
    plane.refresh_from_db()
    assert plane.insurance_expiry == OLD
    return plane, Document.objects.get(object_id=plane.pk)


def other_document(doc_type, plane, expiry=OLD, **extra):
    return Document.objects.create(
        title="Otra",
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=plane.pk,
        expiry_date=expiry,
        **extra,
    )


def apply_url(plane, document):
    return reverse("aircraft-jac-apply", args=[plane.pk, document.pk])


def unchanged(plane):
    plane.refresh_from_db()
    return plane.insurance_expiry == OLD


def test_a_later_save_without_a_user_does_not_apply_it(doc_type):
    plane, document = held(doc_type)

    document.notes = "revisado"
    document.save()
    sync_insurance_expiry(plane)

    assert unchanged(plane)


def test_saving_another_resolution_does_not_drag_the_held_one(doc_type):
    plane, _document = held(doc_type)

    other_document(doc_type, plane)

    assert unchanged(plane)


def test_a_cleanup_without_a_user_does_not_apply_it(doc_type, documents_root):
    plane, _document = held(doc_type)
    old = other_document(doc_type, plane)
    (documents_root / "viejo.pdf").write_bytes(b"%PDF-1.4")
    Document.objects.filter(pk=old.pk).update(is_active=False, file_path="viejo.pdf")

    call_command("cleanup_documents", "--older-than-days", "0", "--execute")

    assert not (documents_root / "viejo.pdf").exists()
    assert unchanged(plane)


def test_a_new_version_of_a_held_resolution_stays_held(doc_type):
    plane, document = held(doc_type)
    client = client_with("view_document", "change_document")

    response = client.post(
        reverse("document-replace", args=[document.pk]),
        {
            "file": pdf_file(resolution_pdf()),
            "entity_type": str(document.content_type_id),
            "object_id": str(plane.pk),
            "issue_date": TODAY.isoformat(),
            "doc_type": str(doc_type.pk),
            "expiry_date": END.isoformat(),
            "title": "Versión nueva",
        },
    )

    assert response.status_code == 302, response.context["form"].errors
    assert Document.objects.filter(object_id=plane.pk).count() == 2
    assert unchanged(plane)


def test_the_aircraft_page_shows_current_and_new_with_a_button(doc_type):
    plane, document = held(doc_type)

    page = login_as(*APPLY_PERMS).get(plane.get_absolute_url()).content.decode()

    notice = page.split("data-jac-pending")[1].split("</div>")[0]
    assert OLD.strftime("%d-%m-%Y") in notice
    assert END.strftime("%d-%m-%Y") in notice
    assert apply_url(plane, document) in notice


def test_without_edit_permission_there_is_a_notice_but_no_button(doc_type):
    plane, document = held(doc_type)

    client = login_as("view_aircraft", "view_document")
    page = client.get(plane.get_absolute_url()).content.decode()

    assert "data-jac-pending" in page
    assert apply_url(plane, document) not in page


def test_an_explicit_confirmation_applies_it_and_is_audited(doc_type):
    plane, document = held(doc_type)
    client = login_as(*APPLY_PERMS)

    response = client.post(apply_url(plane, document))

    assert response.status_code == 302
    plane.refresh_from_db()
    assert plane.insurance_expiry == END
    event = AuditEvent.objects.get(action="jac_resolution_applied")
    assert event.object_id == str(plane.pk)
    assert event.actor == client.user
    assert (
        "data-jac-pending" not in client.get(plane.get_absolute_url()).content.decode()
    )


@pytest.mark.parametrize("missing", ["change_aircraft", "view_document"])
def test_confirming_needs_both_permissions(missing, doc_type):
    plane, document = held(doc_type)
    client = login_as(*[p for p in APPLY_PERMS if p != missing])

    assert client.post(apply_url(plane, document)).status_code == 403
    assert unchanged(plane)


def test_confirming_is_scoped_to_the_company_and_to_post(doc_type):
    mine = OperationalTenant.objects.create(name="Mia", slug="mia")
    other = OperationalTenant.objects.create(name="Otra", slug="otra")
    plane, document = held(doc_type, tenant=other)
    stranger = login_as(*APPLY_PERMS, member_of=mine)

    assert stranger.post(apply_url(plane, document)).status_code == 404
    owner = login_as(*APPLY_PERMS, "add_aircraft", member_of=other)
    assert owner.get(apply_url(plane, document)).status_code == 405
    assert unchanged(plane)


def test_a_document_of_another_aircraft_is_not_applied(doc_type):
    plane, document = held(doc_type)
    another = aircraft("RPA-9999")

    response = login_as(*APPLY_PERMS).post(apply_url(another, document))

    assert response.status_code == 404
    another.refresh_from_db()
    assert another.insurance_expiry is None
