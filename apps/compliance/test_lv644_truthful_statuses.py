"""LV-644..648: los estados en pantalla dicen la verdad. Datos ficticios."""

from datetime import date, timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.core.testing import login_as
from apps.maintenance.models import MaintenanceRecord
from apps.registry.models import Aircraft, CostCenter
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
