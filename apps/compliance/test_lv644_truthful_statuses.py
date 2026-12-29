"""LV-644..648: los estados en pantalla dicen la verdad. Datos ficticios."""

from datetime import date, timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.core.testing import login_as
from apps.maintenance.models import MaintenanceRecord
from apps.registry.models import (
    Aircraft,
    CostCenter,
    Operator,
    Qualification,
    QualificationType,
)
from apps.workboard.models import KanbanTask

TODAY = date(2026, 3, 10)


@pytest.fixture(autouse=True)
def spanish():
    with translation.override("es"):
        yield


@pytest.fixture
def fixed_today(monkeypatch):
    monkeypatch.setattr(timezone, "localdate", lambda *a, **k: TODAY)


def _rows(response):
    content = response.content.decode()
    return content.split('id="table-body"')[-1].split("</tbody>")[0]


def _aircraft(**extra):
    return Aircraft.objects.create(
        registration="RPA-644", type="RPA", model="M3", manufacturer="DJI", **extra
    )


def _document(aircraft, **extra):
    return Document.objects.create(
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        doc_type=DocumentType.objects.create(code="P644", name="Póliza"),
        title="Póliza ficticia",
        file_path="x.pdf",
        issue_date=timezone.localdate() - timedelta(days=400),
        **extra,
    )


@pytest.mark.django_db
class TestDocumentRows:
    def test_an_expired_current_document_never_reads_in_force(self, admin_client):
        _document(_aircraft(), expiry_date=timezone.localdate() - timedelta(days=5))

        rows = _rows(admin_client.get(reverse("document-list")))

        assert "⚠ Vencido<" in rows
        assert "Vencidos" not in rows
        assert "Vigente" not in rows
        assert "bg-success" not in rows
        assert "Actual" in rows

    def test_a_replaced_version_reads_previous(self, admin_client):
        _document(_aircraft(), is_current_version=False)

        rows = _rows(admin_client.get(reverse("document-list")))

        assert "Anterior" in rows
        assert "bg-secondary" not in rows

    def test_the_filter_and_header_speak_of_versions(self, admin_client):
        content = admin_client.get(reverse("document-list")).content.decode()

        assert ">Actual</option>" in content
        assert ">Vigente</option>" not in content


@pytest.mark.django_db
class TestInsuranceWording:
    def test_a_lapsed_insurance_reads_expired(self, admin_client):
        _aircraft(insurance_expiry=timezone.localdate() - timedelta(days=3))

        rows = _rows(admin_client.get(reverse("aircraft-list")))

        assert "⚠ Vencido ·" in rows
        assert "Atrasada" not in rows


@pytest.mark.django_db
class TestPendingMaintenance:
    def _record(self, days_ago, status="pending"):
        return MaintenanceRecord.objects.create(
            aircraft=_aircraft(),
            maintenance_type="scheduled",
            description="Trabajo ficticio",
            scheduled_date=TODAY - timedelta(days=days_ago),
            status=status,
        )

    def _rows(self, admin_client):
        return _rows(admin_client.get(reverse("maintenance-list")))

    def test_yesterday_is_flagged(self, admin_client, fixed_today):
        assert self._record(1).days_overdue == 1

        rows = self._rows(admin_client)

        assert "data-overdue-badge" in rows
        assert "Atrasada 1 día<" in rows

    def test_in_progress_and_late_is_flagged_too(self, admin_client, fixed_today):
        assert self._record(2, "in_progress").days_overdue == 2
        assert "Atrasada 2 días<" in self._rows(admin_client)

    def test_a_voided_record_is_not_late(self, fixed_today):
        record = self._record(5)
        record.is_active = False

        assert record.days_overdue == 0

    def test_several_days_are_plural(self, admin_client, fixed_today):
        self._record(3)

        assert "Atrasada 3 días<" in self._rows(admin_client)

    @pytest.mark.parametrize(
        ("days_ago", "status"), [(0, "pending"), (-1, "pending"), (5, "completed")]
    )
    def test_today_future_and_completed_are_not(
        self, admin_client, fixed_today, days_ago, status
    ):
        assert self._record(days_ago, status).days_overdue == 0
        assert "data-overdue-badge" not in self._rows(admin_client)


@pytest.mark.django_db
class TestHiddenInformationalAlerts:
    @pytest.fixture
    def alerts(self):
        site = CostCenter.objects.create(code="CC644", name="Faena ficticia")
        rule = AlertRule.objects.create(
            name="Regla ficticia",
            days_before_expiry=30,
            entity_type="registry.costcenter",
            field_to_watch="name",
        )
        for level, resolved in [
            (Alert.LEVEL_CRITICAL, False),
            (Alert.LEVEL_INFO, False),
            (Alert.LEVEL_INFO, False),
            (Alert.LEVEL_INFO, True),
        ]:
            Alert.objects.create(
                alert_rule=rule,
                content_type=ContentType.objects.get_for_model(CostCenter),
                object_id=site.pk,
                message="Aviso ficticio",
                level=level,
                is_resolved=resolved,
            )

    def _get(self, **params):
        return login_as("view_alert").get(reverse("alert-list"), params)

    def test_the_default_view_says_how_many_are_left_out(self, alerts):
        content = self._get().content.decode()

        assert "Solo críticas · 2 informativas sin mostrar" in content
        assert 'href="?level=all"' in content

    def test_the_link_keeps_the_other_filters(self, alerts):
        response = self._get(q="Aviso", owner="unassigned", page="1")

        assert response.context["hidden_info_count"] == 2
        assert response.context["all_levels_url"] == (
            "?q=Aviso&owner=unassigned&level=all"
        )

    def test_the_count_follows_the_filters(self, alerts):
        assert self._get(q="nada").context["hidden_info_count"] == 0

    @pytest.mark.parametrize("level", ["all", "info"])
    def test_no_notice_when_nothing_is_left_out(self, alerts, level):
        assert "sin mostrar" not in self._get(level=level).content.decode()


@pytest.mark.django_db
def test_the_kanban_card_writes_the_date_in_full():
    task = KanbanTask(title="Tarea ficticia", due_date=date(2026, 3, 5))

    card = render_to_string("workboard/_card.html", {"task": task, "today": TODAY})

    assert "05-03-2026" in card


@pytest.mark.django_db
class TestGenderAgreement:
    """Credencial, habilitación y evaluación: «Vencida»; seguro y documento: «Vencido»."""

    @pytest.fixture
    def operator(self):
        site = CostCenter.objects.create(code="CC645", name="Faena ficticia")
        operator = Operator.objects.create(
            employee_id="OP-645",
            full_name="Persona Ficticia",
            cost_center=site,
            credential_expiry=timezone.localdate() - timedelta(days=3),
        )
        Qualification.objects.create(
            operator=operator,
            qualification_type=QualificationType.objects.create(
                code="Q645", name="Habilitación ficticia"
            ),
            issue_date=timezone.localdate() - timedelta(days=400),
            expiry_date=timezone.localdate() - timedelta(days=3),
        )
        return operator

    def test_the_aircraft_record_says_the_insurance_in_masculine(self, admin_client):
        aircraft = _aircraft(insurance_expiry=timezone.localdate() - timedelta(days=3))

        url = reverse("aircraft-detail", args=[aircraft.pk])
        content = admin_client.get(url).content.decode()

        assert "⚠ Vencido</span>" in content
        assert "Vencida" not in content.split("<main")[-1]

    @pytest.mark.parametrize(
        ("context", "word"), [({"insurance": True}, "Vencido"), ({}, "Vencida")]
    )
    def test_the_validity_sentence(self, context, word):
        validity = {"date": date(2026, 3, 5), "lapsed": True}

        html = render_to_string(
            "registry/_validity.html", {"validity": validity, **context}
        )

        assert f"{word} el 05-03-2026" in html

    def test_the_credential_badge(self, admin_client, operator):
        rows = _rows(admin_client.get(reverse("operator-list")))

        assert "⚠ Vencida ·" in rows

    def test_the_qualification_rows(self, admin_client, operator):
        rows = _rows(admin_client.get(reverse("qualification-list")))

        assert "⚠ Vencida ·" in rows
        assert "Habilitación ficticia · Vencida" in rows

    @pytest.mark.parametrize(
        "template",
        [
            "registry/assessment_detail.html",
            "registry/costcenter_detail.html",
            "registry/operator_detail.html",
        ],
    )
    def test_the_other_records_use_the_feminine(self, template):
        source = (Path(settings.BASE_DIR) / "templates" / template).read_text(
            encoding="utf-8"
        )

        assert 'context "feminine item status"' in source
        assert 'context "item status"' not in source


@pytest.mark.django_db
class TestASupersededDocumentIsNeverInForce:
    def _old(self, **extra):
        return _document(_aircraft(), is_current_version=False, **extra)

    def _assert_previous(self, html):
        assert ">Anterior</span>" in html
        assert ">Vigente</span>" not in html

    @pytest.mark.parametrize("days", [30, None])
    def test_the_record(self, admin_client, days):
        expiry = timezone.localdate() + timedelta(days=days) if days else None
        document = self._old(expiry_date=expiry)

        response = admin_client.get(reverse("document-detail", args=[document.pk]))

        self._assert_previous(response.content.decode())

    @pytest.mark.parametrize("days", [30, None])
    def test_the_documents_section(self, days):
        expiry = timezone.localdate() + timedelta(days=days) if days else None
        document = self._old(expiry_date=expiry)

        html = render_to_string(
            "compliance/_documents_section.html",
            {"documents": [document], "perms": {}},
        )

        self._assert_previous(html)


@pytest.mark.django_db
class TestNoCriticalButInformational:
    def _alert(self, level):
        site = CostCenter.objects.create(code="CC646", name="Faena ficticia")
        rule = AlertRule.objects.create(
            name="Regla ficticia",
            days_before_expiry=30,
            entity_type="registry.costcenter",
            field_to_watch="name",
        )
        Alert.objects.create(
            alert_rule=rule,
            content_type=ContentType.objects.get_for_model(CostCenter),
            object_id=site.pk,
            message="Aviso ficticio",
            level=level,
        )

    def _content(self):
        return login_as("view_alert").get(reverse("alert-list")).content.decode()

    def test_it_does_not_claim_nothing_is_open(self):
        self._alert(Alert.LEVEL_INFO)

        content = self._content()

        assert "No hay alertas críticas abiertas." in content
        assert "No hay alertas abiertas en este momento" not in content
        assert 'href="?level=info"' in content.split('id="table-body"')[-1]

    def test_with_nothing_open_it_still_says_so(self):
        content = self._content()

        assert "No hay alertas abiertas en este momento" in content
        assert "No hay alertas críticas abiertas." not in content
