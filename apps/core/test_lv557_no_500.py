"""LV-557: requests that answered 500 (or leaked a CSV formula) now answer."""

import json
from datetime import date

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.core.models import AuditEvent
from apps.geo.models import GeoPlan
from apps.operations.models import FlightPermission, FlightRecord
from apps.registry.models import Aircraft, CostCenter, Operator
from apps.workboard.models import KanbanBoard, KanbanLabel, KanbanStage, KanbanTask

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(client):
    user = User.objects.create_superuser("root-557", password="pw")  # nosec B106
    client.force_login(user)
    return client


@pytest.fixture
def world():
    cc = CostCenter.objects.create(code="OPS", name="Operations")
    operator = Operator.objects.create(
        employee_id="P1", full_name='=HYPERLINK("a")', cost_center=cc
    )
    aircraft = Aircraft.objects.create(
        registration="RPA-001",
        type="Fixed",
        model="A",
        manufacturer="Maker",
        cost_center=cc,
    )
    permission = FlightPermission.objects.create(
        cost_center=cc,
        permission_number="PERM-1",
        purpose="photogrammetry",
        valid_from=date(2026, 7, 1),
        valid_until=date(2026, 7, 31),
        location="Somewhere",
    )
    permission.operators.add(operator)
    permission.aircraft_fleet.add(aircraft)
    board = KanbanBoard.objects.create(name="Board")
    stage = KanbanStage.objects.create(board=board, name="Todo", order=0)
    task = KanbanTask.objects.create(board=board, stage=stage, title="Before")
    return {
        "cc": cc,
        "operator": operator,
        "aircraft": aircraft,
        "permission": permission,
        "board": board,
        "stage": stage,
        "task": task,
    }


def test_editing_a_task_answers_and_keeps_labels_and_audit(admin, world):
    label = KanbanLabel.objects.create(board=world["board"], name="L")
    response = admin.post(
        reverse("task-edit", args=[world["task"].pk]),
        {
            "board": world["board"].pk,
            "stage": world["stage"].pk,
            "title": "After",
            "priority": "high",
            "labels": [label.pk],
        },
    )
    assert response.status_code == 302
    task = KanbanTask.objects.get(pk=world["task"].pk)
    assert task.title == "After"
    assert list(task.labels.all()) == [label]
    assert AuditEvent.objects.filter(object_id=str(task.pk)).exists()


def test_csv_neutralizes_many_to_many_values(admin, world):
    response = admin.get(reverse("permission-list") + "?export=csv")
    body = b"".join(response.streaming_content).decode("utf-8")
    assert "'=HYPERLINK" in body
    assert ",=HYPERLINK" not in body and ',"=HYPERLINK' not in body


def test_record_delete_only_accepts_post(admin, world):
    record = FlightRecord.objects.create(
        permission=world["permission"],
        actual_date=date(2026, 7, 2),
        departure_time="10:00",
        arrival_time="11:00",
        pilot=world["operator"],
        aircraft=world["aircraft"],
    )
    assert admin.get(reverse("record-delete", args=[record.pk])).status_code == 405


def test_anonymous_document_replace_goes_to_login(client, world):
    response = client.get(
        reverse("document-replace", args=["00000000-0000-0000-0000-000000000000"])
    )
    assert response.status_code == 302
    assert "login" in response.url


@pytest.mark.parametrize(
    "query",
    [
        "cost_center=abc",
        "aircraft=abc",
        "operator=abc",
        "start=9999-12-31",
        "start=0001-01-01&end=0001-01-02",
    ],
)
def test_calendar_events_survive_bad_parameters(admin, world, query):
    assert admin.get(reverse("calendar-events") + "?" + query).status_code == 200


@pytest.mark.parametrize(
    "name, query",
    [
        ("audit-log", "since=abc"),
        ("audit-log", "until=2026-02-31"),
        ("permission-list", "date_from=abc"),
        ("permission-list", "date_to=2026-13-01"),
        ("compliance-report", "start=0001-01-01"),
        ("compliance-report", "end=0001-01-01"),
        ("compliance-report-docx", "start=0001-01-01&end=0001-01-01"),
        ("monthly-report", "period=0001-01"),
        ("monthly-report", "period=9999-12"),
        ("monthly-review", "month=9999-12"),
        ("ops-calendar", "month=9999-12"),
        ("task-create", "board=abc"),
    ],
)
def test_screens_survive_bad_dates_and_ids(admin, world, name, query):
    assert admin.get(f"{reverse(name)}?{query}").status_code == 200


def test_a_bad_board_on_task_create_post_is_a_form_error(admin, world):
    response = admin.post(reverse("task-create"), {"board": "abc", "title": "x"})
    assert response.status_code == 200


def test_monthly_close_bad_cost_center_is_a_404(admin, world):
    response = admin.post(
        reverse("monthly-close-mark"),
        {"status": "completed", "period": "2026-07", "cost_center": "abc"},
    )
    assert response.status_code == 404


def test_task_api_huge_page_is_empty(admin, world):
    response = admin.get("/api/v1/workboard/tasks/?page=" + "9" * 30)
    assert response.status_code == 200
    assert response.json()["results"] == []


@pytest.mark.parametrize(
    "body",
    ["1", "[1]", '{"stage_id": "abc"}', '{"priority": []}', '{"due_date": 5}'],
)
def test_task_api_rejects_malformed_patch(admin, world, body):
    response = admin.patch(
        f"/api/v1/workboard/tasks/{world['task'].pk}/",
        body,
        content_type="application/json",
    )
    assert response.status_code == 400, response.content


def test_task_api_still_accepts_a_valid_patch(admin, world):
    response = admin.patch(
        f"/api/v1/workboard/tasks/{world['task'].pk}/",
        json.dumps({"title": "New", "due_date": None}),
        content_type="application/json",
    )
    assert response.status_code == 200


@pytest.mark.parametrize("value", ["abc", ""])
def test_linking_with_a_malformed_id_answers(admin, world, value):
    from apps.operations.models import FlightRequest

    request_obj = FlightRequest.objects.create(
        title="R", cost_center=world["cc"], center_lat=0, center_lon=0, radius_m=100
    )
    urls = [
        (reverse("flight-request-link", args=[request_obj.pk]), "permission"),
        (reverse("permission-link-plan", args=[world["permission"].pk]), "plan"),
        (reverse("permission-unlink-plan", args=[world["permission"].pk]), "plan"),
    ]
    assert GeoPlan.objects.count() == 0
    for url, field in urls:
        assert admin.post(url, {field: value}).status_code == 302, url


def test_preflight_with_a_malformed_aircraft_is_a_404(admin, world):
    response = admin.post(
        reverse("preflight-start", args=[world["permission"].pk]),
        {"aircraft": "abc"},
    )
    assert response.status_code == 404
