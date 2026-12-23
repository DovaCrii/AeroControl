"""`LV-532`: el panel en dos columnas sin huecos y «Entorno hoy» con una sola escala.

«Requiere atención» y «Próximos 90 días» eran elementos sueltos de la rejilla: el alto de «Entorno hoy»
(que llega por htmx) abría un hueco entre ambos. Ahora van en `.pn-main`. El alto no se puede medir
desde un test; la estructura, las reglas de la hoja y la unidad traducida, sí.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation

from apps.core.testing import login_as
from apps.registry.models import Aircraft, CostCenter

CSS = (Path(settings.BASE_DIR) / "static" / "css" / "dashboard.css").read_text("utf-8")
ENV_RULES = [
    (selector.strip(), body)
    for selector, body in re.findall(
        r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    )
    if ".pn-env" in selector
]


def _declared(part, prop):
    """Lo que la hoja del panel declara para `.pn-env … part` (la última declaración gana)."""
    values = [
        found[-1].strip()
        for selector, body in ENV_RULES
        if any(s.strip().endswith(part) for s in selector.split(","))
        and (found := re.findall(rf"(?<![\w-]){prop}\s*:\s*([^;]+);", body))
    ]
    return values[-1] if values else None


def _main_column(html):
    """El trozo entre la apertura de `.pn-main` y el `aside` (o el fin del panel si no hay aside)."""
    return html.split('<div class="pn-main">')[1].split('<aside class="pn-env"')[0]


@pytest.mark.django_db
def test_attention_and_the_next_90_days_share_the_main_column(settings):
    settings.ENVIRONMENT_ENABLED = True
    centre = CostCenter.objects.create(code="CC-532", name="Faena ficticia")
    Aircraft.objects.create(
        registration="RPA-532",
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        cost_center=centre,
    )
    client = login_as("view_aircraft", "view_costcenter", "view_userweatherlocation")

    html = client.get(reverse("dashboard")).content.decode()

    column = _main_column(html)
    assert column.index('id="panel-attention"') < column.index('id="panel-horizon"')
    assert column.count("<section") == column.count("</section>")
    assert column.count("<div") + 1 == column.count("</div>")  # cierra .pn-main
    assert html.index('id="panel-horizon"') < html.index('class="pn-env"')
    assert html.index("readiness-strip") < html.index('class="pn-main"')


@pytest.mark.django_db
def test_the_setup_notice_stays_between_both_in_the_main_column():
    centre = CostCenter.objects.create(code="CC-532", name="Faena ficticia")
    Aircraft.objects.create(
        registration="RPA-532",
        type="Multirotor",
        model="M4E",
        manufacturer="DJI",
        cost_center=centre,
    )
    client = login_as("view_aircraft", "add_documenttype")

    column = _main_column(client.get(reverse("dashboard")).content.decode())

    assert (
        column.index('id="panel-attention"')
        < column.index("compliance-strip")
        < column.index('id="panel-horizon"')
    )


@pytest.mark.django_db
def test_the_onboarding_has_no_main_column():
    html = login_as("view_aircraft").get(reverse("dashboard")).content.decode()

    assert "onboarding-card" in html
    assert "pn-main" not in html


def test_the_grid_places_the_column_and_not_the_attention_card():
    desktop = CSS.split("@media (min-width: 1101px) {")[1].split("\n}")[0]

    assert (
        ".pn-2:not(.pn-2--solo) > .pn-main { grid-column: 1; grid-row: 2 / span 2; }"
        in desktop
    )
    assert "#panel-attention {" not in desktop
    assert re.search(r"^\.pn-main \{[^}]*align-content: start", CSS, re.M)


@pytest.mark.parametrize(
    "part",
    [
        ".env-title",
        ".env-cell-title",
        ".env-cell-big",
        ".env-cell-temp",
        ".env-lvl",
        ".env-cell-line b",
        ".env-referential strong",
    ],
)
def test_what_the_shared_sheet_sets_bold_is_at_most_600_in_the_panel(part):
    assert _declared(part, "font-weight") == "600"


def test_no_environment_rule_in_the_panel_goes_above_600():
    weights = [
        int(w)
        for _selector, body in ENV_RULES
        for w in re.findall(r"font-weight\s*:\s*(\d+)", body)
    ]

    assert weights and max(weights) <= 600


def test_the_environment_links_are_only_underlined_on_hover_and_focus():
    assert _declared(".env-strip-link", "text-decoration") == "none"
    underlined = [
        selector
        for selector, body in ENV_RULES
        if re.search(r"text-decoration\s*:\s*underline", body)
    ]
    assert underlined
    for selector in underlined:
        assert all(
            ":hover" in s or ":focus-visible" in s for s in selector.split(",")
        ), selector


@pytest.mark.parametrize("count, unit", [(1, "zona cercana"), (2, "zonas cercanas")])
def test_the_airspace_number_carries_a_translated_unit(count, unit):
    airspace = {
        "line": {"level": "info", "text": "frase"},
        "fact": {"state": "ok", "sites": 1, "count": count, "pairs": []},
        "url": "/x/",
    }

    with translation.override("es"):
        html = render_to_string("environment/_strip.html", {"airspace": airspace})

    figure = html.split('<p class="env-cell-fig" aria-hidden="true">')[1]
    figure = figure.split("</p>")[0]
    assert f'<b class="env-cell-big">{count}</b>' in figure
    assert f'<span class="env-cell-unit">{unit}</span>' in figure
