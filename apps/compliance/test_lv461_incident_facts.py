"""LV-461: hechos del incidente en `NonConformity` (hora, lugar, lesiones, daños,
aeronave y piloto de la flota o externos, informe escrito). Datos ficticios."""

import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.compliance.models import NonConformity
from apps.compliance.test_lv372_tenant_scope import world  # noqa: F401
from apps.core.testing import login_as

INCIDENT = NonConformity.SOURCE_INCIDENT


def _finding(center=None, **kwargs):
    kwargs.setdefault("title", "Incidente ficticio")
    kwargs.setdefault("source", INCIDENT)
    kwargs.setdefault("description", "Caida en pruebas.")
    return NonConformity.objects.create(cost_center=center, **kwargs)


def _post_data(center, **extra):
    data = {
        "title": "Incidente CC800",
        "source": INCIDENT,
        "cost_center": center.pk,
        "detected_on": "2026-11-28",
        "description": "Caida en pruebas.",
        "root_cause_category": NonConformity.CAUSE_UNDETERMINED,
    }
    data.update(extra)
    return data


class TestConstraints:
    @pytest.mark.django_db
    def test_aircraft_and_external_aircraft_together_is_refused(self, world):  # noqa: F811
        center, aircraft = world["a"]["center"], world["a"]["aircraft"]
        with pytest.raises(IntegrityError), transaction.atomic():
            _finding(center, aircraft=aircraft, external_aircraft="Modelo X")

    @pytest.mark.django_db
    def test_pilot_and_external_pilot_together_is_refused(self, world):  # noqa: F811
        center, operator = world["a"]["center"], world["a"]["operator"]
        with pytest.raises(IntegrityError), transaction.atomic():
            _finding(center, pilot=operator, external_pilot="Piloto Ext")

    @pytest.mark.django_db
    def test_either_one_alone_is_fine(self, world):  # noqa: F811
        center = world["a"]["center"]
        _finding(center, aircraft=world["a"]["aircraft"])
        _finding(center, external_aircraft="Modelo X", external_pilot="Piloto Ext")


class TestClean:
    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "field,value",
        [
            ("occurred_time", datetime.time(10, 30)),
            ("location", "Sector norte"),
            ("injuries", False),
            ("property_damage", True),
            ("external_aircraft", "Modelo X"),
            ("external_pilot", "Piloto Ext"),
            ("written_report_on", datetime.date(2026, 11, 29)),
        ],
    )
    def test_incident_facts_need_the_incident_source(self, field, value, db):
        finding = NonConformity(
            title="x",
            source=NonConformity.SOURCE_REFLIGHT,
            description="d",
            **{field: value},
        )
        with pytest.raises(ValidationError) as caught:
            finding.full_clean()
        assert field in caught.value.message_dict

    @pytest.mark.django_db
    def test_aircraft_and_pilot_need_the_incident_source(self, world):  # noqa: F811
        row = world["a"]
        for field, value in (("aircraft", row["aircraft"]), ("pilot", row["operator"])):
            finding = NonConformity(
                title="x",
                source=NonConformity.SOURCE_AUDIT_FINDING,
                description="d",
                cost_center=row["center"],
                **{field: value},
            )
            with pytest.raises(ValidationError) as caught:
                finding.full_clean()
            assert field in caught.value.message_dict

    @pytest.mark.django_db
    def test_a_non_incident_without_facts_is_valid(self, db):
        NonConformity(
            title="x", source=NonConformity.SOURCE_REFLIGHT, description="d"
        ).full_clean()

    @pytest.mark.django_db
    def test_aircraft_of_another_tenant_is_refused(self, world):  # noqa: F811
        finding = NonConformity(
            title="x",
            source=INCIDENT,
            description="d",
            cost_center=world["a"]["center"],
            aircraft=world["b"]["aircraft"],
        )
        with pytest.raises(ValidationError) as caught:
            finding.full_clean()
        assert "aircraft" in caught.value.message_dict

    @pytest.mark.django_db
    def test_pilot_of_another_tenant_is_refused(self, world):  # noqa: F811
        finding = NonConformity(
            title="x",
            source=INCIDENT,
            description="d",
            cost_center=world["a"]["center"],
            pilot=world["b"]["operator"],
        )
        with pytest.raises(ValidationError) as caught:
            finding.full_clean()
        assert "pilot" in caught.value.message_dict

    @pytest.mark.django_db
    def test_same_tenant_fleet_and_roster_are_valid(self, world):  # noqa: F811
        row = world["a"]
        NonConformity(
            title="x",
            source=INCIDENT,
            description="d",
            cost_center=row["center"],
            aircraft=row["aircraft"],
            pilot=row["operator"],
        ).full_clean()

    @pytest.mark.django_db
    def test_both_aircraft_kinds_are_refused_before_the_database(self, world):  # noqa: F811
        row = world["a"]
        finding = NonConformity(
            title="x",
            source=INCIDENT,
            description="d",
            cost_center=row["center"],
            aircraft=row["aircraft"],
            external_aircraft="Modelo X",
        )
        with pytest.raises(ValidationError) as caught:
            finding.full_clean()
        assert "external_aircraft" in caught.value.message_dict


class TestScreens:
    @pytest.mark.django_db
    def test_create_saves_and_shows_every_field(self, world):  # noqa: F811
        row = world["a"]
        client = login_as(
            "add_nonconformity", "view_nonconformity", member_of=row["tenant"]
        )
        page = client.get(reverse("nonconformity-create")).content.decode()
        for name in NonConformity.INCIDENT_ONLY_FIELDS:
            assert f'name="{name}"' in page, name
        response = client.post(
            reverse("nonconformity-create"),
            _post_data(
                row["center"],
                occurred_time="10:30",
                location="Sector norte CC800",
                injuries="false",
                property_damage="true",
                external_aircraft="Modelo X, prestado",
                pilot=row["operator"].pk,
                written_report_on="2026-11-29",
            ),
        )
        assert response.status_code == 302, response.content.decode()[:2000]
        finding = NonConformity.objects.get()
        assert finding.occurred_time == datetime.time(10, 30)
        assert finding.location == "Sector norte CC800"
        assert finding.injuries is False
        assert finding.property_damage is True
        assert finding.external_aircraft == "Modelo X, prestado"
        assert finding.aircraft is None
        assert finding.pilot == row["operator"]
        assert finding.written_report_on == datetime.date(2026, 11, 29)

    @pytest.mark.django_db
    def test_unknown_stays_null_not_false(self, world):  # noqa: F811
        row = world["a"]
        client = login_as("add_nonconformity", member_of=row["tenant"])
        client.post(
            reverse("nonconformity-create"),
            _post_data(row["center"], injuries="unknown", property_damage="unknown"),
        )
        finding = NonConformity.objects.get()
        assert finding.injuries is None
        assert finding.property_damage is None

    @pytest.mark.django_db
    def test_create_refuses_facts_on_another_source(self, world):  # noqa: F811
        row = world["a"]
        client = login_as("add_nonconformity", member_of=row["tenant"])
        response = client.post(
            reverse("nonconformity-create"),
            _post_data(
                row["center"],
                source=NonConformity.SOURCE_REFLIGHT,
                location="Sector norte",
            ),
        )
        assert response.status_code == 200
        assert NonConformity.objects.count() == 0

    @pytest.mark.django_db
    def test_create_refuses_an_aircraft_of_another_tenant(self, world):  # noqa: F811
        row = world["a"]
        client = login_as("add_nonconformity", member_of=row["tenant"])
        response = client.post(
            reverse("nonconformity-create"),
            _post_data(row["center"], aircraft=world["b"]["aircraft"].pk),
        )
        assert response.status_code == 200
        assert NonConformity.objects.count() == 0

    @pytest.mark.django_db
    def test_edit_shows_the_saved_values_and_does_not_erase_them(self, world):  # noqa: F811
        """LV-211: guardar la edicion sin tocar los campos nuevos no los borra."""
        row = world["a"]
        finding = _finding(
            row["center"],
            occurred_time=datetime.time(9, 5),
            location="Sector sur",
            injuries=True,
            property_damage=False,
            aircraft=row["aircraft"],
            external_pilot="Piloto Ext",
            written_report_on=datetime.date(2026, 11, 29),
        )
        client = login_as(
            "change_nonconformity", "view_nonconformity", member_of=row["tenant"]
        )
        url = reverse("nonconformity-update", args=[finding.pk])
        page = client.get(url).content.decode()
        for name in NonConformity.INCIDENT_ONLY_FIELDS:
            assert f'name="{name}"' in page, name
        assert "Sector sur" in page
        # Reenvia exactamente lo que el formulario mostro.
        form = client.get(url).context["form"]
        data = {
            name: ("" if value is None else value)
            for name, value in form.initial.items()
        }
        data.update(
            {
                "injuries": "true",
                "property_damage": "false",
                "title": finding.title,
                "description": finding.description,
                "source": INCIDENT,
                "cost_center": row["center"].pk,
                "detected_on": "2026-11-28",
                "root_cause_category": NonConformity.CAUSE_UNDETERMINED,
                "occurred_time": "09:05",
                "written_report_on": "2026-11-29",
                "aircraft": row["aircraft"].pk,
                "location": "Sector sur",
                "external_pilot": "Piloto Ext",
            }
        )
        response = client.post(url, data)
        assert response.status_code == 302, response.content.decode()[:2000]
        finding.refresh_from_db()
        assert finding.occurred_time == datetime.time(9, 5)
        assert finding.location == "Sector sur"
        assert finding.injuries is True
        assert finding.property_damage is False
        assert finding.aircraft == row["aircraft"]
        assert finding.external_pilot == "Piloto Ext"
        assert finding.written_report_on == datetime.date(2026, 11, 29)

    @pytest.mark.django_db
    @pytest.mark.parametrize("name", ["nonconformity-create"])
    def test_create_without_permission_is_403(self, name, world):  # noqa: F811
        client = login_as("view_nonconformity", member_of=world["a"]["tenant"])
        assert client.get(reverse(name)).status_code == 403
        assert client.post(reverse(name), {}).status_code == 403

    @pytest.mark.django_db
    def test_edit_without_permission_is_403(self, world):  # noqa: F811
        row = world["a"]
        finding = _finding(row["center"])
        client = login_as("view_nonconformity", member_of=row["tenant"])
        url = reverse("nonconformity-update", args=[finding.pk])
        assert client.get(url).status_code == 403
        assert client.post(url, {}).status_code == 403

    @pytest.mark.django_db
    def test_other_tenant_finding_is_not_found(self, world):  # noqa: F811
        theirs = _finding(world["b"]["center"], location="Sector ajeno")
        client = login_as(
            "change_nonconformity", "view_nonconformity", member_of=world["a"]["tenant"]
        )
        assert (
            client.get(reverse("nonconformity-update", args=[theirs.pk])).status_code
            == 404
        )
        assert (
            client.get(reverse("nonconformity-detail", args=[theirs.pk])).status_code
            == 404
        )

    @pytest.mark.django_db
    def test_detail_shows_pending_for_unknown_and_values_when_known(self, world):  # noqa: F811
        row = world["a"]
        client = login_as("view_nonconformity", member_of=row["tenant"])
        empty = _finding(row["center"], title="Incidente vacio")
        page = client.get(reverse("nonconformity-detail", args=[empty.pk])).content
        page = page.decode()
        assert page.count("Pendiente") >= 7
        known = _finding(
            row["center"],
            title="Incidente completo",
            occurred_time=datetime.time(10, 30),
            location="Sector norte CC800",
            injuries=False,
            property_damage=True,
            external_aircraft="Modelo X, prestado",
            pilot=row["operator"],
            written_report_on=datetime.date(2026, 11, 29),
        )
        page = client.get(reverse("nonconformity-detail", args=[known.pk])).content
        page = page.decode()
        assert "10:30" in page
        assert "Sector norte CC800" in page
        assert "Modelo X, prestado" in page
        assert "No está en la flota" in page
        assert row["operator"].full_name in page
        assert "29-11-2026" in page
        assert "Pendiente" not in page

    @pytest.mark.django_db
    def test_detail_of_a_non_incident_hides_the_incident_rows(self, world):  # noqa: F811
        row = world["a"]
        client = login_as("view_nonconformity", member_of=row["tenant"])
        finding = _finding(row["center"], source=NonConformity.SOURCE_REFLIGHT)
        page = client.get(reverse("nonconformity-detail", args=[finding.pk]))
        assert "Hora del hecho" not in page.content.decode()
