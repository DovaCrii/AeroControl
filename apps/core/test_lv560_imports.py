"""LV-560: a bad CSV row is reported instead of crashing or being stored."""

import pytest
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.registry.models import Aircraft, CostCenter, Operator

pytestmark = pytest.mark.django_db

AIRCRAFT = "registration,type,model,manufacturer,year,cost_center,status"
OPERATOR = "employee_id,full_name,email,phone,cost_center"


@pytest.fixture
def admin(client):
    user = User.objects.create_superuser("root-560", password="pw")  # nosec B106
    client.force_login(user)
    return client


@pytest.fixture
def centre():
    centre = CostCenter.objects.create(code="CC101", name="Centre")
    Aircraft.objects.create(
        registration="RPA-001",
        type="RPA",
        model="M",
        manufacturer="Maker",
        cost_center=centre,
    )
    return centre


def _apply(client, name, header, row):
    upload = SimpleUploadedFile("x.csv", f"{header}\r\n{row}\r\n".encode())
    return client.post(reverse(name), {"file": upload, "apply": "1"})


@pytest.mark.parametrize(
    "name,header,row,model",
    [
        ("costcenter-import", "code,name", "CC900", CostCenter),
        ("costcenter-import", "code,name", "cc101,Other", CostCenter),
        ("costcenter-import", "code,name", "C" * 200 + ",Long", CostCenter),
        ("aircraft-import", AIRCRAFT, "RPA-900,RPA", Aircraft),
        ("aircraft-import", AIRCRAFT, "rpa-001,RPA,M,Maker,2024,CC101,", Aircraft),
        ("aircraft-import", AIRCRAFT, "R9,RPA,M,Maker,2024,CC101,flying", Aircraft),
        ("aircraft-import", AIRCRAFT, "R9,RPA,M,Maker,20x4,CC101,", Aircraft),
        ("operator-import", OPERATOR, "E1,Name", Operator),
        ("operator-import", OPERATOR, "E1," + "n" * 500 + ",,,CC101", Operator),
    ],
)
def test_a_bad_row_is_reported_and_nothing_is_created(
    admin, centre, name, header, row, model
):
    before = model.objects.count()
    response = _apply(admin, name, header, row)
    assert response.status_code == 200
    assert response.context["errors"]
    assert model.objects.count() == before


def test_a_good_row_is_still_imported(admin, centre):
    response = _apply(
        admin, "aircraft-import", AIRCRAFT, "RPA-002,RPA,M,Maker,2024,CC101,"
    )
    assert response.status_code == 302
    assert Aircraft.objects.filter(registration="RPA-002", year=2024).exists()
