"""`LV-504`: estilo de las listas de Flota y Permisos (placas de identificador y cabecera fija).

Sólo presentación. Datos ficticios.
"""

import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from django.conf import settings
from django.urls import reverse

from apps.core.testing import login_as
from apps.registry.models import Aircraft

CSS = (Path(settings.BASE_DIR) / "static" / "css" / "lists.css").read_text("utf-8")


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("name", "perm"),
    [
        ("aircraft-list", "view_aircraft"),
        ("permission-list", "view_flightpermission"),
    ],
)
def test_both_lists_load_the_sheet(name, perm):
    content = login_as(perm).get(reverse(name)).content.decode()
    assert "css/lists.css" in content


@pytest.mark.django_db
def test_registration_and_serial_are_identifier_plates():
    Aircraft.objects.create(registration="CC-T504", serial_number="FICT504")
    response = login_as("view_aircraft").get(reverse("aircraft-list"))
    rows = response.content.decode().split('id="table-body"')[-1]
    plate = render_to_string(
        "generic/_id_ref.html",
        {"kind": "aircraft", "value": "CC-T504", "extra": "tk-code"},
    )
    assert f"{plate}</a>" in rows
    assert '<span class="tk-code">S/N FICT504</span>' in rows


def test_the_sticky_header_is_screen_only_and_frees_the_scroll_containers():
    block = CSS.split("@media screen and (min-width: 1366px)", 1)[1]
    block = block.split("@media print", 1)[0]
    assert re.search(r"#table-wrapper\.card\s*\{\s*overflow: clip;", block)
    assert re.search(r"\.table-responsive\s*\{\s*overflow: visible;", block)
    assert "position: sticky" in block
    assert "top: var(--ac-sidebar-top, 61px)" in block
    assert "position: sticky" not in CSS.split("@media screen", 1)[0]
