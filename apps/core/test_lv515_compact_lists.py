"""LV-515: la tabla compacta de `LV-512` en las demás listas de trabajo.

Las medidas (y de la tabla y filas visibles) se toman en el navegador; acá se fija el
marcado del que dependen: resumen con filtros quitables, «Más filtros», tarjeta móvil y
el reemplazo del resumen en la búsqueda en vivo.
"""

import re

import pytest
from django.http import QueryDict
from django.urls import reverse

from apps.core.list_summary import DATE, active_filters
from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.registry.models import Aircraft, CostCenter

LISTS = [
    ("aircraft-list", "registry.view_aircraft"),
    ("operator-list", "registry.view_operator"),
    ("record-list", "operations.view_flightrecord"),
    ("flight-log-list", "operations.view_flightloganalysis"),
    ("alert-list", "compliance.view_alert"),
    ("maintenance-list", "maintenance.view_maintenancerecord"),
]


def _client(permission):
    return login_as(permission.split(".")[1])


def _summary(html):
    return html.split('id="list-summary"', 1)[1].split("</div>", 1)[0]


def _chips(html):
    return re.findall(r'class="wt-chip" href="([^"]*)"', _summary(html))


@pytest.mark.django_db
@pytest.mark.parametrize("url_name, permission", LISTS)
def test_each_list_uses_the_compact_pattern(url_name, permission):
    html = _client(permission).get(reverse(url_name), {"q": "zzz"}).content.decode()

    assert "css/work-table" in html
    assert re.search(r">\s*0 (records|registros)\s*<", _summary(html))
    assert _chips(html) == ["?"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name, permission",
    [item for item in LISTS if item[0] != "alert-list"],
)
def test_the_live_search_replaces_the_summary(url_name, permission):
    fragment = (
        _client(permission)
        .get(reverse(url_name), {"q": "zzz"}, HTTP_HX_REQUEST="true")
        .content.decode()
    )

    assert re.search(r'id="list-summary"[^>]*hx-swap-oob="true"', fragment)
    assert 'id="wt-more-count"' in fragment


@pytest.mark.django_db
def test_hidden_filters_are_counted_and_removed_one_by_one():
    centre = CostCenter.objects.create(code="CC515", name="Faena Ficticia")
    Aircraft.objects.create(
        registration="RPA-515",
        type="RPA",
        model="Demo",
        manufacturer="Demo",
        serial_number="SN-515",
        cost_center=centre,
    )

    html = (
        _client("registry.view_aircraft")
        .get(
            reverse("aircraft-list"),
            {"condition": "active", "cost_center": str(centre.pk)},
        )
        .content.decode()
    )

    assert _chips(html) == [f"?cost_center={centre.pk}", "?condition=active"]
    assert "CC515" in _summary(html)
    assert re.search(r'id="wt-more-count" class="wt-more-count">1<', html)
    panel = html.split('class="wt-more-panel"', 1)[1].split("</details>", 1)[0]
    assert 'name="cost_center"' in panel and 'name="is_active"' in panel
    row = html.split('<tbody id="table-body">', 1)[1].split("</tbody>", 1)[0]
    assert 'class="wt-card-more"' in row and "wt-extra" in row


@pytest.mark.django_db
def test_a_cost_centre_of_another_company_is_never_named():
    other = OperationalTenant.objects.create(name="Otra Ficticia", slug="otra-515")
    foreign = CostCenter.objects.create(code="CC999", name="Ajena", tenant=other)

    html = (
        _client("registry.view_aircraft")
        .get(reverse("aircraft-list"), {"cost_center": str(foreign.pk)})
        .content.decode()
    )

    assert "CC999" not in html


def test_default_and_unknown_values_are_not_shown_as_filters():
    params = QueryDict("level=critical&owner=nadie&q=&date_from=2026-12-01&page=2")

    chips = active_filters(
        params,
        (
            ("q", "Search", None),
            ("level", "Level", (("info", "Informational"),)),
            ("owner", "Owner", (("me", "Mine"),)),
            ("date_from", "From", DATE),
        ),
    )

    assert [(chip["value"], chip["url"]) for chip in chips] == [
        ("01-12-2026", "?level=critical&owner=nadie")
    ]
