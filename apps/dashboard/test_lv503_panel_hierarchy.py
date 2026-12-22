"""LV-503 (AC-02/AC-03): lo que pide atención va antes que la ayuda, y el filtro se lee entero.

En 1366x768 la cabecera, la tarjeta de ayuda, el filtro, los banners de SIGO/SIPA y la franja de
entorno empujaban la primera excepción bajo el borde. La altura no se puede afirmar desde un test;
el orden del HTML y la hoja cargada, sí (las capturas cubren lo visual).
"""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import login_as
from apps.registry.models import Aircraft, CostCenter


def _expired_aircraft():
    centre = CostCenter.objects.create(
        code="CC-503",
        name="Faena ficticia con un nombre bastante largo para el filtro",
    )
    Aircraft.objects.create(
        registration="RPA-503",
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        cost_center=centre,
        insurance_expiry=timezone.localdate() - timedelta(days=5),
    )
    return centre


def _panel(**params):
    client = login_as("view_aircraft", "view_costcenter", "view_alert")
    return client.get(reverse("dashboard"), params).content.decode()


@pytest.mark.django_db
def test_attention_comes_right_after_the_filter_and_before_the_help():
    _expired_aircraft()

    html = _panel()

    positions = [
        html.index(marker)
        for marker in (
            'id="id-filter-cost_center"',
            'id="panel-attention"',
            'id="start-card"',
            "readiness-strip",
            'id="upcoming-expirations"',
        )
    ]
    assert positions == sorted(positions)


@pytest.mark.django_db
def test_sigo_and_sipa_stay_as_links_in_the_filter_row():
    _expired_aircraft()

    html = _panel()

    toolbar = html.split('class="dash-toolbar"')[1].split('id="panel-attention"')[0]
    assert 'data-official-link="sigo"' in toolbar
    assert 'data-official-link="sipa"' in toolbar


@pytest.mark.django_db
def test_the_panel_loads_its_own_sheet_after_the_shared_ones():
    html = _panel()

    assert html.index("css/official-links.css") < html.index("css/dashboard.css")


@pytest.mark.django_db
def test_the_chosen_cost_center_is_also_written_in_full():
    centre = _expired_aircraft()

    html = _panel(cost_center=centre.pk)

    assert 'aria-describedby="dash-filter-full"' in html
    full = html.split('id="dash-filter-full"')[1].split("</p>")[0]
    assert str(centre) in full


@pytest.mark.django_db
def test_without_a_chosen_cost_center_there_is_no_extra_line():
    _expired_aircraft()

    assert "dash-filter-full" not in _panel()


@pytest.mark.django_db
def test_the_onboarding_still_shows_without_an_attention_block():
    html = _panel()

    assert "onboarding-card" in html
    assert 'id="panel-attention"' not in html
