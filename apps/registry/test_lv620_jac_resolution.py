"""LV-620..LV-623: leer la Resolución Exenta de la JAC, confirmarla y mostrarla.

PDF y datos **sintéticos**: registro 1.234, aseguradora «Seguros Ficticios S.A.»,
operador «EMPRESA DE PRUEBA S.A.», firmante inventado. El almacenamiento apunta a
`tmp_path`.
"""

import io
import re
from datetime import date, timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader, PdfWriter
from pypdf.generic import (
    ArrayObject,
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
    NumberObject,
    TextStringObject,
)
from reportlab.pdfgen import canvas

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.compliance.storage import get_document_storage
from apps.core.models import AuditEvent, OperationalTenant
from apps.core.testing import login_as
from apps.registry import jac_reader
from apps.registry.jac_views import PENDING_PREFIX, JacResolutionForm
from apps.registry.models import Aircraft, InsuranceHistory, JacInsuranceResolution

pytestmark = pytest.mark.django_db

TODAY = timezone.localdate()
START = TODAY - timedelta(days=4)
END = TODAY + timedelta(days=360)
SIGNED = TODAY - timedelta(days=1)
MONTHS = list(jac_reader.MONTHS)[:12]
MONTHS[8] = "septiembre"
PERMS = ("view_aircraft", "change_aircraft", "add_document")
FLOW_PERMS = ("view_aircraft", "add_document")


def _spanish(day):
    month = [name for name, number in jac_reader.MONTHS.items() if number == day.month][
        0
    ]
    return f"{day.day} de {month} de {day.year}"


def _lines(registry="1.234", start=START, end=END, **blank):
    lines = [
        "APRUEBA SEGUROS RPA",
        "RESOLUCIÓN EXENTA Nº 9.876",
        "VISTOS: la Resolución Exenta Nº 604 de 2011; la Resolución Exenta N° 836;",
        "CONSIDERANDO:",
        "2. Que presentó copia de Certificado N° 77-2030, de la póliza de seguros N°",
        "5555 de Seguros Ficticios S.A.",
        "RESUELVO:",
        "1. APRUÉBASE el seguro para aeronaves RPA contenido en el Certificado N°",
        "77-2030 correspondiente a la póliza de seguros N° 5555 de Seguros Ficticios",
        "S.A., en los siguientes términos:",
        "OPERADOR : EMPRESA DE PRUEBA S.A",
        f"REGISTRO D.G.A.C. : N° {registry}",
        "SEGURO POR DAÑOS A TERCEROS : Sí",
        "ACTIVIDAD : Fotografía aérea",
        "ZONAS AUTORIZADAS DE VUELO : República de Chile, zona rural, jornada diurna",
        f"INICIO DE VIGENCIA : {_spanish(start)}",
        f"TÉRMINO DE VIGENCIA : {_spanish(end)}",
        "Será de responsabilidad del solicitante mantener los seguros.",
    ]
    return [
        line
        for line in lines
        if not any(line.startswith(key) for key in blank.values())
    ]


def _pdf(lines):
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    y = 800
    for line in lines:
        pdf.drawString(40, y, line)
        y -= 15
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _signed(data, shown=SIGNED, stamped=None):
    """Agrega un widget de firma con su apariencia «Fecha: AAAA.MM.DD» y/o su `/M`."""
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(data)))
    signature = DictionaryObject({NameObject("/Type"): NameObject("/Sig")})
    if stamped:
        signature[NameObject("/M")] = TextStringObject(
            f"D:{stamped:%Y%m%d}120000-03'00'"
        )
    widget = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Sig"),
            NameObject("/Rect"): ArrayObject([NumberObject(n) for n in (0, 0, 9, 9)]),
            NameObject("/V"): writer._add_object(signature),
        }
    )
    if shown:
        stream = DecodedStreamObject()
        stream.set_data(f"BT (Fecha: {shown:%Y.%m.%d} 12:00:00) Tj ET".encode())
        stream[NameObject("/Type")] = NameObject("/XObject")
        widget[NameObject("/AP")] = DictionaryObject(
            {NameObject("/N"): writer._add_object(stream)}
        )
    writer.pages[0][NameObject("/Annots")] = ArrayObject([writer._add_object(widget)])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def resolution_pdf(**kwargs):
    return _signed(_pdf(_lines(**kwargs)))


@pytest.fixture(autouse=True)
def documents_root(settings, tmp_path):
    settings.DOCUMENTS_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def doc_type():
    return DocumentType.objects.create(
        name="Resolución JAC que aprueba el seguro",
        code="jac-insurance-approval",
        requires_expiry=True,
    )


def aircraft(registration="RPA-1234", **extra):
    return Aircraft.objects.create(
        registration=registration,
        type="Multirotor",
        model="TEST",
        manufacturer="Maker",
        **extra,
    )


def client_with(*extra, perms=PERMS, **kwargs):
    return login_as(*perms, *extra, **kwargs)


def pdf_file(data, name="resolucion.pdf"):
    return SimpleUploadedFile(name, data, content_type="application/pdf")


def upload(client, data, plane=None):
    payload = {"file": pdf_file(data)}
    if plane:
        payload["aircraft"] = str(plane.pk)
    return client.post(reverse("jac-resolution-new"), payload)


def review(client, data, plane=None):
    response = upload(client, data, plane)
    assert response.status_code == 302, response.content.decode()
    assert response.url == reverse("jac-resolution-review")
    return client.get(response.url)


def token_of(response):
    return re.search(r'name="token" value="([^"]+)"', response.content.decode())[1]


def confirm_data(response, **changes):
    """Lo que el navegador enviaría: los valores iniciales del formulario."""
    form = response.context["form"]
    data = {"token": token_of(response)}
    for name in form.fields:
        value = form.initial.get(name)
        if value in (None, False, ""):
            continue
        data[name] = (
            str(value.pk)
            if isinstance(value, Aircraft)
            else value.isoformat()
            if isinstance(value, date)
            else "on"
            if value is True
            else value
        )
    data.update(changes)
    return data


def confirm(client, response, **changes):
    return client.post(
        reverse("jac-resolution-confirm"), confirm_data(response, **changes)
    )


def pending_files(root):
    folder = root / PENDING_PREFIX.split("/")[0]
    return list(folder.glob("jac-*")) if folder.exists() else []


# --- Lector ----------------------------------------------------------------------


class TestReader:
    def test_every_field_of_a_resolution_is_read(self):
        found = jac_reader.resolution_from_pdf(resolution_pdf())

        assert found.resolution_number == "9.876"
        assert found.signed_date == SIGNED
        assert (found.valid_from, found.valid_until) == (START, END)
        assert found.certificate_number == "77-2030"
        assert found.policy_number == "5555"
        assert found.insurer == "Seguros Ficticios S.A."
        assert found.dgac_registry == "1.234"
        assert found.activity == "Fotografía aérea"
        assert found.authorized_zones == (
            "República de Chile, zona rural, jornada diurna"
        )
        assert found.third_party_cover is True
        assert found.missing() == []

    def test_spanish_months_and_impossible_dates(self):
        assert jac_reader.spanish_date("24 de diciembre de 2026") == date(2026, 12, 24)
        assert jac_reader.spanish_date("1 de setiembre del 2027") == date(2027, 9, 1)
        assert jac_reader.spanish_date("31 de febrero de 2027") is None
        assert jac_reader.spanish_date("pronto") is None

    def test_a_missing_field_stays_empty_and_is_listed(self):
        found = jac_reader.read_resolution(
            "\n".join(_lines(x="ACTIVIDAD", y="INICIO DE VIGENCIA"))
        )

        assert found.activity is None and found.valid_from is None
        assert {"activity", "valid_from", "signed_date"} <= set(found.missing())
        assert found.valid_until == END

    def test_another_document_is_not_read(self):
        assert jac_reader.read_resolution("Resolución Exenta Nº 1 de la DGAC") is None
        assert jac_reader.resolution_from_pdf(b"%PDF-1.4 roto") is None

    def test_the_signature_date_falls_back_to_its_timestamp(self):
        plain = _pdf(_lines())

        assert jac_reader.signature_date(plain) is None
        stamped = _signed(plain, shown=None, stamped=SIGNED)
        assert jac_reader.signature_date(stamped) == SIGNED

    def test_registry_and_registration_compare_by_digits(self):
        assert jac_reader.registry_digits("N° 1.234") == "1234"
        assert jac_reader.registry_digits("RPA-01234") == "1234"
        assert jac_reader.registry_digits("") == ""


# --- Subir y revisar -------------------------------------------------------------


class TestReview:
    def test_uploading_saves_nothing_and_prefills_the_form(
        self, doc_type, documents_root
    ):
        plane = aircraft()

        response = review(client_with(), resolution_pdf(), plane)

        assert response.status_code == 200
        assert Document.objects.count() == 0
        assert JacInsuranceResolution.objects.count() == 0
        plane.refresh_from_db()
        assert plane.insurance_expiry is None
        initial = response.context["form"].initial
        assert initial["aircraft"] == plane
        assert initial["issue_date"] == SIGNED
        assert initial["expiry_date"] == END
        assert initial["policy_number"] == "5555"
        body = response.content.decode()
        assert 'data-jac-registry="match"' in body
        assert "data-jac-signature-date" in body
        assert "data-jac-missing" not in body

    def test_without_an_aircraft_the_registry_proposes_it(self, doc_type):
        plane = aircraft()
        aircraft("RPA-9999")

        response = review(client_with(), resolution_pdf())

        assert response.context["form"].initial["aircraft"] == plane

    def test_the_proposal_never_crosses_companies(self, doc_type):
        other = OperationalTenant.objects.create(name="Otra", slug="otra")
        mine = OperationalTenant.objects.create(name="Mia", slug="mia")
        foreign = aircraft(tenant=other)

        client = client_with(member_of=mine)
        response = review(client, resolution_pdf())

        assert response.context["form"].initial["aircraft"] is None
        assert 'data-jac-registry="none"' in response.content.decode()
        assert foreign not in response.context["form"].fields["aircraft"].queryset
        assert (
            client.get(
                f"{reverse('jac-resolution-new')}?aircraft={foreign.pk}"
            ).status_code
            == 404
        )
        data = confirm_data(response, aircraft=str(foreign.pk))
        assert client.post(reverse("jac-resolution-confirm"), data).status_code == 200
        assert Document.objects.count() == 0

    def test_an_unreadable_pdf_gives_the_manual_form(self, doc_type):
        plane = aircraft()
        client = client_with()

        response = review(client, _pdf(["Un papel cualquiera"]), plane)

        assert "data-jac-unreadable" in response.content.decode()
        response = confirm(
            client, response, issue_date=str(SIGNED), expiry_date=str(END)
        )
        assert response.status_code == 302
        plane.refresh_from_db()
        assert plane.insurance_expiry == END

    def test_the_fields_that_were_not_read_are_named(self, doc_type):
        response = review(
            client_with(), _signed(_pdf(_lines(x="ACTIVIDAD"))), aircraft()
        )

        body = response.content.decode()
        assert "data-jac-missing" in body
        assert str(response.context["missing"][0]) in body
        assert len(response.context["missing"]) == 1

    def test_only_pdfs_with_matching_content(self, doc_type, documents_root):
        client = client_with()
        url = reverse("jac-resolution-new")

        for name, data in (("a.txt", b"hola"), ("a.pdf", b"no es un pdf")):
            response = client.post(url, {"file": SimpleUploadedFile(name, data)})
            assert response.status_code == 200
            assert response.context["errors"]
        assert pending_files(documents_root) == []

    def test_the_template_draws_every_field(self, doc_type):
        plane = aircraft("RPA-9999")

        response = review(
            client_with("change_document"), resolution_pdf(registry="1.234"), plane
        )

        body = response.content.decode()
        for name in JacResolutionForm.base_fields:
            assert f'name="{name}"' in body, name


# --- Confirmar -------------------------------------------------------------------


class TestConfirm:
    def test_confirming_saves_the_paper_and_the_insurance(
        self, doc_type, documents_root, django_capture_on_commit_callbacks
    ):
        plane = aircraft(insurance_expiry=TODAY - timedelta(days=2))
        rule = AlertRule.objects.create(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
            days_before_expiry=30,
        )
        alert = Alert.objects.create(
            alert_rule=rule,
            content_type=ContentType.objects.get_for_model(Aircraft),
            object_id=plane.pk,
            message="por vencer",
        )
        client = client_with()
        response = review(client, resolution_pdf(), plane)

        with django_capture_on_commit_callbacks(execute=True):
            response = confirm(client, response)

        assert response.status_code == 302
        document = Document.objects.get()
        assert (document.issue_date, document.expiry_date) == (SIGNED, END)
        assert document.content_object == plane
        with get_document_storage().open(document.file_path) as stored:
            assert stored.read().startswith(b"%PDF")
        resolution = document.jac_resolution
        assert resolution.date_from_signature is True
        assert resolution.valid_from == START
        assert resolution.policy_number == "5555"
        assert resolution.activity == "Fotografía aérea"
        assert resolution.third_party_cover is True
        plane.refresh_from_db()
        assert plane.insurance_expiry == END
        assert plane.insurance_status == Aircraft.INSURANCE_STATUS_ACTIVE
        history = InsuranceHistory.objects.get(aircraft=plane)
        assert history.changed_by_user == client.user
        assert history.changed_by == client.user.get_username()
        alert.refresh_from_db()
        assert alert.is_resolved is True
        event = AuditEvent.objects.get(action="jac_resolution_confirmed")
        assert event.metadata["document"] == str(document.pk)
        assert "policy_number" in event.metadata["fields_from_pdf"]
        assert pending_files(documents_root) == []

    def test_a_typed_date_is_not_marked_as_the_signature(self, doc_type):
        client = client_with()
        response = review(client, resolution_pdf(), aircraft())

        confirm(client, response, issue_date=str(TODAY))

        assert JacInsuranceResolution.objects.get().date_from_signature is False

    def test_a_registry_that_differs_needs_explicit_confirmation(self, doc_type):
        plane = aircraft("RPA-9999")
        client = client_with()
        response = review(client, resolution_pdf(), plane)
        assert 'data-jac-registry="mismatch"' in response.content.decode()

        # Borrar la casilla del registro no salta el cotejo: manda lo leído.
        refused = confirm(client, response, dgac_registry="")

        assert refused.status_code == 200
        assert "confirm_mismatch" in refused.context["form"].errors
        assert Document.objects.count() == 0

        accepted = confirm(client, response, confirm_mismatch="on")
        assert accepted.status_code == 302
        assert Document.objects.get().object_id == plane.pk
        event = AuditEvent.objects.get(action="jac_resolution_confirmed")
        assert event.metadata["registry_mismatch_confirmed"] is True

    def test_an_older_resolution_does_not_move_the_validity_back(self, doc_type):
        later = END + timedelta(days=100)
        plane = aircraft(insurance_expiry=later)
        client = client_with()

        confirm(client, review(client, resolution_pdf(), plane))

        plane.refresh_from_db()
        assert plane.insurance_expiry == later

    def test_earlier_resolutions_are_replaced_only_with_change_document(self, doc_type):
        plane = aircraft()
        old = Document.objects.create(
            doc_type=doc_type,
            title="anterior",
            issue_date=TODAY - timedelta(days=360),
            expiry_date=TODAY + timedelta(days=5),
            content_type=ContentType.objects.get_for_model(Aircraft),
            object_id=plane.pk,
        )
        without = client_with()
        response = review(without, resolution_pdf(), plane)
        assert "replace_previous" not in response.context["form"].fields
        confirm(without, response, replace_previous="on")
        old.refresh_from_db()
        assert old.is_current_version is True

        editor = client_with("change_document")
        confirm(editor, review(editor, resolution_pdf(), plane))
        old.refresh_from_db()
        assert old.is_current_version is False

    def test_another_persons_token_is_rejected(self, doc_type):
        plane = aircraft()
        response = review(client_with(), resolution_pdf(), plane)

        intruder = client_with("change_document")
        refused = intruder.post(
            reverse("jac-resolution-confirm"), confirm_data(response)
        )

        assert refused.url == reverse("jac-resolution-new")
        assert Document.objects.count() == 0

    def test_cancelling_removes_the_provisional_file(self, doc_type, documents_root):
        plane = aircraft()
        client = client_with()
        response = review(client, resolution_pdf(), plane)
        assert len(pending_files(documents_root)) == 1

        client.post(reverse("jac-resolution-cancel"), {"token": token_of(response)})

        assert pending_files(documents_root) == []
        assert Document.objects.count() == 0


# --- Permisos --------------------------------------------------------------------


@pytest.mark.parametrize("missing", FLOW_PERMS)
def test_every_step_needs_to_see_aircraft_and_add_documents(missing, doc_type):
    client = client_with(perms=tuple(p for p in PERMS if p != missing))

    assert client.get(reverse("jac-resolution-new")).status_code == 403
    assert client.post(reverse("jac-resolution-new")).status_code == 403
    assert client.get(reverse("jac-resolution-review")).status_code == 403
    assert client.post(reverse("jac-resolution-confirm")).status_code == 403
    assert client.post(reverse("jac-resolution-cancel")).status_code == 403


def test_an_anonymous_visitor_is_sent_to_log_in(client):
    response = client.get(reverse("jac-resolution-new"))

    assert response.status_code == 302 and "login" in response.url


# --- Carga de documentos ---------------------------------------------------------


def document_post(client, doc_type, plane, data, **extra):
    payload = {
        "doc_type": str(doc_type.pk),
        "file": pdf_file(data),
        "entity_type": str(ContentType.objects.get_for_model(Aircraft).pk),
        "object_id": str(plane.pk) if plane else "",
        **extra,
    }
    return client.post(reverse("document-create"), payload)


class TestFromTheDocumentUpload:
    def test_the_resolution_is_read_instead_of_saved(self, doc_type):
        plane = aircraft()
        client = client_with()

        response = document_post(client, doc_type, plane, resolution_pdf(), notes="n")

        assert response.url == reverse("jac-resolution-review")
        assert Document.objects.count() == 0
        initial = client.get(response.url).context["form"].initial
        assert initial["aircraft"] == plane
        assert initial["expiry_date"] == END
        assert initial["notes"] == "n"

    def test_without_an_aircraft_it_is_proposed(self, doc_type):
        plane = aircraft()
        client = client_with()

        response = document_post(
            client, doc_type, None, resolution_pdf(), entity_type=""
        )

        assert client.get(response.url).context["form"].initial["aircraft"] == plane

    def test_what_was_typed_wins_over_what_was_read(self, doc_type):
        client = client_with()
        typed = str(END + timedelta(days=1))

        response = document_post(
            client, doc_type, aircraft(), resolution_pdf(), expiry_date=typed
        )

        initial = client.get(response.url).context["form"].initial
        assert initial["expiry_date"].isoformat() == typed


# --- Ficha -----------------------------------------------------------------------


class TestAircraftFile:
    def test_it_shows_what_the_resolution_authorizes(self, doc_type):
        plane = aircraft()
        client = client_with("view_document")
        confirm(client, review(client, resolution_pdf(), plane))

        body = client.get(reverse("aircraft-detail", args=[plane.pk])).content.decode()

        assert "data-jac-resolution" in body
        assert "Fotografía aérea" in body
        assert "zona rural, jornada diurna" in body
        assert f"{reverse('jac-resolution-new')}?aircraft={plane.pk}" in body

    def test_without_view_document_or_change_it_shows_neither(self, doc_type):
        plane = aircraft()
        writer = client_with()
        confirm(writer, review(writer, resolution_pdf(), plane))

        body = (
            login_as("view_aircraft")
            .get(reverse("aircraft-detail", args=[plane.pk]))
            .content.decode()
        )

        assert "data-jac-resolution" not in body
        assert reverse("jac-resolution-new") not in body


# --- Sin permiso para editar aeronaves --------------------------------------------


class TestWhoMayMoveTheInsurance:
    def test_without_change_aircraft_the_paper_is_saved_and_the_file_waits(
        self, doc_type
    ):
        before = TODAY - timedelta(days=2)
        plane = aircraft(insurance_expiry=before)
        client = login_as(*FLOW_PERMS, "view_document")

        response = review(client, resolution_pdf(), plane)
        assert "data-jac-no-change" in response.content.decode()
        done = confirm(client, response)

        assert done.status_code == 302
        assert Document.objects.get().expiry_date == END
        plane.refresh_from_db()
        assert plane.insurance_expiry == before
        assert plane.insurance_status != Aircraft.INSURANCE_STATUS_ACTIVE
        assert not InsuranceHistory.objects.filter(aircraft=plane).exists()
        page = client.get(done.url)
        assert "data-jac-pending" in page.content.decode()
        assert [m.level_tag for m in page.context["messages"]] == ["warning"]

    def test_the_generic_form_does_not_move_it_either(self, doc_type):
        plane = aircraft()
        client = login_as("add_document")

        response = document_post(
            client,
            doc_type,
            plane,
            _pdf(["foto"]),
            issue_date=str(SIGNED),
            expiry_date=str(END),
        )

        assert response.status_code == 302
        assert Document.objects.count() == 1
        plane.refresh_from_db()
        assert plane.insurance_expiry is None

    def test_with_change_aircraft_the_generic_form_moves_it(self, doc_type):
        plane = aircraft()
        client = login_as("add_document", "change_aircraft", "view_document")

        document_post(
            client,
            doc_type,
            plane,
            _pdf(["foto"]),
            issue_date=str(SIGNED),
            expiry_date=str(END),
        )

        plane.refresh_from_db()
        assert plane.insurance_expiry == END
        assert InsuranceHistory.objects.filter(changed_by_user=client.user).exists()

    def test_with_change_aircraft_nothing_is_left_pending(self, doc_type):
        plane = aircraft()
        client = client_with("view_document")

        done = confirm(client, review(client, resolution_pdf(), plane))

        assert "data-jac-pending" not in client.get(done.url).content.decode()


@pytest.mark.parametrize(
    "line, marker",
    [
        ("N° DE SERIE : OTRA123", 'data-jac-serial="mismatch"'),
        ("MATRÍCULA : RPA-7777", 'data-jac-registration="mismatch"'),
    ],
)
def test_another_identifier_on_the_paper_needs_confirmation(line, marker, doc_type):
    plane = aircraft(serial_number="SERIE999")
    lines = _lines()
    lines.insert(lines.index("OPERADOR : EMPRESA DE PRUEBA S.A"), line)
    client = client_with()
    response = review(client, _signed(_pdf(lines)), plane)
    assert marker in response.content.decode()

    assert confirm(client, response).status_code == 200
    assert Document.objects.count() == 0
    assert confirm(client, response, confirm_mismatch="on").status_code == 302
