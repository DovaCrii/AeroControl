"""LV-476: una alerta cuyo sujeto ya terminó no es trabajo pendiente de nadie.

Pedido del usuario: *"simplificar las alertas, dejar los críticos, no las cartas de los
mandantes"*. Tres causas verificadas contra el código:

(a) las cartas subidas a un permiso toman **la fecha del permiso** (`LV-297`/`LV-299`),
    así que un permiso producía tres filas para un solo vencimiento;
(b) `generate_alerts` sólo dejó de **crear** alertas de lo terminal; las ya abiertas de un
    permiso caducado o reemplazado seguían «Atrasadas»;
(c) la lista de vencimientos del panel sin faena elegida no excluía permisos reemplazados ni
    de faenas sin operación, ni los documentos de unos y otros.

Las fechas se fijan respecto de `today` real a propósito: son relativas y no dependen del día.
"""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.utils import timezone

from apps.compliance.alerts import close_alerts_of_finished_subjects
from apps.compliance.expirations import upcoming_expirations
from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter

TODAY = timezone.localdate()


@pytest.fixture
def site(db):
    return CostCenter.objects.create(code="CC476", name="Faena", operates_flights=True)


@pytest.fixture
def rules(db):
    permit_rule = AlertRule.objects.create(
        name="Permisos de vuelo por vencer",
        entity_type="operations.flightpermission",
        field_to_watch="valid_until",
        days_before_expiry=30,
    )
    document_rule = AlertRule.objects.create(
        name="Documentos por vencer",
        entity_type="compliance.document",
        field_to_watch="expiry_date",
        days_before_expiry=30,
    )
    return permit_rule, document_rule


@pytest.fixture
def doc_type(db):
    return DocumentType.objects.create(code="carta", name="Carta del mandante")


def _permit(site, number, *, status="approved", start=-60, end=10):
    return FlightPermission.objects.create(
        cost_center=site,
        purpose="photogrammetry",
        status=status,
        permission_number=number,
        location="Sitio ficticio",
        area_type="unpopulated",
        valid_from=TODAY + timedelta(days=start),
        valid_until=TODAY + timedelta(days=end),
    )


def _letter(subject, doc_type, title, expiry):
    return Document.objects.create(
        title=title,
        doc_type=doc_type,
        content_type=ContentType.objects.get_for_model(type(subject)),
        object_id=subject.pk,
        issue_date=TODAY - timedelta(days=60),
        expiry_date=expiry,
        is_current_version=True,
    )


def _open_subjects():
    return set(
        Alert.objects.filter(is_resolved=False, is_active=True).values_list(
            "object_id", flat=True
        )
    )


class TestTheSameExpiryIsNotShownThreeTimes:
    @pytest.mark.django_db
    def test_letters_with_the_permit_dates_do_not_alert(self, site, rules, doc_type):
        permit = _permit(site, "P-1")
        carta = _letter(permit, doc_type, "Carta 1", permit.valid_until)
        autorizacion = _letter(permit, doc_type, "Autorizacion", permit.valid_until)

        call_command("generate_alerts")

        assert _open_subjects() == {permit.pk}
        assert carta.pk not in _open_subjects()
        assert autorizacion.pk not in _open_subjects()

    @pytest.mark.django_db
    def test_a_letter_with_its_own_date_keeps_its_alert(self, site, rules, doc_type):
        """Sólo se descarta la fecha **copiada**: una distinta es otro hecho."""
        permit = _permit(site, "P-1")
        own = _letter(permit, doc_type, "Seguro propio", TODAY + timedelta(days=5))

        call_command("generate_alerts")

        assert own.pk in _open_subjects()

    @pytest.mark.django_db
    def test_the_panel_list_shows_the_permit_once(self, site, doc_type):
        permit = _permit(site, "P-1")
        _letter(permit, doc_type, "Carta 1", permit.valid_until)
        _letter(permit, doc_type, "Carta 2", permit.valid_until)

        rows = upcoming_expirations(TODAY, TODAY + timedelta(days=30))

        assert [row["label"] for row in rows] == [permit.internal_folio]

    @pytest.mark.django_db
    def test_an_existing_open_duplicate_is_closed_not_deleted(
        self, site, rules, doc_type
    ):
        """Lo ya escrito antes del arreglo se **resuelve** con motivo; nunca se borra."""
        permit = _permit(site, "P-1")
        carta = _letter(permit, doc_type, "Carta 1", permit.valid_until)
        Alert.objects.create(
            alert_rule=rules[1],
            content_type=ContentType.objects.get_for_model(Document),
            object_id=carta.pk,
            watched_value=carta.expiry_date.isoformat(),
            message="x",
        )

        assert close_alerts_of_finished_subjects() == 1

        alert = Alert.objects.get(object_id=carta.pk)
        assert alert.is_resolved and alert.is_active
        assert alert.resolution_reason
        assert close_alerts_of_finished_subjects() == 0, "idempotente"


class TestAFinishedPermitStopsBeingPending:
    @pytest.mark.django_db
    def test_an_open_alert_of_an_expired_permit_is_closed(self, site, rules):
        permit = _permit(site, "P-1", start=-100, end=10)
        call_command("generate_alerts")
        assert permit.pk in _open_subjects()
        FlightPermission.objects.filter(pk=permit.pk).update(status="expired")

        call_command("generate_alerts")

        assert permit.pk not in _open_subjects()
        assert Alert.objects.filter(object_id=permit.pk, is_resolved=True).exists()

    @pytest.mark.django_db
    def test_a_lapsed_permit_replaced_by_a_live_one_is_closed(self, site, rules):
        """(b): el viejo sigue `approved` pero ya hay otro vigente que cubre la faena."""
        old = _permit(site, "P-OLD", start=-120, end=-5)
        new = _permit(site, "P-NEW", start=-5, end=80)
        Alert.objects.create(
            alert_rule=rules[0],
            content_type=ContentType.objects.get_for_model(FlightPermission),
            object_id=old.pk,
            watched_value=old.valid_until.isoformat(),
            message="x",
        )

        call_command("generate_alerts")

        assert old.pk not in _open_subjects()
        assert new.pk not in _open_subjects(), "el vigente no alerta (80 días)"

    @pytest.mark.django_db
    def test_a_lapsed_permit_nobody_replaces_stays_pending(self, site, rules):
        """Contraprueba: sin otro vigente, vencido sigue siendo trabajo (urgente)."""
        old = _permit(site, "P-OLD", start=-120, end=-5)

        call_command("generate_alerts")

        assert old.pk in _open_subjects()

    @pytest.mark.django_db
    def test_expire_permissions_closes_the_alerts_of_the_permit_and_its_letters(
        self, site, rules, doc_type
    ):
        permit = _permit(site, "P-1", start=-100, end=-1)
        own = _letter(permit, doc_type, "Seguro propio", TODAY - timedelta(days=3))
        Alert.objects.create(
            alert_rule=rules[0],
            content_type=ContentType.objects.get_for_model(FlightPermission),
            object_id=permit.pk,
            watched_value=permit.valid_until.isoformat(),
            message="x",
        )
        Alert.objects.create(
            alert_rule=rules[1],
            content_type=ContentType.objects.get_for_model(Document),
            object_id=own.pk,
            watched_value=own.expiry_date.isoformat(),
            message="x",
        )

        call_command("expire_permissions")

        assert _open_subjects() == set()

    @pytest.mark.django_db
    def test_a_site_without_operation_does_not_keep_pending_alerts(self, rules):
        closed = CostCenter.objects.create(
            code="CC477",
            name="Cerrada",
            contract_status="closed",
            operates_flights=True,
        )
        permit = _permit(closed, "P-9")
        Alert.objects.create(
            alert_rule=rules[0],
            content_type=ContentType.objects.get_for_model(FlightPermission),
            object_id=permit.pk,
            watched_value=permit.valid_until.isoformat(),
            message="x",
        )

        call_command("generate_alerts")

        assert _open_subjects() == set()


class TestThePanelWithoutASelectedSite:
    @pytest.mark.django_db
    def test_closed_site_and_replaced_permits_are_not_listed(self, site, doc_type):
        closed = CostCenter.objects.create(
            code="CC478",
            name="Cerrada",
            contract_status="closed",
            operates_flights=True,
        )
        in_closed = _permit(closed, "P-C")
        _letter(in_closed, doc_type, "Carta cerrada", TODAY + timedelta(days=3))
        old = _permit(site, "P-OLD", start=-120, end=-5)
        _letter(old, doc_type, "Carta del viejo", TODAY - timedelta(days=5))
        live = _permit(site, "P-LIVE", start=-5, end=20)

        rows = upcoming_expirations(TODAY, TODAY + timedelta(days=30))

        assert [row["label"] for row in rows] == [live.internal_folio]
