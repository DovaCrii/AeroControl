"""LV-512: la tabla de permisos como patrón (una línea de encabezado, filtros en una fila,
fila de 48 px con «+N», tarjeta móvil) y la paginación que conserva el filtro vivo.

Las medidas (y de la tabla y filas visibles) se toman en el navegador; acá se fija el
marcado y las reglas de las que dependen.
"""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter, Operator

URL_NAME = "permission-list"
CSS = (Path(settings.BASE_DIR) / "static" / "css" / "work-table.css").read_text(
    encoding="utf-8"
)


def _permit(centre, status=FlightPermission.STATUS_REQUESTED, **extra):
    today = timezone.localdate()
    if status == FlightPermission.STATUS_APPROVED:
        extra.setdefault(
            "permission_number", f"DGAC-{FlightPermission.objects.count()}"
        )
        extra.setdefault("valid_from", today)
        extra.setdefault("valid_until", today + timedelta(days=30))
    return FlightPermission.objects.create(
        cost_center=centre,
        purpose=FlightPermission._meta.get_field("purpose").choices[0][0],
        location="Sector ficticio",
        status=status,
        **extra,
    )


def _page(client, params=None, **headers):
    return client.get(reverse(URL_NAME), params or {}, **headers).content.decode()


def _summary(html):
    return html.split('id="permit-summary"', 1)[1].split("</div>", 1)[0]


@pytest.fixture
def centre(db):
    return CostCenter.objects.create(code="CC512", name="Faena Ficticia")


@pytest.mark.django_db
class TestTheOneLineHeader:
    def test_it_counts_the_total_and_the_pending_of_the_own_company(self, centre):
        other = OperationalTenant.objects.create(name="Otra Ficticia", slug="otra-512")
        foreign = CostCenter.objects.create(code="CC999", name="Ajena", tenant=other)
        _permit(centre)
        _permit(centre, FlightPermission.STATUS_APPROVED)
        _permit(foreign)
        _permit(foreign)

        summary = _summary(_page(login_as("view_flightpermission")))

        assert "2 permits" in summary or "2 permisos" in summary
        assert re.search(r"data-pending>\s*1 (pending|pendiente)<", summary), summary

    def test_every_active_filter_shows_and_removes_only_itself(self, centre):
        _permit(centre)

        summary = _summary(
            _page(
                login_as("view_flightpermission"),
                {
                    "q": "ficticio",
                    "status": "requested",
                    "date_from": "",
                    "sort": "number",
                    "page": "1",
                },
            )
        )

        links = re.findall(r'class="wt-chip" href="([^"]*)"', summary)
        assert links == [
            "?status=requested&amp;sort=number",
            "?q=ficticio&amp;sort=number",
        ]

    def test_the_live_search_replaces_the_summary(self, centre):
        _permit(centre)

        fragment = _page(
            login_as("view_flightpermission"), {"q": "nada"}, HTTP_HX_REQUEST="true"
        )

        assert re.search(r'id="permit-summary"[^>]*hx-swap-oob="true"', fragment)


@pytest.mark.django_db
class TestTheCompactRow:
    def _row(self, centre):
        permit = _permit(centre)
        # Creados al revés: el orden mostrado es por nombre, no por alta.
        permit.operators.set(
            Operator.objects.create(
                employee_id=f"E-512-{index}",
                full_name=f"Persona Ficticia {index}",
                cost_center=centre,
            )
            for index in (2, 1, 0)
        )
        permit.aircraft_fleet.set(
            Aircraft.objects.create(
                registration=f"RPA-51{index}",
                type="RPA",
                model="Demo",
                manufacturer="Demo",
                serial_number=f"SN-512-{index}",
            )
            for index in range(4)
        )
        html = _page(login_as("view_flightpermission"))
        return html.split('<tbody id="table-body">', 1)[1].split("</tbody>", 1)[0]

    def test_the_lists_show_the_first_and_keep_the_rest_in_the_keyboard(self, centre):
        row = self._row(centre)

        operators = re.search(
            r"<details class=\"wt-rest\" data-more-operators>.*?</details>", row, re.S
        )
        aircraft = re.search(
            r"<details class=\"wt-rest\" data-more-aircraft>.*?</details>", row, re.S
        )
        assert (
            "Persona Ficticia 1" in operators[0]
            and "Persona Ficticia 2" in operators[0]
        )
        assert "<li>Persona Ficticia 0</li>" not in operators[0]
        assert aircraft[0].count("<li>") == 3

    def test_the_mobile_card_keeps_everything_behind_see_more(self, centre):
        row = self._row(centre)

        assert 'class="wt-card-more"' in row
        assert row.count("wt-extra") == 2
        for cell in ("number", "status", "validity", "centre", "actions"):
            assert f"wt-c-{cell}" in row
        mobile = CSS.split("max-width: 767.98px", 1)[1]
        assert "td.wt-extra { display: none; }" in mobile
        assert ":has(.wt-card-more[open]) > td.wt-extra { display: flex; }" in mobile


def test_the_header_has_no_drawing_and_the_page_loads_the_sheet(admin_client):
    assert "#main-content .page-header--module::before { display: none; }" in CSS
    assert "css/work-table" in _page(admin_client)


@pytest.mark.django_db
class TestPaginationKeepsTheLiveFilter:
    """Los enlaces salían sin ningún filtro: el tag no recibía `request`."""

    @pytest.fixture
    def fleet(self):
        for index in range(30):
            Aircraft.objects.create(
                registration=f"RPA-7{index:02}",
                type="RPA",
                model="Demo",
                manufacturer="Demo",
                serial_number=f"SN-7-{index}",
                status="active",
            )

    @pytest.mark.parametrize("headers", [{}, {"HTTP_HX_REQUEST": "true"}])
    def test_the_links_carry_the_current_filter_once(
        self, admin_client, fleet, headers
    ):
        html = admin_client.get(
            reverse("aircraft-list"), {"condition": "active", "page": "2"}, **headers
        ).content.decode()

        links = re.findall(r'class="page-link" href="([^"]*)"', html)
        assert links
        assert all(link.startswith("?condition=active&amp;page=") for link in links), (
            links
        )
        assert all(link.count("page=") == 1 for link in links), links
