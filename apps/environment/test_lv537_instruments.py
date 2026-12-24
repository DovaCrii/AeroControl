"""LV-537: estilo «Instrumento» de las tarjetas Clima, Centelleo GNSS y Espacio aéreo.

Se fija: el anemómetro usa el MISMO viento que la tarjeta completa; la geometría de los tres dibujos; sin
dirección no hay flecha; la chapa y el instrumento en la franja y las pestañas; que la franja no gane
consultas; que la hoja nueva quede bajo su techo, sólo use tokens, anime sólo sin «reducir movimiento» y
no cambie lo impreso; y el contraste, calculado.
"""

# ruff: noqa: F811  (los fixtures se importan de otros módulos y se usan como argumentos)
import math
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.db import connection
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


class TestGeometry:
    def test_the_arrow_comes_from_the_wind_direction(self):
        svg = gnss_charts.render_anemometer(
            {"wind": 12, "gust": 25, "wind_dir": 90}, "w"
        )
        assert 'transform="rotate(90 28 28)"' in svg
        assert 'role="img"' in svg and "style=" not in svg
        assert "Wind 12 km/h. Gusts 25 km/h." in svg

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
        svg = gnss_charts.render_anemometer(
            {"wind": 12, "gust": None, "wind_dir": degrees}, "w"
        )
        desc = re.search(r"<desc[^>]*>(.*?)</desc>", svg).group(1)
        assert f"The wind comes from the {point}." in desc
        # Sólo para quien no ve el dibujo: ningún texto visible nuevo.
        assert "wind comes" not in re.sub(r"<desc[^>]*>.*?</desc>", "", svg)

    def test_the_wind_origin_is_translated(self):
        with translation.override("es"):
            svg = gnss_charts.render_anemometer(
                {"wind": 12, "gust": None, "wind_dir": 225}, "w"
            )
        assert "El viento viene del suroeste." in svg

    def test_without_a_direction_there_is_no_arrow(self):
        svg = gnss_charts.render_anemometer(
            {"wind": 12, "gust": None, "wind_dir": None}, "w"
        )
        assert "env-arrow" not in svg and "rotate(" not in svg
        assert "No wind direction." in svg and "Gusts" not in svg

    def test_the_needle_points_at_now_with_noon_at_the_top(self):
        day = {
            "now": 0.25,  # las 18:00 de un tramo 12:00 a 12:00
            "now_label": "18:00",
            "night": [(0.3, 0.7)],
            "night_label": "19:00 - 06:00",
            "window": [(0.375, 0.625)],
            "window_label": "21:00 - 03:00",
            "peak": [],
            "peak_label": "00:00",
        }
        svg = gnss_charts.render_clock(day, "c")
        assert '<g class="env-needle"><line x1="28" y1="28" x2="51" y2="28"/>' in svg
        assert svg.count('class="id-gx-night"') == 1
        assert 'class="id-gx-win"' in svg and 'fill="url(#c-h)"' in svg
        # El arco de la ventana empieza donde dice su fracción (radio 21).
        x = 28 + 21 * math.sin(2 * math.pi * 0.375)
        y = 28 - 21 * math.cos(2 * math.pi * 0.375)
        assert f"M{gnss_charts._n(x)} {gnss_charts._n(y)}A21" in svg
        assert "21:00 - 03:00" in svg and "18:00" in svg and "style=" not in svg

    def test_one_diamond_per_zone_at_its_distance(self):
        fact = {
            "km": 10,
            "more": 2,
            "pairs": [{"distance_km": 0.0}, {"distance_km": 5.0}],
        }
        svg = gnss_charts.render_ruler(fact, "r")
        assert re.findall(r'env-mark--\d" d="M([\d.]+) 1', svg) == ["6", "60"]
        assert ">10 km</text>" in svg and "style=" not in svg
        # Los rombos terminan antes de donde empiezan las cifras (línea base 19, letra de 12 px).
        assert max(float(y) for y in re.findall(r"L[\d.]+ (\d+)L[\d.]+ \d+Z", svg)) <= 9
        assert "2 zones within 10 km, at 0.0; 5.0 km." in svg
        assert "2 more zones are not drawn." in svg


@pytest.mark.django_db
class TestTheStrip:
    def test_every_card_has_its_badge_and_instrument(self, on, snapshot, tenants):
        content = _strip(_everything(snapshot, tenants))
        for key, icon, uid, css in (
            ("weather", "icon-weather", "env-gx-wind", "env-dial"),
            ("gnss", "icon-satellite", "env-gx-clock", "env-dial"),
            ("airspace", "icon-zone", "env-gx-ruler", "env-ruler"),
        ):
            assert re.search(rf'env-badge--{key}"[^>]*>.*?#{icon}"', content), key
            _svg(content, css, uid)
        assert "11 km/h · gusts 22" in content
        assert content.count('class="env-mark ') == content.count("env-air-zone") > 0

    def test_the_instruments_add_no_query(self, on, snapshot, tenants):
        client = _everything(snapshot, tenants)
        _strip(client)  # calienta cachés de proceso
        with CaptureQueriesContext(connection) as ctx:
            content = _strip(client)
        assert "env-gx-ruler" in content and "env-gx-clock" in content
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
        assert "--sev-" not in css and "--id-env-" not in css
        assert re.search(r"\.env-ring \{[^}]*stroke: var\(--id-edge\)", css)
        assert re.search(
            r"\.env-needle line \{[^}]*stroke: var\(--env-ink, var\(--ac-text\)\)", css
        )
        assert re.search(
            r"\.env-arrow \{ stroke: var\(--env-ink, var\(--ac-text-secondary\)\)", css
        )

    def test_it_only_moves_without_reduced_motion(self):
        css = _css()
        motion = css.split("@media (prefers-reduced-motion: no-preference)")[1]
        inside = motion.split("@keyframes")[0]
        assert css.count("animation:") == inside.count("animation:") == 2
        assert "400ms" in inside and "rotate(-30deg)" in css

    def test_printing_hides_what_is_new(self):
        printed = _css().split("@media print")[1]
        assert ".env-badge" in printed and ".env-inst svg" in printed
        # El ocultado va DESPUÉS de `.env-inst { display: block }`: si no, este lo anula.
        hide = printed.index(".env-inst--wind, .env-inst--ruler { display: none; }")
        assert printed.index(".env-inst { display: block; }") < hide

    @pytest.mark.parametrize("theme", ["light", "dark"])
    def test_the_drawings_reach_3_to_1_on_their_surfaces(self, theme):
        tokens = _theme_tokens(theme)
        for surface in ("--id-tile", "--ac-surface"):
            back = _resolve(tokens[surface], tokens)
            for name in ("--ac-text-secondary", "--id-edge", "--ac-text"):
                ratio = _contrast(_resolve(tokens[name], tokens), back)
                assert ratio >= 3, (theme, name, surface, ratio)


class TestSourceHues:
    """LV-550: un matiz por fuente. El nivel (filete y chip) sigue mandando aparte."""

    @pytest.mark.parametrize("theme", ["light", "dark"])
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
        strong = {"light": "#9a3412", "dark": "#fdba74"}[theme]
        for rail in ("var(--sev-advisory-text)", "var(--sev-warning-text)", strong):
            assert _contrast(_resolve(rail, tokens), tint) >= 3, (theme, source, rail)

    def test_each_source_takes_its_hue_on_screen_only(self):
        css = _css()
        screen = css.split("@media screen {")[1].split("@media ")[0]
        for key, source in (("weather", "wx"), ("gnss", "gnss"), ("airspace", "air")):
            assert (
                f".env-cell--{key}, .env-badge--{key} {{ "
                f"--env-ink: var(--id-inst-{source}); "
                f"--env-tint: var(--id-inst-{source}-bg); }}"
            ) in screen
        assert ".env-cell { background: var(--env-tint, var(--id-tile)); }" in screen
        # El borde izquierdo es del nivel: la hoja no lo toca.
        assert "border-left" not in css
        assert "--env-" not in css.split("@media print")[1]
