"""LV-469: «Informe de incidente» como tipo propio, aparte de la investigación."""

from importlib import import_module

import pytest
from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command

from apps.compliance.forms import DocumentForm, selectable_document_types
from apps.compliance.management.commands.seed_document_types import (
    DOCUMENT_TYPE_GUIDE,
    DOCUMENT_TYPES,
)
from apps.compliance.models import Document, DocumentType
from apps.compliance.upload_context import suggested_codes_for
from apps.registry.models import CostCenter

migration = import_module("apps.compliance.migrations.0033_lv469_incident_report_type")

REPORT = "incident-report"
INVESTIGATION = "incident-investigation-record"
FLAGS = (
    "category",
    "requires_expiry",
    "requires_issue_date",
    "is_insurance",
    "is_operational_record",
    "is_active",
)


def _flags(code):
    kind = DocumentType.objects.get(code=code)
    return tuple(getattr(kind, field) for field in FLAGS)


@pytest.fixture
def catalog(db):
    """El catálogo completo: la base de pruebas sólo trae lo que crean las migraciones."""
    call_command("seed_document_types")


@pytest.mark.django_db
class TestTheMigrationCreatesIt:
    def test_migrate_alone_leaves_it_in_the_catalog(self):
        kind = DocumentType.objects.get(code=REPORT)
        assert kind.name == "Informe de incidente"
        assert (
            kind.description
            == "Reporte inicial del hecho: qué pasó, daños y declaración"
        )
        assert len(kind.description) <= 200
        assert "(" not in kind.name


@pytest.mark.usefixtures("catalog")
class TestTheTypeExists:
    def test_it_has_the_same_flags_as_the_investigation(self):
        assert _flags(REPORT) == _flags(INVESTIGATION)

    def test_it_is_offered_where_the_investigation_is(self):
        # Ninguno de los dos lleva sugerencia por registro: valen para cualquier
        # sujeto documentable, igual que la investigación.
        assert (REPORT in suggested_codes_for("registry", "costcenter")) == (
            INVESTIGATION in suggested_codes_for("registry", "costcenter")
        )
        codes = [kind.code for kind in selectable_document_types()]
        assert REPORT in codes and INVESTIGATION in codes

    def test_the_report_sorts_right_before_the_investigation(self):
        report = DocumentType.objects.get(code=REPORT)
        investigation = DocumentType.objects.get(code=INVESTIGATION)
        assert report.category == investigation.category
        assert report.sort_order < investigation.sort_order
        ordered = [
            kind.code for kind in DocumentType.objects.filter(category=report.category)
        ]
        assert ordered.index(REPORT) + 1 == ordered.index(INVESTIGATION)

    def test_the_investigation_keeps_its_code_and_name_but_says_what_it_is(self):
        kind = DocumentType.objects.get(code=INVESTIGATION)
        assert kind.name == "Investigación de incidente"
        assert "investigación posterior al informe" in kind.description


@pytest.mark.django_db
class TestTheSeed:
    def test_it_is_idempotent(self):
        call_command("seed_document_types")
        call_command("seed_document_types")
        assert DocumentType.objects.filter(code=REPORT).count() == 1
        assert DocumentType.objects.filter(code=INVESTIGATION).count() == 1

    def test_it_creates_both_on_a_fresh_catalog(self):
        DocumentType.objects.filter(code__in=(REPORT, INVESTIGATION)).delete()
        call_command("seed_document_types")
        assert _flags(REPORT) == _flags(INVESTIGATION)
        assert DocumentType.objects.get(code=REPORT).sort_order == 30

    def test_the_seed_and_the_migration_agree(self):
        row = next(row for row in DOCUMENT_TYPES if row[0] == REPORT)
        assert row[1] == migration.NEW_TYPE["name"]
        assert row[5] == migration.NEW_TYPE["category"]
        assert DOCUMENT_TYPE_GUIDE[REPORT][0] == migration.NEW_TYPE["description"]
        assert DOCUMENT_TYPE_GUIDE[REPORT][2] == migration.NEW_TYPE["sort_order"]
        assert (
            DOCUMENT_TYPE_GUIDE[INVESTIGATION][0]
            == migration.INVESTIGATION_DESCRIPTION[1]
        )


@pytest.mark.usefixtures("catalog")
class TestTheDataMigration:
    def _old_state(self):
        DocumentType.objects.filter(code=REPORT).delete()
        DocumentType.objects.filter(code=INVESTIGATION).update(
            description=migration.INVESTIGATION_DESCRIPTION[0]
        )

    def test_it_creates_the_type_and_clarifies_the_investigation(self):
        self._old_state()

        migration.apply_report_type(apps, None)

        assert DocumentType.objects.filter(code=REPORT).count() == 1
        assert (
            DocumentType.objects.get(code=INVESTIGATION).description
            == migration.INVESTIGATION_DESCRIPTION[1]
        )

    def test_it_is_idempotent_and_respects_an_edited_description(self):
        self._old_state()
        DocumentType.objects.filter(code=INVESTIGATION).update(description="Propia")

        migration.apply_report_type(apps, None)
        migration.apply_report_type(apps, None)

        assert DocumentType.objects.filter(code=REPORT).count() == 1
        assert DocumentType.objects.get(code=INVESTIGATION).description == "Propia"

    def test_the_reverse_restores_the_text_and_drops_the_unused_type(self):
        migration.revert_report_type(apps, None)

        assert not DocumentType.objects.filter(code=REPORT).exists()
        assert (
            DocumentType.objects.get(code=INVESTIGATION).description
            == migration.INVESTIGATION_DESCRIPTION[0]
        )

    def test_the_reverse_keeps_the_type_when_it_already_has_documents(self):
        centre = CostCenter.objects.create(code="CC684", name="Faena ficticia")
        Document.objects.create(
            title="Informe",
            doc_type=DocumentType.objects.get(code=REPORT),
            content_type=ContentType.objects.get_for_model(CostCenter),
            object_id=centre.pk,
            file_path="rec/informe.pdf",
            issue_date="2026-11-20",
        )

        migration.revert_report_type(apps, None)

        assert DocumentType.objects.filter(code=REPORT).exists()


def _form(kind, entity_type, object_id):
    return DocumentForm(
        data={
            "doc_type": kind.pk,
            "entity_type": entity_type.pk,
            "object_id": str(object_id),
            "title": "Informe de incidente · CC ficticio",
            "issue_date": "2026-11-20",
        }
    )


@pytest.mark.django_db
class TestUploading:
    def test_a_report_can_be_attached_to_a_cost_center(self):
        centre = CostCenter.objects.create(code="CC684", name="Faena ficticia")
        form = _form(
            DocumentType.objects.get(code=REPORT),
            ContentType.objects.get_for_model(CostCenter),
            centre.pk,
        )
        form.is_valid()

        assert "doc_type" not in form.errors
        assert "entity_type" not in form.errors
        assert "object_id" not in form.errors
        assert "issue_date" not in form.errors

    def test_it_is_refused_for_a_subject_that_cannot_hold_documents(self):
        centre = CostCenter.objects.create(code="CC684", name="Faena ficticia")
        form = _form(
            DocumentType.objects.get(code=REPORT),
            ContentType.objects.get_for_model(DocumentType),
            centre.pk,
        )
        form.is_valid()

        assert "entity_type" in form.errors
