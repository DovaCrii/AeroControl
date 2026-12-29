"""LV-324 (ola F, F2): cabecera por módulo.

LV-651 retiró el dibujo de fondo; queda la asignación de módulo:

1. Cada destino del menú con módulo cae en uno de los seis.
2. El context processor `nav_module` mapea las seis secciones y las pantallas genéricas lo pintan.
3. La barra punteada bajo cada título no existe.
"""

from pathlib import Path

import pytest
from django.test import RequestFactory
from django.urls import reverse

from apps.core.context_processors import (
    NAV_MODULE_STEMS,
    module_for_url_name,
    nav_module,
)

ROOT = Path(__file__).resolve().parents[2]
IDENTITY = (ROOT / "static/css/identity.css").read_text(encoding="utf-8")
MODULES = ("flight", "compliance", "reports", "maintenance", "registry", "inventory")


class TestEveryModuleIsAssigned:
    def test_the_modules_are_the_ones_of_the_sidebar(self):
        # `LV-381` F1/F2: los grupos de la barra viven en el registro del menú y
        # **ya no coinciden uno a uno con los módulos**: el menú pasó de seis
        # grupos a cinco (D2), pero la cabecera de cada pantalla sigue pintando el
        # módulo al que pertenece (seis máscaras). Lo que se exige ahora es lo que
        # importaba: que cada destino del menú con módulo caiga en uno de los seis
        # que tienen máscara, para que ninguna pantalla nueva se quede sin cabecera.
        from apps.core.navigation import all_items

        assert set(NAV_MODULE_STEMS) == set(MODULES)
        resolved = {
            item.url_name: module_for_url_name(item.url_name)
            for item in all_items()
            if item.url_name
            not in ("dashboard", "environment-hub", "administration", "start")
            and item.url_name != "admin:index"
        }
        assert all(resolved.values()), sorted(k for k, v in resolved.items() if not v)
        assert set(resolved.values()) <= set(MODULES)
        assert set(resolved.values()) == set(MODULES)


class TestNavModule:
    def test_it_maps_the_six_sections(self):
        got = {
            module_for_url_name(name)
            for name in (
                "permission-list",
                "document-list",
                "compliance-report",
                "maintenance-list",
                "aircraft-list",
                "battery-list",
            )
        }
        assert got == set(MODULES)

    def test_forms_and_details_inherit_their_list_module(self):
        assert module_for_url_name("aircraft-update") == "registry"
        assert module_for_url_name("flight-request-update") == "flight"
        assert module_for_url_name("monthly-report-approve") == "reports"
        assert module_for_url_name("maintenance-detail") == "maintenance"

    def test_unknown_screens_have_no_module(self):
        assert module_for_url_name("dashboard") == ""
        assert module_for_url_name(None) == ""
        request = RequestFactory().get("/")
        assert nav_module(request) == {"nav_module": ""}


@pytest.mark.django_db
class TestGenericScreensCarryTheHeader:
    @pytest.mark.parametrize(
        ("url_name", "module"),
        [
            ("aircraft-list", "registry"),
            ("permission-list", "flight"),
            ("maintenance-list", "maintenance"),
            ("battery-list", "inventory"),
        ],
    )
    def test_the_list_header_has_its_module_without_a_tag(
        self, admin_client, url_name, module
    ):
        html = admin_client.get(reverse(url_name)).content.decode()
        assert f'class="page-header page-header--module" data-module="{module}"' in html
        assert "module-tag" not in html  # LV-516: lo dice la orientación

    def test_a_form_header_has_its_module_without_a_tag(self, admin_client):
        html = admin_client.get(reverse("aircraft-create")).content.decode()
        assert 'class="page-header page-header--module" data-module="registry"' in html
        assert "module-tag" not in html  # LV-516: lo dice la orientación

    def test_the_dashboard_has_no_module_header(self, admin_client):
        html = admin_client.get(reverse("dashboard")).content.decode()
        assert "page-header--module" not in html


def test_the_dotted_bar_under_titles_is_gone():
    assert "h1::after" not in IDENTITY
    assert (
        "repeating-linear-gradient(\n    90deg,\n    var(--ac-primary)" not in IDENTITY
    )
