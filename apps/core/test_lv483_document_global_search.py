"""LV-483: la búsqueda global lleva al documento y lo encuentra por tipo y sujeto.

Antes los documentos se buscaban solo por título y el resultado llevaba a la lista sin
filtrar. Datos ficticios; mismo fixture de dos empresas que LV-372.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.compliance.models import Document, DocumentType
from apps.compliance.test_lv372_tenant_scope import TODAY, world  # noqa: F401
from apps.core.testing import login_as
from apps.registry.models import Aircraft


def _document(row, doc_type, title):
    return Document.objects.create(
        title=title,
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=row["aircraft"].pk,
        issue_date=TODAY,
        tenant=row["tenant"],
    )


@pytest.fixture
def docs(world):  # noqa: F811
    incident = DocumentType.objects.create(
        code="t483-inc", name="Informe de incidente 483", reference_code="IR-483"
    )
    mine = _document(world["a"], incident, "Informe sin palabra clave A")
    theirs = _document(world["b"], incident, "Informe sin palabra clave B")
    return {"world": world, "type": incident, "mine": mine, "theirs": theirs}


def _client(docs, *extra):
    return login_as("view_document", *extra, member_of=docs["world"]["a"]["tenant"])


@pytest.mark.django_db
def test_a_document_result_opens_the_document_itself(docs):
    body = (
        _client(docs)
        .get(reverse("global-search"), {"q": "sin palabra clave A"})
        .content.decode()
    )
    assert reverse("document-detail", args=[docs["mine"].pk]) in body
    # LV-669: el menú vuelve a enlazar la lista; lo que se mira son los resultados.
    results = body[body.index("<main") : body.index("</main>")]
    assert f'href="{reverse("document-list")}"' not in results


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["incidente 483", "IR-483"])
def test_a_document_is_found_by_its_type_name_or_reference_code(docs, query):
    body = _client(docs).get(reverse("global-search"), {"q": query}).content.decode()
    assert docs["mine"].title in body
    assert docs["theirs"].title not in body


@pytest.mark.django_db
@pytest.mark.parametrize("query", ["RPA-A1", "Faena a"])
def test_a_document_is_found_by_its_subject(docs, query):
    body = (
        _client(docs, "view_aircraft", "view_costcenter")
        .get(reverse("global-search"), {"q": query})
        .content.decode()
    )
    assert docs["mine"].title in body
    assert docs["theirs"].title not in body


@pytest.mark.django_db
def test_the_subject_match_never_crosses_tenants(docs):
    body = _client(docs).get(reverse("global-search"), {"q": "RPA-B1"}).content.decode()
    assert docs["theirs"].title not in body


@pytest.mark.django_db
def test_without_view_document_no_document_is_listed(docs):
    client = login_as("view_aircraft", member_of=docs["world"]["a"]["tenant"])
    body = client.get(reverse("global-search"), {"q": "IR-483"}).content.decode()
    assert docs["mine"].title not in body
    body = client.get(reverse("global-search"), {"q": "RPA-A1"}).content.decode()
    assert docs["mine"].title not in body


@pytest.mark.django_db
def test_archived_documents_stay_out(docs):
    Document.objects.filter(pk=docs["mine"].pk).update(is_active=False)
    body = _client(docs).get(reverse("global-search"), {"q": "IR-483"}).content.decode()
    assert docs["mine"].title not in body


@pytest.mark.django_db
def test_query_budget_does_not_grow_with_the_documents(docs):
    for index in range(12):
        _document(docs["world"]["a"], docs["type"], f"Extra {index}")
    client = _client(docs, "view_aircraft", "view_costcenter", "view_operator")
    client.get(reverse("global-search"), {"q": "IR-483"})  # calienta ContentType
    with CaptureQueriesContext(connection) as queries:
        response = client.get(reverse("global-search"), {"q": "IR-483"})
    assert response.status_code == 200
    # Sesión, usuario, permisos y grupos son ajenos a la búsqueda: se cuentan las
    # consultas sobre los datos. El techo no crece con el número de documentos.
    own = [
        q["sql"]
        for q in queries
        if 'FROM "registry_' in q["sql"] or 'FROM "compliance_' in q["sql"]
    ]
    assert len(own) <= 8, [sql[:120] for sql in own]
