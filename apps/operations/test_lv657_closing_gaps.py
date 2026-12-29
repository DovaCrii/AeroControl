"""LV-657: brechas de cierre antes del 1 de enero. Todo es presentación."""

import re
from datetime import date, timedelta
from pathlib import Path

import polib
import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone, translation

from apps.core.testing import login_as
from apps.operations.forms import FlightPermissionForm
from apps.operations.models import FlightPermission
from apps.operations.permit_attention import validity_line
from apps.registry.models import Aircraft, Operator

BASE = Path(settings.BASE_DIR)


def _css(name):
    return (BASE / "static" / "css" / name).read_text(encoding="utf-8")


def _spanish_page(client, url):
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "es"
    return client.get(url, HTTP_ACCEPT_LANGUAGE="es").content.decode()


def test_monthly_close_actions_wrap_below_1680_and_cost_center_name_too():
    block = _css("app.css").split("@media (max-width: 1679.98px) {", 1)[1][:600]
    assert re.search(
        r"\.monthly-close \.close-actions form \{ flex-wrap: wrap; \}", block
    )
    assert ".monthly-close .close-note { flex: 1 0 100%; }" in block
    assert ".table.monthly-close tbody td:first-child { white-space: normal; }" in block


def test_long_operator_name_wraps():
    assert re.search(
        r"\.wt-operators \.table-primary-value \{ white-space: normal;",
        _css("operators.css"),
    )


def test_empty_row_sentence_wraps():
    assert (
        ".table:not(.table-normalized) td[colspan]:first-child { white-space: normal; }"
        in _css("app.css")
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url_name,codename",
    [
        ("flight-request-list", "view_flightrequest"),
        ("flight-log-list", "view_flightloganalysis"),
    ],
)
def test_empty_list_does_not_repeat_the_page_title(url_name, codename):
    html = _spanish_page(login_as(codename), reverse(url_name))
    body = html.split('id="table-body"', 1)[1].split("</tbody>", 1)[0]
    assert "empty-state__title" not in body
    assert " -- " not in body


def _expired_pair():
    yesterday = timezone.localdate() - timedelta(days=1)
    aircraft = Aircraft.objects.create(
        registration="RPA-9001",
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        insurance_expiry=yesterday,
    )
    operator = Operator.objects.create(
        employee_id="E-9001",
        full_name="Persona Ficticia",
        credential_expiry=yesterday,
    )
    return aircraft, operator, yesterday


@pytest.mark.django_db
def test_new_permit_marks_expired_insurance_and_credential_without_blocking():
    aircraft, operator, yesterday = _expired_pair()
    html = _spanish_page(login_as("add_flightpermission"), reverse("permission-create"))

    assert yesterday.strftime("%d-%m-%Y") in html
    assert yesterday.isoformat() not in html
    assert "Credencial vencida" in html
    assert re.search(
        r'badge sev-critical"><span aria-hidden="true">⚠</span> Vencido', html
    )
    # Sólo presentación: ambos siguen ofrecidos y habilitados.
    form = FlightPermissionForm()
    assert aircraft in form.fields["aircraft_fleet"].queryset
    assert operator in form.fields["operators"].queryset
    for value in (aircraft.pk, operator.pk):
        tag = re.search(rf'<input[^>]*value="{value}"[^>]*>', html).group(0)
        assert "disabled" not in tag


@pytest.mark.django_db
def test_validity_text_uses_day_month_year():
    start = date(2030, 12, 31)
    permit = FlightPermission(valid_from=start, valid_until=start + timedelta(days=30))
    with translation.override("es"):
        assert "31-12-2030" in validity_line(permit, today=date(2030, 12, 1))["text"]
        late = validity_line(permit, today=date(2031, 6, 1))["text"]
    assert "30-01-2031" in late


@pytest.mark.django_db
def test_can_i_fly_button_says_check():
    html = _spanish_page(
        login_as("view_flightpermission", "view_aircraft", "view_operator"),
        reverse("can-i-fly"),
    )
    button = re.search(r'<button class="btn btn-primary">([^<]*)</button>', html)
    assert button.group(1) == "Comprobar"


@pytest.mark.django_db
def test_permit_show_filter_does_not_claim_in_force():
    html = _spanish_page(
        login_as("view_flightpermission"),
        reverse("permission-list") + "?is_active=active",
    )
    select = html.split('id="id-filter-active"', 1)[1].split("</select>", 1)[0]
    assert "No archivados" in select
    assert "igentes" not in select
    assert "Sólo vigentes" not in html


def test_the_catalogue_addresses_the_reader_as_usted():
    second_person = re.compile(
        r"\b(Gestiona|Prepara|Controla|Restaura|Configura|Coordina|Conserva|Corre|"
        r"Registra una|Importa un|Separa un|Respondiste|dejes|hayas|marques)\b"
    )
    po = polib.pofile(str(BASE / "locale" / "es" / "LC_MESSAGES" / "django.po"))
    found = [e.msgstr for e in po if not e.obsolete and second_person.search(e.msgstr)]
    assert found == []
