"""`LV-641`: la bandeja de alertas con el vencimiento primero y sin columnas vacías."""

import re
from datetime import date

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Alert, AlertRule
from apps.core.testing import login_as
from apps.registry.models import CostCenter, Operator, Qualification, QualificationType


@pytest.fixture
def alerts(db):
    operator = Operator.objects.create(
        employee_id="F1",
        full_name="Persona Ficticia",
        cost_center=CostCenter.objects.create(code="CC900", name="Faena"),
    )
    qualification = Qualification.objects.create(
        operator=operator,
        qualification_type=QualificationType.objects.create(code="dgac", name="Cred"),
        issue_date=date(2026, 1, 1),
        expiry_date=date(2027, 1, 1),
    )
    rule = AlertRule.objects.create(
        name="Regla ficticia",
        entity_type="qualification",
        field_to_watch="expiry_date",
    )
    for number in range(27):
        Alert.objects.create(
            alert_rule=rule,
            content_type=ContentType.objects.get_for_model(Qualification),
            object_id=qualification.pk,
            message="x",
            watched_value="2027-01-01",
            # La página 2 debe traer filas abiertas y resueltas.
            is_resolved=number % 2 == 0,
            resolved_at=timezone.now() if number % 2 == 0 else None,
        )


def _client():
    return login_as("view_alert", "change_alert", "view_costcenter")


def _get(client, htmx=False, **query):
    extra = {"HTTP_HX_REQUEST": "true"} if htmx else {}
    return client.get(reverse("alert-list"), query, **extra).content.decode()


def _headers(html):
    head = html.split("<thead>")[1].split("</thead>")[0]
    return re.findall(r"<th\b[^>]*>", head)


@pytest.mark.parametrize(
    ("resolved", "shown"), [("false", False), ("true", True), ("all", True)]
)
def test_resolution_is_a_column_only_when_resolved_ones_are_listed(
    alerts, resolved, shown
):
    headers = _headers(_get(_client(), is_resolved=resolved))

    assert any('data-col="resolution"' in th for th in headers) is shown
    assert not any('data-col="entity_type"' in th for th in headers)


def test_the_expiry_is_the_first_named_column(alerts):
    named = [th for th in _headers(_get(_client())) if "data-col=" in th]

    assert 'data-col="expiry"' in named[0]


@pytest.mark.parametrize("resolved", ["false", "all"])
def test_page_two_by_htmx_has_as_many_cells_as_headers(alerts, resolved):
    client = _client()
    query = {"is_resolved": resolved, "level": "all"}
    if resolved == "false":
        Alert.objects.update(is_resolved=False)
    headers = _headers(_get(client, **query))

    rows = re.findall(
        r"<tr data-pk=.*?</tr>", _get(client, htmx=True, page=2, **query), re.S
    )

    assert rows
    assert {len(re.findall(r"<td\b", row)) for row in rows} == {len(headers)}


def test_the_type_sits_in_the_entity_cell_and_actions_name_it(alerts):
    html = _get(_client())

    row = re.search(r"<tr data-pk=.*?</tr>", html, re.S).group(0)
    cell = re.search(r'id="(alert-entity-[^"]+)">(.*?)</td>', row, re.S)
    assert 'class="al-kind"' in cell.group(2)
    assert row.count(f'aria-describedby="{cell.group(1)}"') == 2
