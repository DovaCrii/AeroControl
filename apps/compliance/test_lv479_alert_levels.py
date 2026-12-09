"""LV-479: alertas críticas e informativas.

Decisión del usuario (2026-12-09): *"simplificar las alertas: dejar los críticos, no las cartas
de los mandantes"*. Crítica = permiso de vuelo vencido o por vencer (<= 30 días) sin otro permiso
vigente que cubra la faena, y seguro JAC vencido o por vencer de una aeronave operativa o nombrada.
Todo lo demás es informativo: se sigue generando, pero no cuenta en el rojo ni abre la bandeja.
Datos ficticios; las fechas son relativas a hoy.
"""

import importlib
from datetime import timedelta

import pytest
from django.apps import apps as django_apps
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.compliance.alerts import (
    CRITICAL_WINDOW_DAYS,
    classify,
    classify_subject,
    reclassify_open_alerts,
)
from apps.compliance.context_processors import unresolved_alert_count
from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter

TODAY = timezone.localdate()
CRITICAL = Alert.LEVEL_CRITICAL
INFO = Alert.LEVEL_INFO


@pytest.fixture
def site(db):
    return CostCenter.objects.create(code="CC479", name="Faena", operates_flights=True)


def _rule(name="Permisos de vuelo por vencer", days=30, **kwargs):
    defaults = {
        "entity_type": "operations.flightpermission",
        "field_to_watch": "valid_until",
    }
    defaults.update(kwargs)
    return AlertRule.objects.create(name=name, days_before_expiry=days, **defaults)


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


def _aircraft(site, registration="RPA-479", *, status="active", insurance=5):
    return Aircraft.objects.create(
        registration=registration,
        type="RPA",
        model="M3E",
        manufacturer="DJI",
        cost_center=site,
        status=status,
        insurance_expiry=TODAY + timedelta(days=insurance),
    )


def _alert(rule, subject, **kwargs):
    return Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(type(subject)),
        object_id=subject.pk,
        message="aviso ficticio",
        **kwargs,
    )


class TestPermitClassification:
    @pytest.mark.django_db
    def test_an_expiring_permit_without_cover_is_critical(self, site):
        rule = _rule()
        permit = _permit(site, "P-1", end=10)
        assert classify_subject(rule, permit, TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_an_expired_permit_without_cover_is_critical(self, site):
        rule = _rule()
        permit = _permit(site, "P-1", start=-90, end=-3)
        assert classify_subject(rule, permit, TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_another_approved_permit_covering_the_site_makes_it_informational(
        self, site
    ):
        rule = _rule()
        expiring = _permit(site, "P-1", end=10)
        _permit(site, "P-2", start=-5, end=80)
        assert classify_subject(rule, expiring, TODAY) == INFO

    @pytest.mark.django_db
    def test_a_covering_permit_of_another_site_does_not_count(self, site):
        other = CostCenter.objects.create(
            code="CC480", name="Otra", operates_flights=True
        )
        rule = _rule()
        expiring = _permit(site, "P-1", end=10)
        _permit(other, "P-2", start=-5, end=80)
        assert classify_subject(rule, expiring, TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_a_covering_permit_that_is_not_approved_does_not_count(self, site):
        rule = _rule()
        expiring = _permit(site, "P-1", end=10)
        _permit(site, "P-2", status="submitted", start=-5, end=80)
        assert classify_subject(rule, expiring, TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_beyond_the_window_is_informational(self, site):
        rule = _rule(days=45, name="Permisos: pedir carta (T-45)")
        permit = _permit(site, "P-1", end=CRITICAL_WINDOW_DAYS + 5)
        assert classify_subject(rule, permit, TODAY) == INFO

    @pytest.mark.django_db
    def test_the_window_edge_is_critical(self, site):
        rule = _rule()
        permit = _permit(site, "P-1", end=CRITICAL_WINDOW_DAYS)
        assert classify_subject(rule, permit, TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_the_t45_notice_is_informational_while_the_t30_exists(self, site):
        t30 = _rule()
        t45 = _rule(name="Permisos: pedir carta (T-45 · ADC)", days=45)
        permit = _permit(site, "P-1", end=20)
        assert classify_subject(t30, permit, TODAY) == CRITICAL
        assert classify_subject(t45, permit, TODAY) == INFO

    @pytest.mark.django_db
    def test_a_lone_t45_notice_is_critical_inside_the_window(self, site):
        """Sin la regla de 30 (desactivada), el aviso de 45 es el único y cuenta."""
        t45 = _rule(name="Permisos: pedir carta (T-45 · ADC)", days=45)
        _rule(enabled=False)
        permit = _permit(site, "P-1", end=20)
        assert classify_subject(t45, permit, TODAY) == CRITICAL


class TestAircraftClassification:
    @pytest.mark.django_db
    def test_expiring_insurance_of_an_active_aircraft_is_critical(self, site):
        rule = _rule(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
        )
        assert classify_subject(rule, _aircraft(site), TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_an_idle_aircraft_nobody_names_is_informational(self, site):
        rule = _rule(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
        )
        aircraft = _aircraft(site, status="maintenance")
        assert classify_subject(rule, aircraft, TODAY) == INFO

    @pytest.mark.django_db
    def test_an_aircraft_named_in_a_live_permit_is_critical(self, site):
        rule = _rule(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
        )
        aircraft = _aircraft(site, status="maintenance")
        permit = _permit(site, "P-1", end=60)
        permit.aircraft_fleet.add(aircraft)
        assert classify_subject(rule, aircraft, TODAY) == CRITICAL

    @pytest.mark.django_db
    def test_a_finished_permit_does_not_name_it(self, site):
        rule = _rule(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
        )
        aircraft = _aircraft(site, status="maintenance")
        permit = _permit(site, "P-1", status="completed", end=60)
        permit.aircraft_fleet.add(aircraft)
        assert classify_subject(rule, aircraft, TODAY) == INFO

    @pytest.mark.django_db
    def test_insurance_beyond_the_window_is_informational(self, site):
        rule = _rule(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
        )
        assert classify_subject(rule, _aircraft(site, insurance=90), TODAY) == INFO


class TestEverythingElseIsInformational:
    @pytest.mark.django_db
    def test_a_client_letter_document_is_informational(self, site):
        rule = _rule(
            name="Documentos por vencer",
            entity_type="compliance.document",
            field_to_watch="expiry_date",
        )
        permit = _permit(site, "P-1", end=10)
        doc_type = DocumentType.objects.create(code="carta", name="Carta del mandante")
        letter = Document.objects.create(
            title="Carta",
            doc_type=doc_type,
            content_type=ContentType.objects.get_for_model(FlightPermission),
            object_id=permit.pk,
            expiry_date=TODAY + timedelta(days=3),
            is_current_version=True,
        )
        assert classify_subject(rule, letter, TODAY) == INFO

    @pytest.mark.django_db
    def test_a_permit_rule_watching_another_field_is_informational(self, site):
        rule = _rule(field_to_watch="valid_from")
        assert classify_subject(rule, _permit(site, "P-1", end=3), TODAY) == INFO

    @pytest.mark.django_db
    def test_an_alert_whose_subject_is_gone_is_informational(self, site):
        rule = _rule()
        permit = _permit(site, "P-1", end=3)
        alert = _alert(rule, permit)
        permit.delete()
        alert.refresh_from_db()
        assert classify(alert, TODAY) == INFO


class TestEngineSetsAndRefreshesTheLevel:
    @pytest.mark.django_db
    def test_generate_alerts_stamps_the_level_on_creation(self, site):
        _rule()
        _rule(name="Permisos: pedir carta (T-45 · ADC)", days=45)
        permit = _permit(site, "P-1", end=20)
        call_command("generate_alerts")
        levels = {
            a.alert_rule.days_before_expiry: a.level
            for a in Alert.objects.filter(object_id=permit.pk)
        }
        assert levels == {30: CRITICAL, 45: INFO}

    @pytest.mark.django_db
    def test_the_nightly_run_demotes_when_another_permit_covers(self, site):
        rule = _rule()
        expiring = _permit(site, "P-1", end=10)
        alert = _alert(rule, expiring)
        assert reclassify_open_alerts(TODAY) == 0
        alert.refresh_from_db()
        assert alert.level == CRITICAL

        _permit(site, "P-2", start=-2, end=90)
        assert reclassify_open_alerts(TODAY) == 1
        alert.refresh_from_db()
        assert alert.level == INFO
        # Idempotente.
        assert reclassify_open_alerts(TODAY) == 0

    @pytest.mark.django_db
    def test_the_nightly_run_promotes_when_the_window_is_reached(self, site):
        rule = _rule(days=45, name="Permisos: pedir carta (T-45 · ADC)")
        permit = _permit(site, "P-1", end=40)
        alert = _alert(rule, permit, level=INFO)
        assert reclassify_open_alerts(TODAY) == 0
        permit.valid_until = TODAY + timedelta(days=12)
        permit.save()
        assert reclassify_open_alerts(TODAY) == 1
        alert.refresh_from_db()
        assert alert.level == CRITICAL

    @pytest.mark.django_db
    def test_unclassified_rows_default_to_critical(self, site):
        """Ante la duda, de más: una alerta sin nivel explícito arranca crítica."""
        rule = _rule()
        assert _alert(rule, _permit(site, "P-1", end=10)).level == CRITICAL


class TestCounterCountsOnlyCritical:
    @pytest.fixture
    def mixed(self, site):
        rule = _rule()
        _alert(rule, _permit(site, "P-1", end=10), level=CRITICAL)
        _alert(rule, _permit(site, "P-2", end=11), level=CRITICAL)
        _alert(rule, _permit(site, "P-3", end=12), level=INFO)

    @pytest.mark.django_db
    def test_the_sidebar_counter(self, mixed, rf):
        request = rf.get("/")
        request.user = login_as("view_alert").user
        assert unresolved_alert_count(request) == {"unresolved_alert_count": 2}

    @pytest.mark.django_db
    def test_the_badge_endpoint(self, mixed):
        client = login_as("view_alert")
        response = client.get(reverse("alert-count"))
        assert response.status_code == 200
        assert response.context["unresolved_alert_count"] == 2


class TestAlertListLevels:
    @pytest.fixture
    def alerts(self, site):
        rule = _rule()
        return {
            "critical": _alert(rule, _permit(site, "P-1", end=10), level=CRITICAL),
            "info": _alert(rule, _permit(site, "P-2", end=11), level=INFO),
            "resolved_info": _alert(
                rule, _permit(site, "P-3", end=12), level=INFO, is_resolved=True
            ),
        }

    @staticmethod
    def _pks(response):
        return {a.pk for a in response.context["objects"]}

    @pytest.mark.django_db
    def test_it_opens_on_critical_only(self, alerts):
        response = login_as("view_alert").get(reverse("alert-list"))
        assert self._pks(response) == {alerts["critical"].pk}
        assert response.context["selected_level"] == CRITICAL
        assert response.context["info_alert_count"] == 1
        assert "Informativas (1)" in response.content.decode()

    @pytest.mark.django_db
    def test_the_info_tab(self, alerts):
        response = login_as("view_alert").get(reverse("alert-list"), {"level": "info"})
        assert self._pks(response) == {alerts["info"].pk}

    @pytest.mark.django_db
    def test_all_levels(self, alerts):
        response = login_as("view_alert").get(reverse("alert-list"), {"level": "all"})
        assert self._pks(response) == {alerts["critical"].pk, alerts["info"].pk}

    @pytest.mark.django_db
    def test_the_history_is_not_trimmed_by_the_default_level(self, alerts):
        response = login_as("view_alert").get(
            reverse("alert-list"), {"is_resolved": "all"}
        )
        assert self._pks(response) == {a.pk for a in alerts.values()}

    @pytest.mark.django_db
    def test_a_junk_level_falls_back_to_the_default(self, alerts):
        response = login_as("view_alert").get(reverse("alert-list"), {"level": "zzz"})
        assert self._pks(response) == {alerts["critical"].pk}

    @pytest.mark.django_db
    def test_the_list_requires_view_alert(self, alerts):
        response = login_as("view_document").get(
            reverse("alert-list"), {"level": "info"}
        )
        assert response.status_code == 403


class TestDataMigration:
    @pytest.mark.django_db
    def test_it_classifies_open_alerts_coarsely_and_is_idempotent(self, site):
        migration = importlib.import_module(
            "apps.compliance.migrations.0034_lv479_alert_level"
        )
        permit_rule = _rule()
        aircraft_rule = _rule(
            name="Seguros JAC por vencer",
            entity_type="registry.aircraft",
            field_to_watch="insurance_expiry",
        )
        doc_rule = _rule(
            name="Documentos por vencer",
            entity_type="compliance.document",
            field_to_watch="expiry_date",
        )
        permit = _permit(site, "P-1", end=10)
        keep_permit = _alert(permit_rule, permit)
        keep_aircraft = _alert(aircraft_rule, _aircraft(site))
        doc_type = DocumentType.objects.create(code="carta", name="Carta del mandante")
        letter = Document.objects.create(
            title="Carta",
            doc_type=doc_type,
            content_type=ContentType.objects.get_for_model(FlightPermission),
            object_id=permit.pk,
            expiry_date=TODAY + timedelta(days=3),
            is_current_version=True,
        )
        to_info = _alert(doc_rule, letter)
        resolved = _alert(doc_rule, letter, is_resolved=True)

        migration.classify_open_alerts(django_apps, None)
        migration.classify_open_alerts(django_apps, None)

        levels = {
            a.pk: a.level
            for a in Alert.objects.filter(
                pk__in=[keep_permit.pk, keep_aircraft.pk, to_info.pk, resolved.pk]
            )
        }
        assert levels[keep_permit.pk] == CRITICAL
        assert levels[keep_aircraft.pk] == CRITICAL
        assert levels[to_info.pk] == INFO
        assert levels[resolved.pk] == CRITICAL  # lo resuelto no se toca
