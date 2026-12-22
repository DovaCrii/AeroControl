"""LV-509: el aviso formal de las alertas para copiar y pegar en Outlook. Datos ficticios."""

from datetime import date, timedelta
from uuid import uuid4

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone, translation

from apps.compliance.models import Alert, AlertRule
from apps.compliance.notices import MAX_NOTICE_ALERTS
from apps.core.models import OperationalTenant
from apps.core.testing import login_as
from apps.registry.models import Aircraft, CostCenter

TODAY = timezone.localdate()


def _alert(tenant, code, registration, days, **extra):
    center = CostCenter.objects.get_or_create(
        code=code,
        defaults={"name": f"Faena {code}", "tenant": tenant, "responsible": "Fulano"},
    )[0]
    aircraft = Aircraft.objects.create(
        registration=registration,
        type="RPA",
        model="M3",
        manufacturer="DJI",
        cost_center=center,
        tenant=tenant,
        status="active",
    )
    rule = AlertRule.objects.get_or_create(
        name=f"Seguro {tenant.slug}",
        tenant=tenant,
        defaults={
            "entity_type": "registry.aircraft",
            "field_to_watch": "insurance_expiry",
        },
    )[0]
    return Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        message="Mensaje interno reservado",
        notes="Nota interna reservada",
        watched_value=(TODAY + timedelta(days=days)).isoformat(),
        **extra,
    )


@pytest.fixture
def world(db):
    a = OperationalTenant.objects.create(name="E a", slug="e-a")
    b = OperationalTenant.objects.create(name="E b", slug="e-b")
    return {
        "a": a,
        "mine": _alert(a, "CC-A", "RPA-A1", 10),
        "other": _alert(a, "CC-A", "RPA-A2", -1),
        "foreign": _alert(b, "CC-B", "RPA-B1", 5),
    }


def _login(world, *codenames, **user_fields):
    client = login_as(*codenames, member_of=world["a"])
    for name, value in user_fields.items():
        setattr(client.user, name, value)
    client.user.save()
    return client


def _get(client, *alerts, language="es"):
    query = "&".join(f"ids={getattr(a, 'pk', a)}" for a in alerts)
    with translation.override(language):
        return client.get(
            f"{reverse('alert-notice')}?{query}", HTTP_ACCEPT_LANGUAGE=language
        )


def test_needs_view_alert(world):
    client = _login(world)
    assert _get(client, world["mine"]).status_code == 403


def test_foreign_resolved_and_bad_ids_do_not_appear(world):
    client = _login(world, "view_alert")
    Alert.objects.filter(pk=world["other"].pk).update(is_resolved=True)
    response = _get(client, world["foreign"], world["other"], "nope", uuid4())
    assert response.status_code == 200
    assert response.context["notice"] is None
    assert b"RPA-B1" not in response.content
    assert b"RPA-A2" not in response.content


def test_mixed_selection_keeps_only_own_alerts(world):
    client = _login(world, "view_alert")
    notice = _get(client, world["mine"], world["foreign"]).context["notice"]
    assert [item["entity"] for item in notice["items"]] == ["RPA-A1"]


def test_single_notice_content(world):
    client = _login(world, "view_alert", first_name="Ana", last_name="Soto")
    response = _get(client, world["mine"])
    notice = response.context["notice"]
    due = (TODAY + timedelta(days=10)).strftime("%d-%m-%Y")
    assert notice["subject"] == f"[AeroControl] Seguro JAC · RPA-A1 · CC-A · {due}"
    assert notice["greeting"] == "Estimado/a administrador/a:"
    assert notice["items"][0]["situation"] == "Por vencer: quedan 10 días."
    assert notice["signature"] == [
        "Ana Soto",
        "Levantamiento Digital",
        "Captura de Realidad y Modelamiento",
    ]
    text = notice["text"]
    assert "Acción requerida: Renovar el seguro JAC" in text
    assert "fecha comprometida" in text
    # Ni notas internas, ni mensaje de la alerta, ni el responsable del centro de costo.
    for private in ("reservad", "Fulano"):
        assert private not in text
        assert private not in response.content.decode()


@pytest.mark.parametrize(
    ("days", "expected"),
    [
        (1, "Por vencer: queda 1 día."),
        (0, "Vence hoy."),
        (-1, "Atrasada: 1 día de atraso."),
        (-3, "Atrasada: 3 días de atraso."),
    ],
)
def test_situation_wording(world, days, expected):
    Alert.objects.filter(pk=world["mine"].pk).update(
        watched_value=(TODAY + timedelta(days=days)).isoformat()
    )
    client = _login(world, "view_alert")
    notice = _get(client, world["mine"]).context["notice"]
    assert notice["items"][0]["situation"] == expected


def test_alert_without_date_invents_none(world):
    Alert.objects.filter(pk=world["mine"].pk).update(watched_value="")
    client = _login(world, "view_alert")
    notice = _get(client, world["mine"]).context["notice"]
    assert notice["items"][0]["due_text"] == ""
    assert notice["subject"] == "[AeroControl] Seguro JAC · RPA-A1 · CC-A"


def test_owner_greeting_and_private_data_redacted(world):
    client = _login(
        world,
        "view_alert",
        first_name="Luis",
        last_name="Paz",
        username="ana@ejemplo.test",
    )
    owner = client.user
    Alert.objects.filter(pk=world["mine"].pk).update(assigned_to=owner)
    Aircraft.objects.filter(pk=world["mine"].object_id).update(
        registration="X 11.111.111-1"
    )
    notice = _get(client, world["mine"]).context["notice"]
    assert notice["greeting"] == "Estimado/a Luis Paz:"
    assert "11.111.111-1" not in notice["text"]
    assert "ejemplo.test" not in notice["text"]


def test_several_alerts_make_one_table_and_escape_user_data(world):
    Aircraft.objects.filter(pk=world["mine"].object_id).update(registration="<b>x")
    client = _login(world, "view_alert")
    response = _get(client, world["mine"], world["other"])
    notice = response.context["notice"]
    assert notice["single"] is False
    # Lo atrasado primero.
    assert [item["tone"] for item in notice["items"]] == ["overdue", "due"]
    assert notice["subject"].startswith("[AeroControl] 2 pendientes · CC-A · ")
    html = response.content.decode()
    assert "&lt;b&gt;x" in html
    assert "<b>x" not in html
    assert " style=" not in html.split('id="notice-preview"')[1].split("</main>")[0]
    assert 'src="data:image/png;base64,' in html


def test_the_number_of_ids_is_capped(world):
    client = _login(world, "view_alert")
    ids = [uuid4() for _ in range(MAX_NOTICE_ALERTS)]
    response = _get(client, *ids, world["mine"])
    assert response.context["truncated"] is True
    assert response.context["notice"] is None


def test_the_list_offers_the_notice_per_row_and_for_the_selection(world):
    client = _login(world, "view_alert")
    html = client.get(reverse("alert-list")).content.decode()
    assert f"{reverse('alert-notice')}?ids={world['mine'].pk}" in html
    assert 'id="bulk-notice"' in html


def test_dates_are_day_month_year(world):
    Alert.objects.filter(pk=world["mine"].pk).update(watched_value="2030-03-09")
    client = _login(world, "view_alert")
    notice = _get(client, world["mine"]).context["notice"]
    assert notice["items"][0]["due"] == date(2030, 3, 9)
    assert notice["items"][0]["due_text"] == "09-03-2030"
