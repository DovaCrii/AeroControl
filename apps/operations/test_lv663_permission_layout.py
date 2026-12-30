"""LV-663: el formulario del permiso a todo el ancho, con rejilla y resumen lateral."""

from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter, Operator

VOID = {"input", "br", "img", "meta", "link", "hr", "source", "col"}
ROSTERS = {"operators", "aircraft_fleet"}


class Page(HTMLParser):
    """Las etiquetas del `<form>` principal, en orden, con sus ancestros."""

    def __init__(self, content):
        super().__init__()
        self.stack = []
        self.tags = []
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs, list(self.stack)))
        if tag not in VOID:
            self.stack.append((tag, attrs))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def in_permit_form(self):
        """Lo que está dentro del `<form>` que contiene el permiso."""
        return [
            item
            for item in self.tags
            if any(
                tag == "form" and attrs.get("method") == "post"
                for tag, attrs in item[2]
            )
            and any("fx-form" in classes(attrs) for _, attrs in item[2])
        ]


def classes(attrs):
    return (attrs.get("class") or "").split()


@pytest.fixture
def permit(db):
    cost_center = CostCenter.objects.create(code="CC000", name="Faena ficticia")
    today = timezone.localdate()
    permission = FlightPermission.objects.create(
        cost_center=cost_center,
        purpose="aerial_survey",
        area_type="dan91",
        status="requested",
        location="Sector ficticio",
        valid_from=today,
        valid_until=today + timedelta(days=30),
    )
    permission.operators.add(
        Operator.objects.create(employee_id="E-1", full_name="Persona Ficticia")
    )
    permission.aircraft_fleet.add(
        Aircraft.objects.create(
            registration="RPA-0001",
            type="Multirotor",
            model="M4E",
            manufacturer="DJI",
        )
    )
    return permission


def _pages(permit):
    client = login_as(
        "add_flightpermission",
        "change_flightpermission",
        "view_flightpermission",
        "change_geoplan",
        "view_geoplan",
    )
    create = reverse("permission-create")
    edit = reverse("permission-update", args=[permit.pk])
    for url in (create, edit, f"{create}?ubicacion=manual", f"{edit}?ubicacion=manual"):
        response = client.get(url)
        assert response.status_code == 200, url
        yield url, response


@pytest.mark.django_db
class TestEveryFieldIsStillThere:
    def test_each_visible_field_is_drawn_inside_the_grid(self, permit):
        for url, response in _pages(permit):
            inside = Page(response.content.decode()).in_permit_form()
            for field in response.context["form"].visible_fields():
                controls = [
                    ancestors
                    for tag, attrs, ancestors in inside
                    if tag in ("input", "select", "textarea")
                    and attrs.get("name") == field.name
                ]
                assert controls, (url, field.name)
                if field.name not in ROSTERS | {"source_plan"}:
                    assert any(
                        "fx-cell" in classes(attrs) for _, attrs in controls[0]
                    ), (url, field.name)


@pytest.mark.django_db
class TestTheSideSummaryAndActions:
    def test_one_primary_button_after_the_last_field(self, permit):
        for url, response in _pages(permit):
            inside = Page(response.content.decode()).in_permit_form()
            primary = [
                index
                for index, (tag, attrs, _) in enumerate(inside)
                if "btn-primary" in classes(attrs)
            ]
            last_field = max(
                index
                for index, (tag, attrs, _) in enumerate(inside)
                if tag in ("input", "select", "textarea") and attrs.get("name")
            )
            assert len(primary) == 1, url
            assert primary[0] > last_field, url
            assert any(
                "fx-aside" in classes(attrs) for _, attrs in inside[primary[0]][2]
            ), url

    def test_the_draft_panel_is_inside_the_form_and_cancel_is_a_link(self, permit):
        for url, response in _pages(permit):
            inside = Page(response.content.decode()).in_permit_form()
            assert any("data-form-draft" in attrs for _, attrs, _ in inside), url
            cancel = [a for _, a, _ in inside if "data-history-back" in a]
            assert "btn-link" in classes(cancel[0]), url

    def test_every_summary_link_points_to_a_section(self, permit):
        for url, response in _pages(permit):
            inside = Page(response.content.decode()).in_permit_form()
            sections = {a["id"] for _, a, _ in inside if "data-fx-section" in a}
            links = [
                attrs["href"][1:]
                for tag, attrs, ancestors in inside
                if tag == "a"
                and any("data-fx-summary" in parent for _, parent in ancestors)
                and attrs["href"] != "#form-error-summary"
            ]
            assert links, url
            assert set(links) == sections, url

    def test_the_assets_are_loaded_and_the_script_has_no_text(self, permit):
        for url, response in _pages(permit):
            content = response.content.decode()
            assert "css/forms" in content, url
            assert "js/form-summary" in content, url
        script = Path(settings.BASE_DIR) / "static" / "js" / "form-summary.js"
        assert "textContent = '" not in script.read_text(encoding="utf-8").replace(
            "textContent = '';", ""
        )
