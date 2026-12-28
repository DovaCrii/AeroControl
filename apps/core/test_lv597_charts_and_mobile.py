"""LV-597 · Gráficos en Pizarra & Niebla y tres textos montados o partidos.

- La línea del gráfico de vuelos (`#2EC4B6`) daba 2,17:1 sobre blanco.
- En la ficha de aeronave «Peso máximo de despegue (kg)» se montaba sobre el valor: la regla
  global `th:first-child { white-space: nowrap }` y el `width: 28%` de la tabla ganaban dentro
  de la rejilla de dos columnas.
- A 390 px se partían palabras a la mitad en el título de Mantenciones y en los datos SIGO.
"""

import re
from pathlib import Path

import pytest
from django.conf import settings

from apps.core.test_pizarra_tokens import _ratio, _tokens

STATIC = Path(settings.BASE_DIR) / "static"


def _read(name):
    return (STATIC / name).read_text("utf-8")


def _css(name):
    return re.sub(r"/\*.*?\*/", "", _read(name), flags=re.S)


def _light_palette():
    line = re.search(r"light: \[([^\]]+)\]", _read("js/dashboard.js")).group(1)
    return re.findall(r"#[0-9A-Fa-f]{6}", line)


@pytest.mark.parametrize("surface", ["ac-surface", "ac-surface-raised"])
def test_every_light_chart_colour_can_be_seen(surface):
    palette = _light_palette()

    assert len(palette) == 8
    for colour in palette:
        assert _ratio(_tokens(), colour, surface) >= 3, colour


def test_the_flights_line_takes_its_colour_from_the_palette_of_the_theme():
    js = _read("js/dashboard.js")

    assert "borderColor: palette[1]" in js
    assert "pointBackgroundColor: palette[1]" in js
    # Al cambiar de tema la línea se vuelve a pintar; el oscuro conserva su turquesa.
    assert "dataset.borderColor = palette[1]" in js
    assert re.search(r"dark: \['#[0-9A-F]{6}', '#42D4C6'", js)


def test_a_long_fact_label_wraps_inside_its_own_column():
    css = _css("css/record.css")

    [wrap] = re.findall(
        r"\.table\.ac-facts > tbody > tr > th:first-child \{([^}]*)\}", css
    )
    assert "white-space: normal" in wrap
    assert re.search(
        r"\.ac-facts--2 > tbody > tr > th,\s*\.ac-facts--2 > tbody > tr > td "
        r"\{[^}]*width: auto",
        css,
    )


def test_headings_and_copy_boxes_do_not_cut_words_in_half():
    identity = _css("css/identity.css")

    assert ".page-header h1 { overflow-wrap: break-word; }" in identity
    assert ".entity-title h1 { overflow-wrap: break-word; }" in identity
    [row] = re.findall(r"\.sigo-field-row \{([^}]*)\}", _css("css/app.css"))
    assert "flex-wrap: wrap" in row


def test_the_airspace_fallback_is_the_current_dark_edge():
    edge = re.findall(r"--id-edge: (#[0-9a-f]{6});", _read("css/identity.css"))[1]

    assert f"var(--id-edge, {edge})" in _read("css/airspace.css")


def test_the_technical_plates_use_the_pizarra_surfaces():
    css = _css("css/tech.css")
    light = css.split("}", 1)[0]

    assert "--id-tk-plate-edge: #6b7a88" in light
    assert "--id-tk-code-ink: #172b3a" in light
