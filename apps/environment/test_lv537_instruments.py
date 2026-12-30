"""LV-537 (renovado por LV-661): los dibujos de «Entorno hoy» y sus chapas.

Se fija: la franja usa el MISMO viento que la tarjeta completa; la geometría de los carriles de 24 h;
que sin dirección no se diga ninguna; que la franja no gane consultas; que la hoja quede bajo su techo,
sólo use tokens, no anime nada y no imprima los dibujos; y el contraste, calculado.
"""

# ruff: noqa: F811  (los fixtures se importan de otros módulos y se usan como argumentos)
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
from django.template.loader import render_to_string
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import translation

from apps.core.test_lv367_visual_base import _contrast, _resolve, _theme_tokens
from apps.core.testing import login_as
from apps.environment.templatetags import gnss_charts
from apps.environment.test_lv358_airspace_cell import (  # noqa: F401  (fixtures)
    AIR,
    PERMITS,
    SANTIAGO_SITE,
    WEATHER,
    site,
    snapshot,
    tenants,
)
from apps.environment.test_lv358_strip import (  # noqa: F401  (fixtures compartidos)
    STRIP,
    VIEW,
    calls,
    english,
    forecast,
    no_network,
    on,
    _city,
    _get,
    _strip,
)
from apps.weather import panel as panel_module

# Medido con `CaptureQueriesContext` ANTES de LV-537 (proceso caliente, las tres tarjetas, una faena con
# zonas cercanas): los instrumentos salen de lo que la franja ya calculaba.
QUERIES_WITH_EVERY_CARD = 13

CSS_PATH = Path(settings.BASE_DIR) / "static" / "css" / "environment.css"
SHEET_HREF = "css/environment.css"


def _css():
    return CSS_PATH.read_text(encoding="utf-8")


def _everything(snapshot, tenants):
    site(tenants[0], "CC-A", SANTIAGO_SITE)
    client = login_as(WEATHER, AIR, PERMITS, member_of=tenants[0])
    _city(client)
    return client


def _svg(content, css_class, uid):
    match = re.search(
        rf'<svg class="{css_class}"[^>]*aria-labelledby="{uid}-t.*?</svg>',
        content,
        re.S,
    )
    assert match, uid
    return match.group(0)


def test_the_anemometer_reads_the_same_wind_as_the_full_card(forecast, on):
    location = type("L", (), {"label": "Santiago"})()
    card = panel_module.build_card(location, forecast, [])
    now = panel_module.current_conditions(forecast)
    assert (now["wind"], now["gust"], now["wind_dir"]) == (
        card["wind"],
        card["gust"],
        card["wind_dir"],
    )
    assert (now["wind"], now["gust"], now["wind_dir"]) == (11, 22, 225)


def _lane_day(direction=None, **over):
    """Un día mínimo para dibujar un carril suelto."""
    slot = {"temp": 14, "wind": 12, "gust": None}
    day = {
        "slots": [dict(slot) for _ in range(24)],
        "temp_high": 14,
        "temp_low": 14,
        "wind_high": 12,
        "gust_high": None,
        "wind_dir": direction,
        "alerts": [],
        "night": [(0.25, 0.75)],
        "window": [(0.0, 0.25)],
        "window_label": "21:00–03:00",
        "gnss": True,
    }
    day.update(over)
    return day


def _desc(svg):
    return re.search(r"<desc[^>]*>(.*?)</desc>", svg).group(1)


class TestGeometry:
    def test_the_wind_lane_says_where_the_wind_comes_from(self):
        svg = gnss_charts.render_lane(_lane_day(90), "wind", "w")
        assert 'role="img"' in svg and "style=" not in svg
        assert "maximum 12 km/h" in svg and "The wind comes from the east." in svg

    @pytest.mark.parametrize(
        "degrees, point",
        [
            (0, "north"),
            (22, "north"),
            (23, "northeast"),
            (90, "east"),
            (135, "southeast"),
            (180, "south"),
            (225, "southwest"),
            (270, "west"),
            (315, "northwest"),
            (338, "north"),
            (360, "north"),
        ],
    )
    def test_the_description_says_where_the_wind_comes_from(self, degrees, point):
        svg = gnss_charts.render_lane(_lane_day(degrees), "wind", "w")
        assert f"The wind comes from the {point}." in _desc(svg)
        # Sólo para quien no ve el dibujo: ningún texto visible nuevo.
        assert "wind comes" not in re.sub(r"<desc[^>]*>.*?</desc>", "", svg)

    def test_the_wind_origin_is_translated(self):
        with translation.override("es"):
            svg = gnss_charts.render_lane(_lane_day(225), "wind", "w")
        assert "El viento viene del suroeste." in svg

    def test_without_a_direction_none_is_claimed(self):
        svg = gnss_charts.render_lane(_lane_day(None), "wind", "w")
        assert _desc(svg) == "No wind direction." and "ev-gust" not in svg

    def test_every_lane_shares_the_axis_and_starts_its_cursor_on_now(self):
        day = _lane_day()
        for kind in ("temp", "wind", "alerts", "sky"):
            svg = gnss_charts.render_lane(day, kind, kind)
            assert f'viewBox="0 0 240 {gnss_charts.LANE_HEIGHTS[kind]}"' in svg
            assert 'data-env-cursor d="M5 0V' in svg and "style=" not in svg
        sky = gnss_charts.render_lane(day, "sky", "s")
        # La noche a todo el alto y, dentro, la ventana.
        assert 'class="ev-night" x="60" y="0.5" width="120" height="13"' in sky
        assert 'class="ev-window" x="0" y="3.5" width="60" height="7"' in sky
        assert "21:00–03:00" in sky

    def test_one_entry_per_named_zone_with_its_distance(self):
        fact = {
            "state": "ok",
            "sites": 1,
            "count": 4,
            "more": 2,
            "pairs": [
                {"name": "Z1", "distance_km": 0.0, "permit_site": "CC-1"},
                {"name": "Z2", "distance_km": 5.0, "permit_site": "CC-1"},
            ],
        }
        airspace = {"line": {"level": "info", "text": "x"}, "fact": fact, "url": "/x/"}
        html = render_to_string("environment/_strip.html", {"airspace": airspace})
        assert html.count("env-air-zone") == 2
        assert "touches the permit area" in html and "5.0 km from" in html
        assert "and 2 more zones" in html


@pytest.mark.django_db
class TestTheStrip:
    def test_every_source_has_its_part(self, on, snapshot, tenants):
        content = _strip(_everything(snapshot, tenants))
        for key in ("weather", "gnss", "airspace"):
            assert f"env-cell--{key}" in content, key
        for kind in ("temp", "wind", "sky"):
            _svg(content, f"ev-svg ev-svg--{kind}", f"env-gx-{kind}")
        assert "11 km/h · gusts 22" in content
        assert content.count("env-air-zone") > 0

    def test_the_instruments_add_no_query(self, on, snapshot, tenants):
        client = _everything(snapshot, tenants)
        _strip(client)  # calienta cachés de proceso
        with CaptureQueriesContext(connection) as ctx:
            content = _strip(client)
        assert "env-gx-temp" in content and "env-air-zone" in content
        assert len(ctx) <= QUERIES_WITH_EVERY_CARD

    def test_the_sheet_loads_in_the_panel_and_in_the_section_only(self, on):
        client = login_as(VIEW)
        _city(client)
        for name in ("dashboard", "environment-gnss", "environment-weather"):
            assert SHEET_HREF in _get(client, reverse(name)).content.decode(), name
        other = _get(client, reverse("weather-location")).content.decode()
        assert SHEET_HREF not in other
        assert SHEET_HREF not in _get(login_as(), reverse("dashboard")).content.decode()

    def test_the_tabs_carry_their_badge(self, on):
        client = login_as(VIEW, AIR)
        page = _get(client, reverse("environment-gnss")).content.decode()
        nav = page.split('class="env-tabs"')[1].split("</nav>")[0]
        for icon in ("icon-weather", "icon-satellite", "icon-zone"):
            assert f"#{icon}" in nav
        air = _get(client, reverse("airspace-map")).content.decode()
        below_tabs = air.split('class="env-tabs"')[1].split("</nav>", 1)[1]
        assert "env-badge--airspace" in below_tabs


class TestTheStylesheet:
    def test_it_stays_under_its_own_ceiling(self):
        assert len(_css().encode("utf-8")) < 4 * 1024

    def test_only_tokens_for_colour_and_no_level_or_section_colour(self):
        css = _css()
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(|hsl\(", css)
        # Los colores de nivel sólo van en los bloques de avisos y de ventana.
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
            if "--sev-" in body or "--id-env-" in body:
                assert re.search(r"\.ev-(alert|window)", selector), selector
        assert re.search(r"\.ev-grid \{ stroke: var\(--ac-border\)", css)
        assert re.search(r"\.ev-cursor \{ stroke: var\(--ac-text\)", css)
        assert re.search(r"\.ev-bar \{ fill: var\(--id-edge\)", css)

    def test_nothing_moves_and_nothing_fades(self):
        css = _css()
        assert not re.search(r"animation|transition|@keyframes|gradient|shadow", css)

    def test_printing_hides_the_drawings_and_controls(self):
        printed = _css().split("@media print")[1]
        for part in (".env-badge", ".ev-chart", ".ev-range", ".ev-table"):
            assert part in printed, part

    @pytest.mark.parametrize("theme", ["light"])
    def test_the_drawings_reach_3_to_1_on_their_surfaces(self, theme):
        tokens = _theme_tokens(theme)
        for surface in ("--id-tile", "--ac-surface"):
            back = _resolve(tokens[surface], tokens)
            for name in ("--ac-text-secondary", "--id-edge", "--ac-text"):
                ratio = _contrast(_resolve(tokens[name], tokens), back)
                assert ratio >= 3, (theme, name, surface, ratio)


class TestSourceHues:
    """LV-550: un matiz por fuente. El nivel (filete y chip) sigue mandando aparte."""

    @pytest.mark.parametrize("theme", ["light"])
    @pytest.mark.parametrize("source", ["wx", "gnss", "air"])
    def test_the_ink_and_the_borders_read_on_its_tint(self, theme, source):
        tokens = _theme_tokens(theme)
        ink = _resolve(tokens[f"--id-inst-{source}"], tokens)
        tint = _resolve(tokens[f"--id-inst-{source}-bg"], tokens)
        surface = _resolve(tokens["--ac-surface"], tokens)
        for back in (tint, surface):
            assert _contrast(ink, back) >= 4.5, (theme, source, back)
        for name in ("--ac-text", "--ac-text-secondary"):
            assert _contrast(_resolve(tokens[name], tokens), tint) >= 4.5, name
        assert _contrast(_resolve(tokens["--id-edge"], tokens), tint) >= 3
        # Los filetes de nivel (`--id-env-*-fg`) sobre el fondo teñido.
        strong = "#9a3412"
        for rail in ("var(--sev-advisory-text)", "var(--sev-warning-text)", strong):
            assert _contrast(_resolve(rail, tokens), tint) >= 3, (theme, source, rail)

    def test_each_source_takes_its_hue_on_screen_only(self):
        css = _css()
        screen = css.split("@media screen {")[1].split("@media ")[0]
        for key, source in (("weather", "wx"), ("gnss", "gnss"), ("airspace", "air")):
            assert (
                f".env-badge--{key} {{ --env-ink: var(--id-inst-{source}); }}"
            ) in screen
        # LV-661: una sola superficie; ya no hay tarjetas teñidas ni se toca el borde de nivel.
        assert ".env-cell" not in css and "border-left" not in css
        assert "--env-" not in css.split("@media print")[1]
