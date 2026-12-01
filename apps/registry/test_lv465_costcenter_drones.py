"""LV-465 (B5): la tarjeta «Drones × permisos» de la ficha de la faena.

Lo que se afirma: «a de n» cuenta sólo drones operativos nombrados por un permiso
**vigente hoy**; el que sólo está en un permiso en trámite (o aprobado por iniciar) se
cuenta aparte y no habilita; los motivos son los códigos de `grounding` con su texto y
cada matrícula enlaza a su ficha; la tarjeta exige los dos permisos de lectura; otra
organización no ve la faena; una faena sin drones se adapta; y el costo no crece por
dron. Datos ficticios (CC8xx, RPA-T…): el repositorio es público.
"""

from datetime import timedelta

import pytest
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext

from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.operations import grounding
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter
from apps.registry.selectors import site_drones

BOTH = ("view_costcenter", "view_flightpermission", "view_aircraftassignment")
TODAY = timezone.localdate()


@pytest.fixture(autouse=True)
def english():
    """Los textos fuente son en inglés; los tests los comparan sin el catálogo."""
    with translation.override("en"):
        yield


def _centre(code="CC801", **kwargs):
    kwargs.setdefault("name", f"Faena {code}")
    kwargs.setdefault("operates_flights", True)
    return CostCenter.objects.create(code=code, **kwargs)


def _drone(centre, n, **kwargs):
    kwargs.setdefault("insurance_expiry", TODAY + timedelta(days=300))
    return Aircraft.objects.create(
        registration=f"RPA-T{n}",
        type="RPA",
        model="Zeta 465",
        manufacturer="Test",
        cost_center=centre,
        **kwargs,
    )


def _permit(centre, drones=(), status="approved", start=-10, end=30):
    permit = FlightPermission.objects.create(
        cost_center=centre,
        status=status,
        permission_number=f"P-465-{FlightPermission.objects.count()}",
        purpose="Survey",
        location="Sitio ficticio",
        valid_from=TODAY + timedelta(days=start),
        valid_until=TODAY + timedelta(days=end),
    )
    permit.aircraft_fleet.set(drones)
    return permit


def _page(centre, *perms, lang="en", **kwargs):
    client = login_as(*(perms or BOTH), **kwargs)
    return client.get(
        reverse("costcenter-detail", args=[centre.pk]), HTTP_ACCEPT_LANGUAGE=lang
    )


def _card(response):
    html = response.content.decode()
    start = html.index('id="site-drones"')
    return html[start : html.index("</section>", start)]


@pytest.fixture
def three(db):
    """Un dron con permiso vigente, uno sólo en trámite y uno sin nada."""
    centre = _centre()
    covered, waiting, bare = (_drone(centre, n) for n in (1, 2, 3))
    _permit(centre, [covered])
    _permit(centre, [waiting], status="requested", start=5, end=60)
    return centre, covered, waiting, bare


@pytest.mark.django_db
class TestTheCount:
    def test_a_of_n_with_one_covered_one_in_process_and_one_bare(self, three):
        centre, covered, waiting, bare = three

        data = site_drones(centre)

        assert (data["total"], data["operational"], data["pending"]) == (3, 1, 1)
        assert [row["aircraft"] for row in data["rows"]] == [waiting, bare]
        by_pk = {row["aircraft"].pk: row for row in data["rows"]}
        assert by_pk[waiting.pk]["pending"] is True
        assert by_pk[bare.pk]["pending"] is False
        for row in data["rows"]:
            assert row["uncovered"] is True

    def test_the_card_says_it_in_one_line(self, three):
        centre, *_ = three

        card = _card(_page(centre))

        assert "1 of 3 drones operational with a permit in force" in card
        assert "1 only with a permit in process or not yet started" in card
        assert "Permit in process" in card
        assert "No permit names it" in card

    def test_an_approved_permit_not_yet_started_is_pending_not_covered(self, db):
        centre = _centre()
        drone = _drone(centre, 1)
        _permit(centre, [drone], start=3, end=40)

        data = site_drones(centre)

        assert (data["operational"], data["pending"]) == (0, 1)

    def test_a_covered_drone_with_another_reason_is_not_counted_as_pending(self, db):
        centre = _centre()
        drone = _drone(centre, 1, insurance_expiry=TODAY - timedelta(days=1))
        _permit(centre, [drone])
        _permit(centre, [drone], status="requested", start=5, end=60)

        data = site_drones(centre)

        assert data["pending"] == 0
        assert data["rows"][0]["pending"] is False

    def test_an_expired_permit_covers_nothing_and_is_not_pending(self, db):
        centre = _centre()
        drone = _drone(centre, 1)
        _permit(centre, [drone], start=-40, end=-2)

        data = site_drones(centre)

        assert (data["operational"], data["pending"]) == (0, 0)
        assert data["rows"][0]["uncovered"] is True

    def test_a_permit_of_another_centre_does_not_cover(self, db):
        centre, other = _centre(), _centre("CC802")
        drone = _drone(centre, 1)
        _permit(other, [drone])

        assert site_drones(centre)["operational"] == 0

    def test_a_permit_that_does_not_name_the_drone_does_not_cover(self, db):
        centre = _centre()
        named, left_out = _drone(centre, 1), _drone(centre, 2)
        _permit(centre, [named])

        data = site_drones(centre)

        assert data["operational"] == 1
        assert [row["aircraft"] for row in data["rows"]] == [left_out]

    def test_a_retired_drone_is_not_counted(self, db):
        centre = _centre()
        _drone(centre, 1, status="retired")

        assert site_drones(centre)["total"] == 0

    def test_a_centre_that_does_not_fly_has_nothing_to_cross(self, db):
        centre = _centre(operates_flights=False)
        _drone(centre, 1)

        assert site_drones(centre) is None
        assert 'id="site-drones"' not in _page(centre).content.decode()


@pytest.mark.django_db
class TestTheReasons:
    def test_grounded_drone_shows_its_reason_with_the_date_it_began(self, db):
        centre = _centre()
        drone = _drone(
            centre, 1, insurance_expiry=TODAY - timedelta(days=4), status="active"
        )
        _permit(centre, [drone])

        data = site_drones(centre)
        card = _card(_page(centre))

        (row,) = data["rows"]
        assert row["uncovered"] is False
        assert [r["code"] for r in row["reasons"]] == ["insurance_expired"]
        assert row["reasons"][0]["since"] == TODAY - timedelta(days=4)
        assert "Insurance expired" in card
        assert (TODAY - timedelta(days=4)).strftime("%d-%m-%Y") in card
        assert "No permit names it" not in card

    def test_an_unknown_start_date_is_left_out_not_invented(self, db):
        centre = _centre()
        drone = _drone(centre, 1, status="damaged")
        _permit(centre, [drone])

        (row,) = site_drones(centre)["rows"]
        card = _card(_page(centre))

        assert row["reasons"][0]["code"] == "airframe_damaged"
        assert row["reasons"][0]["since"] is None
        assert "Aircraft damaged" in card
        assert "since" not in card

    def test_the_warning_names_the_responsible_centre(self, three):
        centre, *_ = three

        card = _card(_page(centre))

        assert "cannot operate until resolved" in card
        assert "Responsible cost center: CC801" in card

    def test_no_warning_when_everyone_can_operate(self, db):
        centre = _centre()
        drone = _drone(centre, 1)
        _permit(centre, [drone])

        card = _card(_page(centre))

        assert "1 of 1 drones operational" in card
        assert "cannot operate until resolved" not in card
        assert "All drones can operate." in card
        assert "<table" not in card

    def test_every_registration_links_to_its_sheet(self, three):
        centre, covered, waiting, bare = three

        card = _card(_page(centre))

        for drone in (waiting, bare):
            assert reverse("aircraft-detail", args=[drone.pk]) in card
            assert drone.registration in card
        assert covered.registration not in card  # operativo: sólo cuenta

    def test_the_card_uses_the_same_codes_as_the_screen_and_the_report(self, db):
        centre = _centre()
        drone = _drone(centre, 1, status="damaged")
        _permit(centre, [drone])
        reasons, _docs, _levels = grounding.aircraft_grounding(drone, TODAY)

        (row,) = site_drones(centre)["rows"]

        assert [r["code"] for r in row["reasons"]] == [r.code for r in reasons]

    def test_every_code_has_a_text(self):
        codes = set(grounding.AIRFRAME_CODES.values()) | {
            "workshop",
            "insurance_missing",
            "insurance_expired",
            "registration_missing",
            "document_expired",
            "level_overdue",
            "no_site",
            "no_permit",
        }
        assert set(grounding.REASON_LABELS) == codes
        assert grounding.reason_label("no_permit") == "No permit names it"

    def test_the_texts_are_translated(self, three):
        centre, *_ = three
        with translation.override("es"):
            card = _card(_page(centre, lang="es"))
            expected = (
                gettext("No permit names it"),
                gettext("Permit in process"),
                gettext("Drones × permits"),
                gettext("Why it cannot operate"),
            )
            assert all(text in card for text in expected)
            assert gettext("No permit names it") != "No permit names it"
            assert "No permit names it" not in card
            assert "Drones × permisos" in card


@pytest.mark.django_db
class TestAccess:
    def test_hidden_without_flightpermission_view(self, three):
        centre, *_ = three
        response = _page(centre, "view_costcenter", "view_aircraftassignment")

        assert response.status_code == 200
        assert response.context["site_drones"] is None
        assert 'id="site-drones"' not in response.content.decode()

    def test_hidden_without_aircraftassignment_view(self, three):
        centre, *_ = three
        response = _page(centre, "view_costcenter", "view_flightpermission")

        assert response.status_code == 200
        assert response.context["site_drones"] is None
        assert 'id="site-drones"' not in response.content.decode()

    def test_shown_with_both(self, three):
        centre, *_ = three

        assert 'id="site-drones"' in _page(centre).content.decode()

    def test_the_sheet_itself_still_needs_its_own_permission(self, three):
        centre, *_ = three

        assert (
            _page(
                centre, "view_flightpermission", "view_aircraftassignment"
            ).status_code
            == 403
        )

    def test_another_tenant_gets_a_404(self, db):
        mine = OperationalTenant.objects.create(name="Mine", slug="mine-465")
        theirs = OperationalTenant.objects.create(name="Theirs", slug="theirs-465")
        centre = _centre(tenant=theirs)
        _drone(centre, 1)

        assert _page(centre, member_of=mine).status_code == 404

    def test_own_tenant_sees_it(self, db):
        mine = OperationalTenant.objects.create(name="Mine", slug="mine-465b")
        centre = _centre(tenant=mine)
        _drone(centre, 1)

        assert 'id="site-drones"' in _page(centre, member_of=mine).content.decode()


@pytest.mark.django_db
class TestShapes:
    def test_no_drones(self, db):
        centre = _centre()

        card = _card(_page(centre))

        assert "No drones assigned." in card
        assert "<table" not in card
        assert "cannot operate" not in card

    def test_a_single_drone_covered(self, db):
        centre = _centre()
        _permit(centre, [_drone(centre, 1)])

        card = _card(_page(centre))

        assert "1 of 1 drones operational with a permit in force" in card
        assert "<table" not in card

    def test_a_single_drone_without_permit(self, db):
        centre = _centre()
        _drone(centre, 1)

        card = _card(_page(centre))

        assert "0 of 1 drones operational" in card
        assert "No permit names it" in card
        assert "only with a permit in process" not in card


@pytest.mark.django_db
class TestCost:
    def _count(self, centre):
        ContentType.objects.get_for_model(Aircraft)  # calienta la caché
        with CaptureQueriesContext(connection) as queries:
            site_drones(centre)
        return len(queries)

    def test_the_cost_does_not_grow_per_drone(self, db, monkeypatch):
        # `level_statuses` ya costaba por aeronave en `manual._level_counts` (conocido):
        # se anula para medir lo que agrega la tarjeta.
        monkeypatch.setattr(grounding, "level_statuses", lambda *a, **k: [])
        centre = _centre()
        small = [_drone(centre, n) for n in (1, 2)]
        _permit(centre, small[:1])
        _permit(centre, small[1:], status="requested", start=2, end=50)
        cost_small = self._count(centre)

        more = [_drone(centre, n) for n in range(3, 9)]
        _permit(centre, more[:3])
        assert Aircraft.objects.filter(cost_center=centre).count() == 8

        assert self._count(centre) == cost_small
        assert cost_small <= 6

    def test_the_page_cost_does_not_grow_per_drone(self, db, monkeypatch):
        monkeypatch.setattr(grounding, "level_statuses", lambda *a, **k: [])
        centre = _centre()
        for n in (1, 2):
            _permit(centre, [_drone(centre, n)])
        client = login_as(*BOTH)
        url = reverse("costcenter-detail", args=[centre.pk])
        client.get(url)  # calienta cachés

        with CaptureQueriesContext(connection) as small:
            client.get(url)
        for n in range(3, 9):
            _permit(centre, [_drone(centre, n)])
        with CaptureQueriesContext(connection) as big:
            client.get(url)

        assert len(big) == len(small)
