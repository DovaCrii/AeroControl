"""LV-480: sin configurar, el pie no imprime datos de contacto de ejemplo.

El contacto del membrete (`REPORT_CONTACT_*`) no tiene valor por omisión: el repositorio es
público y una dirección inventada en un papel que se firma es peor que ninguna. Cada campo
ausente se omite sin dejar separadores ni huecos, y sin ninguno no hay bloque.
"""

import importlib
from pathlib import Path

import pytest
from django.template import Context, Template
from django.template.loader import render_to_string

from apps.core import branding
from apps.core.templatetags.report_contact import report_contact

ROOT = Path(__file__).resolve().parents[2]
FOOTS = ("reporting/_foot.html", "reporting/v3/_foot.html")
FIELDS = ("ADDRESS", "WEB", "PHONE", "EMAIL")
PLACEHOLDERS = ("example.com", "Ejemplo", "0000 0000")


def _set(settings, **values):
    for name in FIELDS:
        setattr(settings, f"REPORT_CONTACT_{name}", values.get(name, ""))


def _cover(template, **extra):
    context = {
        "section": "cover",
        "cover": True,
        "revision_label": "Rev A",
        "page": 1,
        "pages": 5,
        **extra,
    }
    return render_to_string(template, context)


def _contact_text(html):
    """Lo que hay entre el nombre de la firma y la identificación del pie."""
    start = html.index("J.E.J. INGENIERÍA S.A.</span>") + len(
        "J.E.J. INGENIERÍA S.A.</span>"
    )
    end = html.index("</div>", start)
    return html[start:end]


def test_the_settings_have_no_default_contact(monkeypatch):
    for name in FIELDS:
        monkeypatch.delenv(f"REPORT_CONTACT_{name}", raising=False)
    from config.settings import base

    reloaded = importlib.reload(base)
    try:
        for name in FIELDS:
            assert getattr(reloaded, f"REPORT_CONTACT_{name}") == ""
    finally:
        importlib.reload(base)


def test_the_env_example_documents_the_fields_as_optional_without_default():
    text = (ROOT / ".env.example").read_text("utf-8")

    assert "NO default" in text
    assert "# REPORT_CONTACT_ADDRESS=" in text  # comentado: no se activa solo


@pytest.mark.parametrize("template", FOOTS)
def test_unconfigured_the_cover_prints_no_contact_at_all(settings, template):
    _set(settings)
    html = _cover(template)

    assert "J.E.J. INGENIERÍA S.A." in html
    assert "Fono" not in html
    assert "·" not in _contact_text(html).replace("&middot;", "·")
    assert _contact_text(html).replace("<br>", "").strip() == ""
    for placeholder in PLACEHOLDERS:
        assert placeholder not in html


@pytest.mark.parametrize("template", FOOTS)
def test_configured_the_cover_prints_the_four_values(settings, template):
    _set(
        settings,
        ADDRESS="Calle Real 1, Ciudad",
        WEB="www.empresa.test",
        PHONE="+56 2 1111 1111",
        EMAIL="hola@empresa.test",
    )
    html = _cover(template)

    assert "Calle Real 1, Ciudad<br>" in html
    assert "Fono +56 2 1111 1111 · hola@empresa.test · www.empresa.test" in html


@pytest.mark.parametrize("template", FOOTS)
@pytest.mark.parametrize(
    "values, expected",
    [
        (
            {"EMAIL": "hola@empresa.test", "WEB": "www.empresa.test"},
            "hola@empresa.test · www.empresa.test",
        ),
        (
            {"PHONE": "+56 2 1111 1111", "WEB": "www.empresa.test"},
            "Fono +56 2 1111 1111 · www.empresa.test",
        ),
        ({"WEB": "www.empresa.test"}, "www.empresa.test"),
        ({"PHONE": "+56 2 1111 1111"}, "Fono +56 2 1111 1111"),
    ],
)
def test_two_fields_leave_no_orphan_separator(settings, template, values, expected):
    _set(settings, **values)
    text = " ".join(_contact_text(_cover(template)).replace("<br>", " ").split())

    assert text == expected


@pytest.mark.parametrize("template", FOOTS)
def test_only_the_address_leaves_no_trailing_break(settings, template):
    _set(settings, ADDRESS="Calle Real 1, Ciudad")
    contact = " ".join(_contact_text(_cover(template)).split())

    assert (
        contact == "<br> Calle Real 1, Ciudad"
    )  # el salto va tras la firma, no al final


def test_the_print_footer_is_omitted_when_unconfigured(settings):
    _set(settings)
    html = render_to_string("reporting/_print_foot.html")

    assert "id-print-foot" not in html
    for placeholder in PLACEHOLDERS:
        assert placeholder not in html


def test_the_print_footer_joins_only_what_exists(settings):
    _set(settings, PHONE="+56 2 1111 1111", WEB="www.empresa.test")
    html = render_to_string("reporting/_print_foot.html")

    assert " ".join(html.split()).count("+56 2 1111 1111 · www.empresa.test") == 1
    assert "· ·" not in html and "> ·" not in " ".join(html.split())


def test_the_pdf_footer_line_has_no_dangling_separator(settings):
    # `branding` lee los ajustes al importarse; sin configurar es sólo la razón social.
    assert branding.FOOTER_LINE == " · ".join(
        p for p in (branding.LEGAL_NAME, branding.ADDRESS, branding.WEBSITE) if p
    )
    assert not branding.FOOTER_LINE.endswith("·")
    for placeholder in PLACEHOLDERS:
        assert placeholder not in branding.FOOTER_LINE


def test_the_tag_reports_whether_there_is_anything_to_print(settings):
    _set(settings)
    assert report_contact()["any"] is False
    _set(settings, WEB="  www.empresa.test  ")
    contact = report_contact()
    assert contact["any"] is True and contact["web"] == "www.empresa.test"


def test_the_layout3_snapshot_carries_no_placeholder_contact():
    text = (ROOT / "apps/reporting/snapshots/monthly_2026_11_layout3.html").read_text(
        "utf-8"
    )

    for placeholder in PLACEHOLDERS:
        assert placeholder not in text
    assert Template("{{ x }}").render(Context({"x": 1})) == "1"
