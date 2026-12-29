"""LV-570 a LV-581: hallazgos 2 a 13 de la auditoría en navegador."""

import re
import shutil
import subprocess  # nosec B404 - se ejecuta node local con argumentos fijos del propio test
from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.contenttypes.models import ContentType
from django.urls import reverse
from django.utils import timezone, translation

from apps.compliance.models import Alert, AlertRule
from apps.core.templatetags.aero_tags import fields_detail
from apps.core.testing import login_as
from apps.core.views import UnifiedCalendarEventsView, contrast_ratio, readable_text
from apps.operations.forms import FlightRequestWorkItemForm
from apps.registry.models import Aircraft, CostCenter

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node no está instalado")


def _read(relative):
    return (ROOT / relative).read_text(encoding="utf-8")


def _node(harness, script):
    return subprocess.run(  # nosec B603 - node local, argumentos fijos del propio test
        [NODE, "-e", harness, str(ROOT / script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=True,
    ).stdout.strip()


# ── LV-570: «Atrás» ─────────────────────────────────────────────────────────

_APP_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
// Un objeto que responde a cualquier propiedad o llamada: `app.js` toca mucho DOM.
const any = () => new Proxy(function () {}, {
  get: (t, k) => (k === Symbol.toPrimitive ? () => '' : k === 'length' ? 0 : any()),
  apply: () => any(), construct: () => any(), set: () => true,
});
const swaps = [];
const document = new Proxy({}, { get: (t, k) => (k === 'body'
  ? { addEventListener: (type, fn) => { if (type === 'htmx:afterSwap') swaps.push(fn); },
      classList: any(), dataset: {}, appendChild() {} }
  : any()) });
const htmx = { config: { historyCacheSize: 10, refreshOnHistoryMiss: false } };
const window = new Proxy({ htmx, addEventListener() {} },
  { get: (t, k) => (k in t ? t[k] : any()) });
vm.runInNewContext(src, { document, window, localStorage: any(), sessionStorage: any(),
  bootstrap: any(), ResizeObserver: any(), CustomEvent: any(), URL, URLSearchParams });
swaps.forEach((fn) => fn({ detail: {} }));
console.log(htmx.config.historyCacheSize, htmx.config.refreshOnHistoryMiss, swaps.length > 0);
"""


@needs_node
def test_back_reloads_the_page_instead_of_restoring_a_scripted_body():
    assert _node(_APP_HARNESS, "static/js/app.js") == "0 true true"


# ── LV-571 y LV-580: acciones que se abren en el cuadro o como página ──────


@pytest.fixture
def alert(db):
    rule = AlertRule.objects.create(
        name="Seguro por vencer",
        entity_type="aircraft",
        field_to_watch="insurance_expiry",
        days_before_expiry=30,
    )
    centre = CostCenter.objects.create(code="CC900", name="Uno")
    aircraft = Aircraft.objects.create(registration="RPA-1", cost_center=centre)
    return Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        message="x",
    )


def test_assigning_from_the_dialog_closes_it_instead_of_redirecting(alert):
    client = login_as("change_alert", "view_alert")

    response = client.post(
        reverse("alert-assign", args=[alert.pk]),
        {"assigned_to": ""},
        HTTP_HX_REQUEST="true",
        HTTP_REFERER="http://testserver" + reverse("alert-list"),
    )

    assert response.status_code == 204
    assert response["HX-Trigger"] == "modal-form-success"


@pytest.mark.parametrize("name", ["alert-assign", "alert-resolve"])
def test_opened_on_its_own_the_action_is_a_whole_page(alert, name):
    client = login_as("change_alert", "view_alert")
    url = reverse(name, args=[alert.pk])

    full = client.get(url).content.decode()
    fragment = client.get(url, HTTP_HX_REQUEST="true").content.decode()

    assert 'id="sidebar"' in full and 'class="form-shell' in full
    assert 'id="sidebar"' not in fragment


def test_after_saving_on_the_full_page_it_goes_to_the_list(alert):
    client = login_as("change_alert", "view_alert")
    url = reverse("alert-assign", args=[alert.pk])

    response = client.post(
        url, {"assigned_to": ""}, HTTP_REFERER="http://testserver" + url
    )

    assert (response.status_code, response["Location"]) == (302, reverse("alert-list"))


def test_correcting_a_permit_status_opened_on_its_own_is_a_whole_page(admin_client):
    from apps.operations.models import FlightPermission

    today = timezone.localdate()
    permission = FlightPermission.objects.create(
        cost_center=CostCenter.objects.create(code="CC901", name="Dos"),
        status=FlightPermission.STATUS_EXPIRED,
        valid_from=today - timedelta(days=30),
        valid_until=today - timedelta(days=2),
        purpose="x",
    )

    response = admin_client.get(
        reverse("permission-correct-status", args=[permission.pk])
    )

    assert 'id="sidebar"' in response.content.decode()


# ── LV-573 y LV-579: la tabla de trabajo ────────────────────────────────────

_WORKTABLE_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
const mark = { textContent: '⇵' };
const th = { textContent: 'Plate⇵', querySelector: () => mark };
const attrs = {};
const cell = { colSpan: 1, querySelector: () => null,
  setAttribute: (k, v) => { attrs[k] = v; } };
const master = { checked: true };
const body = { querySelector: () => ({}), querySelectorAll: () => [], addEventListener() {} };
const table = { dataset: {},
  querySelector: (s) => ({ tbody: body, 'thead tr': { querySelector: () => master },
    'thead .bulk-cell': master }[s] || null),
  querySelectorAll: (s) => ({ 'thead th': [th], 'tbody tr': [{ children: [cell] }] }[s] || []) };
const document = { querySelectorAll: () => [table], querySelector: () => null,
  getElementById: () => null, body: { addEventListener() {} } };
vm.runInNewContext(src, { document });
console.log(attrs['data-label'] + '|' + master.checked);
"""


@needs_node
def test_labels_leave_out_the_sort_arrow_and_select_all_follows_the_rows():
    assert _node(_WORKTABLE_HARNESS, "static/js/worktable.js") == "Plate|false"


# ── LV-572, LV-574, LV-576, LV-577 y LV-578: estilos ───────────────────────


def test_the_attention_card_stacks_until_its_columns_leave_room_for_the_name():
    css = _read("static/css/dashboard.css")

    width = re.search(r"@container attention \(max-width: ([\d.]+)rem\)", css).group(1)
    # A 1366 la tarjeta mide 671 px y a 1440, 745 px: las dos van apiladas.
    assert float(width) * 16 > 745


def test_the_monthly_close_actions_wrap_on_a_phone():
    # LV-657: el corte subió a 1679.98 px, que incluye el teléfono.
    block = _read("static/css/app.css").split("@media (max-width: 1679.98px) {", 1)[1]
    assert ".monthly-close .close-actions form { flex-wrap: wrap; }" in block[:600]


def test_the_bars_that_overflowed_a_phone_wrap_or_scroll():
    assert ".worktable-toolbar-actions { display: flex; flex-wrap: wrap;" in _read(
        "static/css/app.css"
    )
    assert ".fc .fc-header-toolbar { flex-wrap: wrap;" in _read(
        "static/css/calendar.css"
    )
    assert ":has(> .rpt-brief-sheet) { overflow-x: auto; }" in _read(
        "static/css/report-brief.css"
    )
    assert "max-width: 100%" in _read("static/css/work-table.css")
    assert 'class="text-muted text-break"' in _read(
        "templates/registry/costcenter_import.html"
    )


def test_every_calendar_colour_has_readable_ink():
    for name, color in UnifiedCalendarEventsView.EVENT_COLORS.items():
        assert contrast_ratio(readable_text(color), color) >= 4.5, name


def test_the_calendar_events_carry_their_ink(admin_client):
    from apps.operations.models import FlightPermission

    today = timezone.localdate()
    FlightPermission.objects.create(
        cost_center=CostCenter.objects.create(code="CC902", name="Tres"),
        status=FlightPermission.STATUS_EXPIRED,
        valid_from=today,
        valid_until=today,
        purpose="x",
    )

    events = admin_client.get(
        reverse("calendar-events"), {"types": "permission"}
    ).json()

    assert [event["textColor"] for event in events] == ["#0b1220"]


def test_the_calendar_draws_its_icons_without_a_data_font(admin_client):
    html = admin_client.get(reverse("calendar")).content.decode()
    css = _read("static/css/calendar.css")

    assert "css/calendar.css" in html
    assert "font-family: system-ui, sans-serif !important" in css
    assert 'fc-icon-chevron-left::before { content: "\\2039"; }' in css


# ── LV-575 y LV-581: formularios y textos ──────────────────────────────────


@pytest.mark.django_db
def test_the_work_item_selects_are_styled():
    form = FlightRequestWorkItemForm()

    for name in ("work_area", "objective"):
        assert "form-select" in str(form[name])


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("label-list", "Etiquetas"),
        ("board-list", "Tableros"),
        ("board-create", "Nuevo tablero"),
        ("label-create", "Nueva etiqueta"),
        ("task-create", "Nueva tarea"),
        ("stage-create", "Nueva etapa"),
    ],
)
def test_the_workboard_titles_are_in_spanish(admin_client, name, title):
    response = admin_client.get(reverse(name), HTTP_ACCEPT_LANGUAGE="es")

    assert str(response.context["title"]) == title


def test_the_calendar_hands_its_missing_texts_to_the_script(admin_client):
    html = admin_client.get(
        reverse("calendar"), HTTP_ACCEPT_LANGUAGE="es"
    ).content.decode()

    assert 'data-text-more="+{n} más"' in html
    assert "moreLinkContent" in _read("static/js/calendar.js")


def test_the_legacy_purpose_label_is_translated(db):
    from apps.operations.models import FlightPermission

    permission = FlightPermission.objects.create(
        cost_center=CostCenter.objects.create(code="CC903", name="Cuatro"),
        status=FlightPermission.STATUS_EXPIRED,
        valid_from=timezone.localdate(),
        valid_until=timezone.localdate(),
        purpose="x",
    )

    with translation.override("es"):
        labels = {f["name"]: f["label"] for f in fields_detail(permission)}

    assert labels["purpose_legacy"] == "Propósito (texto anterior)"


def test_replacing_a_document_titles_the_page_in_spanish():
    with translation.override("es"):
        assert translation.gettext("Replace %(title)s") == "Reemplazar %(title)s"
    assert 'title=_("Replace %(title)s")' in _read("apps/compliance/views.py")
