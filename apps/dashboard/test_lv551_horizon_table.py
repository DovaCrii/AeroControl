"""LV-551: «Próximos 90 días» con pie de totales, vencidos destacados sólo si los hay e icono por fila."""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.core.test_lv367_visual_base import _contrast, _resolve, _theme_tokens
from apps.core.testing import login_as
from apps.dashboard.views import build_timeline
from apps.registry.models import Aircraft

TODAY = timezone.localdate()


def _aircraft(reg, days):
    Aircraft.objects.create(
        registration=reg,
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        insurance_status=Aircraft.INSURANCE_STATUS_ACTIVE,
        insurance_expiry=TODAY + timedelta(days=days),
    )


def _panel(client):
    html = client.get(reverse("dashboard")).content.decode()
    return html.split('id="panel-horizon"')[1].split("</section>")[0]


def _css():
    path = Path(settings.BASE_DIR) / "static" / "css" / "dashboard.css"
    return path.read_text("utf-8")


def test_totals_add_up_each_period_across_the_rows():
    items = [
        {"subject_kind": kind, "date": TODAY + timedelta(days=d)}
        for kind, d in (
            ("aircraft", -3),
            ("permit", -1),
            ("person", 10),
            ("document", 70),
        )
    ]

    timeline = build_timeline(items, None, TODAY)

    assert [c["count"] for c in timeline["totals"]] == [2, 1, 0, 1]
    assert timeline["has_overdue"] is True
    assert build_timeline(items[2:], None, TODAY)["has_overdue"] is False


@pytest.mark.django_db
def test_the_footer_shows_the_totals_and_the_late_class_needs_something_overdue():
    _aircraft("RPA-N", 20)

    client = login_as("view_aircraft")
    calm = _panel(client)

    assert "pn-tl--late" not in calm
    foot = calm.split("<tfoot>")[1].split("</tfoot>")[0]
    assert 'scope="row"' in foot and "Total" in foot
    assert re.findall(r">(\d+)</td>", foot) == ["0", "1", "0", "0"]

    _aircraft("RPA-O", -5)
    late = _panel(client)

    assert 'class="pn-tl pn-tl--late"' in late
    # Los enlaces y su nombre accesible siguen igual.
    assert re.search(
        r'<a class="pn-mark pn-mark--critical" href="[^"]+" aria-label=', late
    )


@pytest.mark.django_db
def test_every_row_has_its_decorative_icon():
    _aircraft("RPA-N", 20)

    client = login_as("view_aircraft", "view_maintenancerecord")
    body = _panel(client).split("<tbody>")[1].split("</tbody>")[0]

    assert re.findall(
        r'pn-tl-ico" aria-hidden="true"><use href="[^"#]+#([\w-]+)"', body
    ) == [
        "icon-compliance-report",
        "icon-permission-list",
        "icon-operator-list",
        "icon-document-list",
        "icon-maintenance-list",
    ]


def test_the_sheet_drops_the_old_rules_and_hides_the_icons_on_a_phone():
    css = _css()

    assert ".pn-tl td::before" not in css
    assert "border-left: 2px solid var(--ac-primary)" not in css
    # LV-659: sin fondo en la columna de vencidos; el rojo queda en las cifras.
    assert not re.search(r"pn-tl-[cp]--overdue[^{}]*\{[^}]*background", css)
    assert (
        ".pn-tl--late tfoot .pn-tl-c--overdue { color: var(--sev-critical-text); }"
        in css
    )
    assert ".pn-tl-ico { display: none; }" in css.split("@media (max-width: 600px)")[1]


@pytest.mark.parametrize("theme", ["light"])
def test_the_filled_pill_and_the_tinted_column_read(theme):
    tokens = _theme_tokens(theme)

    def ratio(ink, back):
        return _contrast(_resolve(tokens[ink], tokens), _resolve(tokens[back], tokens))

    assert ratio("--ac-surface", "--sev-critical-text") >= 4.5
    assert ratio("--ac-text", "--sev-critical-bg") >= 4.5
    assert ratio("--ac-text-secondary", "--sev-critical-bg") >= 4.5
    assert ratio("--ac-text-muted", "--sev-critical-bg") >= 3
