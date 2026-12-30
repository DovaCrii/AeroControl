"""LV-664: selector único de aeronaves y operadores, con filas, chips y nombre accesible."""

from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import login_as
from apps.operations.forms import FlightPermissionForm
from apps.registry.models import Aircraft, Operator

SCRIPT = Path(settings.BASE_DIR) / "static" / "js" / "roster-filter.js"


class Cells(HTMLParser):
    """Texto de cada `.roster-cell`, en orden."""

    def __init__(self, content):
        super().__init__()
        self.cells = []
        self.depth = 0
        self.feed(content)
        self.cells = [" ".join(cell.split()) for cell in self.cells]

    def handle_starttag(self, tag, attrs):
        if self.depth:
            self.depth += tag == "span"
        elif "roster-cell" in (dict(attrs).get("class") or "").split():
            self.depth = 1
            self.cells.append("")

    def handle_endtag(self, tag):
        if self.depth and tag == "span":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.cells[-1] += data


@pytest.fixture(autouse=True)
def english(settings):
    settings.LANGUAGE_CODE = "en"


def _aircraft(registration, days=None, serial=None):
    return Aircraft.objects.create(
        registration=registration,
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        serial_number=serial,
        insurance_expiry=None
        if days is None
        else timezone.localdate() + timedelta(days=days),
    )


def _get():
    client = login_as("add_flightpermission")
    return client.get(reverse("permission-create")).content.decode()


@pytest.mark.django_db
class TestAircraftRows:
    def test_each_fact_has_its_own_cell_and_the_expired_one_is_marked(self):
        lapsed = _aircraft("RPA-0001", days=-3, serial="FICT1")
        _aircraft("RPA-0002")

        cells = Cells(_get()).cells

        date = lapsed.insurance_expiry.strftime("%d-%m-%Y")
        assert cells == [
            "RPA-0001",
            "M4E",
            "FICT1",
            f"{date} ⚠ Expired",
            "RPA-0002",
            "M4E",
            "—",
            "—",
        ]

    def test_the_filterable_text_is_still_the_choice_label(self):
        aircraft = _aircraft("RPA-0001", days=30, serial="FICT1")
        label = FlightPermissionForm._aircraft_label(aircraft)

        assert f'data-roster-text="{label}"' in _get()

    def test_operators_only_carry_the_expired_mark(self):
        Operator.objects.create(
            employee_id="E-1",
            full_name="Persona Ficticia",
            credential_expiry=timezone.localdate() - timedelta(days=2),
        )

        content = _get()

        assert Cells(content).cells == []
        assert 'data-roster-expired="Credential expired"' in content
        assert "roster-options--rows" not in content


@pytest.mark.django_db
class TestAccessibleGroup:
    @pytest.mark.parametrize("name", ["operators", "aircraft_fleet"])
    def test_the_roster_is_a_named_group_the_error_summary_can_reach(self, name):
        content = _get()

        assert f'role="group" id="id_{name}" aria-labelledby="id_{name}_label"' in (
            content
        )
        assert f'id="id_{name}_label"' in content

    def test_there_is_a_place_for_the_chips_with_a_translated_label(self):
        content = _get()

        assert "data-roster-chips" in content
        assert 'data-roster-remove-label="Remove {name}"' in content

    def test_the_chips_are_plain_buttons_that_do_not_submit(self):
        script = SCRIPT.read_text(encoding="utf-8")

        assert "button.type = 'button'" in script
        assert "button.name" not in script
        assert "innerHTML" not in script


@pytest.mark.django_db
class TestNoNewQueries:
    def test_the_queries_do_not_grow_with_the_fleet(self):
        client = login_as("add_flightpermission")
        url = reverse("permission-create")
        _aircraft("RPA-0001")
        client.get(url)  # calienta la sesión y la caché de ContentType
        with CaptureQueriesContext(connection) as one:
            client.get(url)
        for index in range(2, 8):
            _aircraft(f"RPA-000{index}")
        with CaptureQueriesContext(connection) as many:
            client.get(url)

        assert len(many) == len(one)
