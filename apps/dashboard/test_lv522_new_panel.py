"""`LV-522` (AC-28): el panel principal nuevo. Reglas que el diseño nuevo no puede perder.

- Los tramos de cada barra son excluyentes y suman el total.
- Ampliar la ventana a 90 días no altera los contadores de 30 días.
- La línea de 90 días es una tabla con encabezados (su alternativa textual) y cada número es un enlace.
- Los filtros de «Requiere atención» son botones que nacen ocultos: sin JS se ven todas las filas.
- Mantenciones sólo con el permiso de lectura (LV-191).
"""

import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone, translation

from apps.core.testing import login_as
from apps.dashboard.views import bar_segments, build_timeline, limit_attention_rows
from apps.maintenance.models import MaintenanceRecord
from apps.registry.models import Aircraft

TODAY = timezone.localdate()


def _aircraft(reg, days):
    return Aircraft.objects.create(
        registration=reg,
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        insurance_status=Aircraft.INSURANCE_STATUS_ACTIVE,
        insurance_expiry=TODAY + timedelta(days=days),
    )


@pytest.mark.parametrize(
    "total, parts",
    [
        (22, [("ok", 11), ("none", 11)]),
        (19, [("ok", 3), ("warn", 9), ("crit", 4), ("none", 0)]),
        (10, [("ok", 30), ("warn", 5)]),  # cuentas que se solapan: no pasan de 100 %
        (7, [("ok", 0), ("warn", 0), ("crit", 0), ("none", 0)]),
    ],
)
def test_bar_segments_are_exclusive_and_add_up_to_the_total(total, parts):
    segments = bar_segments(total, *parts)

    assert sum(s["n"] for s in segments) == total
    assert all(s["n"] > 0 for s in segments)
    ends = [float(s["x"]) + float(s["w"]) for s in segments]
    assert max(ends) <= 100.0 + 1e-6
    starts = [float(s["x"]) for s in segments]
    assert starts == sorted(starts)


def test_a_bar_without_a_total_draws_nothing():
    assert bar_segments(0, ("ok", 0)) == []


@pytest.mark.django_db
def test_timeline_periods_are_exclusive_and_sum_to_each_row():
    items = [
        {"subject_kind": "aircraft", "date": TODAY + timedelta(days=d)}
        for d in (-3, 0, 30, 31, 60, 61, 90)
    ]

    rows = build_timeline(items, None, TODAY)["rows"]

    insurance = next(r for r in rows if r["key"] == "insurance")
    assert [c["count"] for c in insurance["cells"]] == [1, 2, 2, 2]
    assert insurance["total"] == len(items)
    assert "maintenance" not in {r["key"] for r in rows}


@pytest.mark.django_db
def test_the_90_day_window_does_not_move_the_30_day_counters():
    _aircraft("RPA-N", 20)
    client = login_as("view_aircraft")
    before = client.get(reverse("dashboard")).context
    _aircraft("RPA-F", 70)
    after = client.get(reverse("dashboard"))

    assert after.context["expiring_count"] == before["expiring_count"] == 1
    assert after.context["overdue_count"] == before["overdue_count"] == 0
    assert after.context["expirations_total"] == 1
    far = next(r for r in after.context["timeline"]["rows"] if r["key"] == "insurance")
    assert [c["count"] for c in far["cells"]] == [0, 1, 0, 1]


@pytest.mark.django_db
def test_the_timeline_is_an_accessible_table_with_links():
    _aircraft("RPA-N", 20)

    html = login_as("view_aircraft").get(reverse("dashboard")).content.decode()
    table = html.split('class="pn-tl"')[1].split("</table>")[0]

    assert "<caption" in table
    # Con `table-layout: fixed` el ancho de la columna de nombres lo da la primera fila: sin `col`,
    # las cinco salían iguales y a 390 px «Mantenimiento» se partía en dos.
    assert '<col class="pn-tl-first">' in table
    assert ".pn-tl-first { width:" in _css("dashboard.css")
    assert len(re.findall(r'<th scope="col"', table)) == 4
    assert 'th scope="row"' in table
    link = re.search(
        r'<a class="pn-mark[^"]*" href="([^"]+)" aria-label="([^"]+)"', table
    )
    assert link and link.group(1) == reverse("aircraft-list") and "1" in link.group(2)


@pytest.mark.django_db
def test_the_attention_filters_are_hidden_buttons_and_every_row_is_in_the_html():
    _aircraft("RPA-O", -5)
    _aircraft("RPA-S", 10)

    html = login_as("view_aircraft").get(reverse("dashboard")).content.decode()

    bar = re.search(r"<div[^>]*data-attention-filters[^>]*>", html).group(0)
    assert re.search(r"\bhidden\b", bar)
    assert re.findall(r'<button type="button" class="pn-tab"', html)
    rows = re.findall(r'<a class="pn-row"[^>]*data-group="(\w+)"', html)
    assert rows == ["overdue", "soon"]  # lo vencido va primero
    assert "hidden" not in re.search(r'<a class="pn-row"[^>]*>', html).group(0)


@pytest.mark.django_db
def test_maintenance_enters_the_timeline_only_with_its_read_permission():
    aircraft = _aircraft("RPA-M", 300)
    MaintenanceRecord.objects.create(
        aircraft=aircraft,
        maintenance_type="scheduled",
        scheduled_date=TODAY + timedelta(days=10),
        status="scheduled",
    )

    with_perm = login_as("view_aircraft", "view_maintenancerecord").get(
        reverse("dashboard")
    )
    without = login_as("view_aircraft").get(reverse("dashboard"))

    assert "maintenance" in {r["key"] for r in with_perm.context["timeline"]["rows"]}
    assert "maintenance" not in {r["key"] for r in without.context["timeline"]["rows"]}


@pytest.mark.django_db
def test_every_indicator_bar_adds_up_on_the_page():
    _aircraft("RPA-A", 400)
    _aircraft("RPA-B", 10)

    context = login_as("view_aircraft").get(reverse("dashboard")).context

    for row in context["readiness"]:
        if row["total"]:
            assert sum(s["n"] for s in row["segments"]) == row["total"], row["key"]


def _css(name):
    return (Path(settings.BASE_DIR) / "static" / "css" / name).read_text("utf-8")


def _luminance(color):
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_the_up_to_date_segments_and_later_marks_are_green():
    css = _css("dashboard.css")

    assert ".kpi-seg--ok { fill: var(--id-ok-text); }" in css
    mark = re.search(r"\.pn-mark--ok \{([^}]+)\}", css).group(1)
    assert "border-color: var(--id-ok-text)" in mark
    assert re.search(r"(?<!-)color: var\(--id-ok-text\)", mark)
    # Claro y oscuro, contra la tarjeta (`--ac-surface`): contraste no textual >= 3:1.
    greens = re.findall(r"--id-ok-text: (#[0-9a-f]{6})", _css("identity.css"))[:2]
    for green, surface in zip(greens, ("#ffffff", "#172231"), strict=True):
        assert surface in _css("app.css")
        high, low = sorted((_luminance(green), _luminance(surface)), reverse=True)
        assert (high + 0.05) / (low + 0.05) >= 3, (green, surface)


@pytest.mark.django_db
def test_overdue_reads_vencido_in_attention_without_changing_other_uses():
    _aircraft("RPA-O", -5)

    with translation.override("es"):
        response = login_as("view_aircraft").get(
            reverse("dashboard"), HTTP_ACCEPT_LANGUAGE="es"
        )
        assert translation.gettext("Overdue") == "Atrasada"

    assert response.context["attention_rows"][0]["status"] == "Vencido"
    tabs = {key: label for key, label, _n in response.context["attention_tabs"]}
    assert tabs["overdue"] == "Vencidos"


def _maintenance(aircraft, days, kind="scheduled", status="pending"):
    return MaintenanceRecord.objects.create(
        aircraft=aircraft,
        maintenance_type=kind,
        scheduled_date=None if days is None else TODAY + timedelta(days=days),
        status=status,
    )


@pytest.mark.django_db
def test_dated_maintenance_within_30_days_gets_its_own_rows():
    aircraft = _aircraft("RPA-M", 300)
    overdue = _maintenance(aircraft, -4)
    edge = _maintenance(aircraft, 30)
    _maintenance(aircraft, 31)
    _maintenance(aircraft, None, kind="to_be_defined")
    _maintenance(aircraft, 2, status="completed")

    response = login_as("view_aircraft", "view_maintenancerecord").get(
        reverse("dashboard")
    )

    rows = response.context["attention_rows"]
    own = [r for r in rows if r["key"] == "maintenance"]
    urls = [reverse("maintenance-detail", args=[r.pk]) for r in (overdue, edge)]
    assert [r["url"] for r in own] == urls
    assert [r["group"] for r in own] == ["overdue", "soon"]
    assert all(r["title"].endswith("RPA-M") for r in own)
    assert [r["date"] for r in own] == [overdue.scheduled_date, edge.scheduled_date]
    assert overdue.get_maintenance_type_display() in own[0]["where"]
    assert "maintenance_to_define" in {r["key"] for r in rows}
    assert f'href="{urls[0]}"' in response.content.decode()


@pytest.mark.django_db
def test_maintenance_rows_need_the_read_permission():
    record = _maintenance(_aircraft("RPA-M", 300), -4)

    response = login_as("view_aircraft").get(reverse("dashboard"))

    assert all(r["key"] != "maintenance" for r in response.context["attention_rows"])
    html = response.content.decode()
    assert "RPA-M" not in html
    assert reverse("maintenance-detail", args=[record.pk]) not in html


def test_the_row_limit_does_not_cut_maintenance():
    rows = [{"key": "expiry", "n": n} for n in range(13)]
    rows.append({"key": "maintenance", "n": 13})

    shown = limit_attention_rows(rows)

    assert [row["n"] for row in shown] == [*range(12), 13]


@pytest.mark.django_db
def test_expiries_that_do_not_fit_are_counted():
    for n in range(14):
        _aircraft(f"RPA-{n:02}", -20)

    response = login_as("view_aircraft").get(reverse("dashboard"))

    assert len(response.context["attention_rows"]) == 10
    assert response.context["attention_rows_hidden"] == 4
    assert 'class="pn-more"' in response.content.decode()
