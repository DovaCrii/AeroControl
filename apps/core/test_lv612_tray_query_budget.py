"""LV-612: the tray asks for the alert subjects in bulk, not one per row."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.compliance.models import Alert, AlertRule
from apps.registry.models import Aircraft, CostCenter, Operator


def _critical_alerts(rule, cost_center, start, count):
    for number in range(start, start + count):
        subjects = (
            Aircraft.objects.create(
                registration=f"RPA-612-{number}",
                type="RPA",
                serial_number=f"SN-612-{number}",
                cost_center=cost_center,
            ),
            Operator.objects.create(
                employee_id=f"E-612-{number}",
                full_name=f"Pilot {number}",
                cost_center=cost_center,
            ),
        )
        for subject in subjects:
            Alert.objects.create(
                alert_rule=rule,
                content_object=subject,
                message="Expiring",
                level=Alert.LEVEL_CRITICAL,
            )


def _queries(client):
    with CaptureQueriesContext(connection) as captured:
        response = client.get(reverse("work-tray"))
    assert response.status_code == 200
    return len(captured), response


@pytest.mark.django_db
def test_the_tray_query_count_does_not_grow_with_the_alerts(admin_client):
    cost_center = CostCenter.objects.create(code="CC612", name="Tray")
    rule = AlertRule.objects.create(name="Rule 612")
    _critical_alerts(rule, cost_center, 0, 2)
    _queries(admin_client)  # warms the ContentType cache
    few, _ = _queries(admin_client)

    _critical_alerts(rule, cost_center, 2, 8)
    many, response = _queries(admin_client)

    assert many == few
    assert "RPA-612-9" in response.content.decode()
    assert "Pilot 9" in response.content.decode()
