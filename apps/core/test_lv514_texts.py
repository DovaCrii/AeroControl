"""`LV-514` (D3 y D4 de `docs/rediseno/sistema-visual.md`): dos textos que salían mal en español.

- **D3**: la opción vacía de un `<select>` de un campo con `choices` es `BLANK_CHOICE_LABEL` de Django
  6.1, y el catálogo de Django no la traduce: salía «- Select an option -». Se traduce en un punto
  único (`CoreConfig.ready`, que Django deja para eso) y el catálogo del proyecto. Nada cambia en lo
  que se envía ni en lo que se valida: la opción sigue valiendo `""`.
- **D4**: el botón de la bandeja decía «Abierta» (un estado) en vez de «Abrir» (una acción), porque
  `msgid "Open"` era uno solo para los dos sentidos. (El botón de las zonas del espacio aéreo se
  prueba en `apps/airspace/test_lv361_review.py`.)
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.forms import modelform_factory
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext, pgettext

from apps.compliance.models import Alert, AlertRule
from apps.core.testing import login_as
from apps.registry.models import Aircraft, CostCenter

pytestmark = pytest.mark.django_db

BLANK_EN = "- Select an option -"
BLANK_ES = "- Seleccione una opción -"


def _form():
    # `contract_status` tiene `choices` y `blank=True`: Django le dibuja la opción vacía.
    return modelform_factory(CostCenter, fields=["contract_status"])


def test_the_blank_option_of_a_choice_field_is_in_spanish():
    with translation.override("es"):
        html = str(_form()()["contract_status"])
    assert f'<option value="">{BLANK_ES}</option>' in html
    assert BLANK_EN not in html


def test_the_blank_option_stays_in_english_in_english():
    with translation.override("en"):
        html = str(_form()()["contract_status"])
    assert f'<option value="">{BLANK_EN}</option>' in html


def test_the_blank_option_still_submits_an_empty_value_and_validates_the_same():
    """Sólo cambió el rótulo: el valor enviado y la validación son los de siempre."""
    with translation.override("es"):
        form = _form()(data={"contract_status": ""})
        assert form.is_valid()
        assert form.cleaned_data["contract_status"] == ""
        # Un valor que no es opción sigue rechazándose.
        invalid = _form()(data={"contract_status": "no-such-choice"})
        assert not invalid.is_valid()
        assert "contract_status" in invalid.errors


def test_the_tray_button_says_open_as_an_action_and_not_as_a_state():
    centre = CostCenter.objects.create(code="CC514", name="Faena")
    rule = AlertRule.objects.create(
        name="Seguro por vencer",
        entity_type="aircraft",
        field_to_watch="insurance_expiry",
        days_before_expiry=30,
    )
    aircraft = Aircraft.objects.create(registration="RPA-5140", cost_center=centre)
    Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        message="Seguro por vencer",
    )
    client = login_as("view_alert")
    client.defaults["HTTP_ACCEPT_LANGUAGE"] = "es"

    page = client.get(reverse("work-tray")).content.decode()

    assert ">Abrir</a>" in page
    assert ">Abierta</a>" not in page


def test_the_state_keeps_its_own_translation():
    """«Abierta» sigue siendo el estado (no conformidad abierta, asignación sin fecha de fin)."""
    with translation.override("es"):
        assert gettext("Open") == "Abierta"
        assert pgettext("non-conformity status", "Open") == "Abierta"
        assert pgettext("button to open a record", "Open") == "Abrir"
