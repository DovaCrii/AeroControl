"""LV-482: el formulario de carga dice qué fecha pide, y el helper de sugerencia por nombre.

Decisión de producto: la fecha del documento es **la fecha escrita en el documento**
(la del informe), no la del hecho; no hay fecha por defecto (pregunta abierta).
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.utils.translation import gettext, override

from apps.compliance.document_suggest import (
    normalize_filename,
    suggest_document_type,
)
from apps.compliance.forms import (
    ISSUE_DATE_HELP,
    ISSUE_DATE_OPTIONAL_HELP,
    ISSUE_DATE_PERMIT_HELP,
    ISSUE_DATE_REQUIRED_ERROR,
    DocumentBulkUploadForm,
    DocumentForm,
    ordered_entity_types,
)
from apps.compliance.models import DocumentType
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter


@pytest.fixture
def types(db):
    call_command("seed_document_types")
    return {t.code: t for t in DocumentType.objects.all()}


def _ct(model):
    return ContentType.objects.get_for_model(model)


class TestIssueDateHelp:
    @pytest.mark.django_db
    def test_a_cost_center_never_mentions_flight_permits(self, types):
        form = DocumentForm(
            initial={
                "entity_type": _ct(CostCenter).pk,
                "doc_type": types["incident-report"].pk,
            }
        )
        help_text = str(form.fields["issue_date"].help_text)

        assert form.fields["issue_date"].help_text == ISSUE_DATE_HELP
        assert "permit" not in help_text.lower()
        assert "permiso" not in help_text.lower()

    @pytest.mark.django_db
    def test_a_flight_permit_keeps_the_leave_blank_phrase(self, types):
        form = DocumentForm(initial={"entity_type": _ct(FlightPermission).pk})

        assert form.fields["issue_date"].help_text == ISSUE_DATE_PERMIT_HELP

    @pytest.mark.django_db
    def test_a_type_without_issue_date_says_it_is_optional(self, types):
        registration = types["aircraft-registration"]
        assert registration.requires_issue_date is False
        form = DocumentForm(
            initial={
                "entity_type": _ct(CostCenter).pk,
                "doc_type": registration.pk,
            }
        )

        assert form.fields["issue_date"].help_text == ISSUE_DATE_OPTIONAL_HELP

    @pytest.mark.django_db
    def test_a_blank_form_uses_the_general_help(self, types):
        assert DocumentForm().fields["issue_date"].help_text == ISSUE_DATE_HELP

    @pytest.mark.django_db
    def test_the_bulk_form_explains_the_date_too(self, types):
        form = DocumentBulkUploadForm()

        assert form.fields["issue_date"].help_text == ISSUE_DATE_HELP

    @pytest.mark.django_db
    def test_the_help_and_the_error_are_translated(self, types):
        for message in (
            ISSUE_DATE_HELP,
            ISSUE_DATE_OPTIONAL_HELP,
            ISSUE_DATE_REQUIRED_ERROR,
        ):
            with override("en"):
                english = str(message)
            with override("es"):
                assert str(message) != english


def _data(doc_type, centre, **extra):
    data = {
        "doc_type": doc_type.pk,
        "entity_type": _ct(CostCenter).pk,
        "object_id": str(centre.pk),
        "title": "Informe",
    }
    data.update(extra)
    return data


@pytest.fixture
def centre(db):
    return CostCenter.objects.create(code="CC 684", name="Faena")


class TestMissingIssueDateError:
    @pytest.mark.django_db
    def test_a_type_that_requires_it_gets_the_specific_error(self, types, centre):
        required = types["liability-insurance"]
        assert required.requires_issue_date is True
        form = DocumentForm(data=_data(required, centre))
        form.is_valid()

        assert form.errors["issue_date"] == [str(ISSUE_DATE_REQUIRED_ERROR)]

    @pytest.mark.django_db
    def test_the_bulk_form_gives_the_same_error(self, types, centre):
        required = types["liability-insurance"]
        form = DocumentBulkUploadForm(data=_data(required, centre))
        form.is_valid()

        assert form.errors["issue_date"] == [str(ISSUE_DATE_REQUIRED_ERROR)]

    @pytest.mark.django_db
    def test_a_date_clears_the_error(self, types, centre):
        required = types["liability-insurance"]
        form = DocumentForm(data=_data(required, centre, issue_date="2026-11-30"))
        form.is_valid()

        assert "issue_date" not in form.errors


class TestEntityTypeRejection:
    # La rama de clean es una defensa: el queryset ya acota los tipos.
    @pytest.mark.django_db
    def test_an_undocumentable_entity_type_gets_a_translated_error(self, types, centre):
        form = DocumentForm(
            data={
                "doc_type": types["liability-insurance"].pk,
                "entity_type": _ct(DocumentType).pk,
                "object_id": "x",
            }
        )
        # Se amplía el queryset para llegar a la defensa de `clean`.
        form.fields["entity_type"].queryset = ContentType.objects.all()
        message = "This entity type cannot receive compliance documents."
        with override("es"):
            form.is_valid()
            assert form.errors["entity_type"] == [gettext(message)]
            assert gettext(message) != message


class TestSelectorOrder:
    @pytest.mark.django_db
    def test_entity_types_follow_the_visible_label(self, types):
        labels = [str(form_label(ct)) for ct in ordered_entity_types()]

        assert len(labels) == 9
        assert labels == sorted(labels, key=natural)

    @pytest.mark.django_db
    def test_records_are_listed_by_code_in_natural_order(self, types):
        for code in ("CC 684", "CC 99", "CC 100"):
            CostCenter.objects.create(code=code, name=f"Faena {code}")
        form = DocumentForm(initial={"entity_type": _ct(CostCenter).pk})

        shown = [label for _value, label in form.fields["object_id"].choices]

        assert shown == sorted(shown, key=natural)
        assert shown.index(next(s for s in shown if "CC 99" in s)) < shown.index(
            next(s for s in shown if "CC 100" in s)
        )

    @pytest.mark.django_db
    def test_the_bulk_form_orders_records_too(self, types):
        for code in ("CC 20", "CC 3"):
            CostCenter.objects.create(code=code, name=code)
        form = DocumentBulkUploadForm(initial={"entity_type": _ct(CostCenter).pk})

        shown = [label for _value, label in form.fields["object_id"].choices]

        assert shown.index(next(s for s in shown if "CC 3" in s)) < shown.index(
            next(s for s in shown if "CC 20" in s)
        )


def form_label(content_type):
    from apps.compliance.forms import DOCUMENTABLE_MODEL_LABELS

    return DOCUMENTABLE_MODEL_LABELS[(content_type.app_label, content_type.model)]


def natural(text):
    from apps.compliance.forms import _natural_key

    return _natural_key(text)


ALL = [
    "incident-report",
    "incident-investigation-record",
    "liability-insurance",
    "jac-insurance-approval",
    "jac-insurance-request",
    "aircraft-registration",
]


class TestSuggestDocumentType:
    @pytest.mark.parametrize(
        ("filename", "expected"),
        [
            ("Informe_incidente_CC684_2026-11-30.pdf", "incident-report"),
            ("informe de incidente.PDF", "incident-report"),
            ("Incident Report CC 684.pdf", "incident-report"),
            ("Investigación de incidente 12.pdf", "incident-investigation-record"),
            ("Poliza RC drone.pdf", "liability-insurance"),
            ("Póliza_seguro_RPA-5534.pdf", "liability-insurance"),
            ("seguro.pdf", "liability-insurance"),
            ("Solicitud aprobación seguro JAC.pdf", "jac-insurance-request"),
            ("Resolucion JAC seguro RPA.pdf", "jac-insurance-approval"),
            ("Certificado de inscripcion RPA-7213.pdf", "aircraft-registration"),
            ("certificado_de_inscripción.pdf", "aircraft-registration"),
        ],
    )
    def test_each_pattern_picks_its_code(self, filename, expected):
        assert suggest_document_type(filename, ALL) == expected

    @pytest.mark.parametrize(
        "filename",
        ["", "scan0001.pdf", "informe mensual.pdf", "foto drone.jpg", "carta.pdf"],
    )
    def test_no_clear_match_gives_none(self, filename):
        assert suggest_document_type(filename, ALL) is None

    def test_a_code_not_among_the_candidates_is_never_proposed(self):
        assert (
            suggest_document_type("informe incidente.pdf", ["liability-insurance"])
            is None
        )
        assert suggest_document_type("informe incidente.pdf", []) is None

    def test_accepts_document_type_objects(self):
        class Fake:
            code = "incident-report"

        assert suggest_document_type("incidente.pdf", [Fake()]) == "incident-report"

    def test_the_folder_and_extension_are_ignored(self):
        assert normalize_filename("C:\\seguro\\scan0001.pdf") == "scan0001"
        assert suggest_document_type("C:\\incidente\\scan0001.pdf", ALL) is None

    @pytest.mark.django_db
    def test_every_code_the_rules_name_is_seeded(self, types):
        from apps.compliance.document_suggest import _RULES

        assert {code for code, _p, _e in _RULES} <= set(types)
