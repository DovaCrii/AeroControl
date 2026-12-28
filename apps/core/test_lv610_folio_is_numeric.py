"""LV-610: the annual correlative keeps working past 999."""

import pytest
from django.utils import timezone

from apps.geo.models import GeoPlan
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter


def _permission(cost_center, **kwargs):
    return FlightPermission.objects.create(
        cost_center=cost_center, purpose="Training", location="Site", **kwargs
    )


@pytest.mark.django_db
def test_the_permit_after_1000_is_1001():
    cost_center = CostCenter.objects.create(code="CC610", name="Folios")
    year = timezone.localdate().year
    _permission(cost_center, internal_folio=f"JEJ-{year}-999")
    _permission(cost_center, internal_folio=f"JEJ-{year}-1000")

    assert _permission(cost_center).internal_folio == f"JEJ-{year}-1001"
    assert _permission(cost_center).internal_folio == f"JEJ-{year}-1002"


@pytest.mark.django_db
def test_the_geo_plan_after_1000_is_1001(admin_user):
    cost_center = CostCenter.objects.create(code="CC610", name="Folios")
    year = timezone.localdate().year
    for folio in (f"PG-{year}-999", f"PG-{year}-1000"):
        GeoPlan.objects.create(
            title="Seed", cost_center=cost_center, created_by=admin_user, folio=folio
        )

    plan = GeoPlan.objects.create(
        title="Next", cost_center=cost_center, created_by=admin_user
    )

    assert plan.folio == f"PG-{year}-1001"


@pytest.mark.django_db
def test_a_folio_outside_the_correlative_does_not_block_the_next_one():
    cost_center = CostCenter.objects.create(code="CC610", name="Folios")
    year = timezone.localdate().year
    _permission(cost_center, internal_folio=f"JEJ-{year}-004")
    _permission(cost_center, internal_folio=f"JEJ-{year}-ANEXO")

    assert _permission(cost_center).internal_folio == f"JEJ-{year}-005"
