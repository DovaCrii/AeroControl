"""LV-530: identificadores reconocibles por tipo, chips centrados y bordes a 3:1 (sólo pantalla)."""

import importlib.util
import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
TECH = (ROOT / "static" / "css" / "tech.css").read_text(encoding="utf-8")
KINDS = ("permit", "folio", "cc", "aircraft", "person", "document")
CSS_FILES = [
    str(ROOT / "static" / "css" / name)
    for name in ("app.css", "identity.css", "tech.css")
]


def _contrast():
    path = ROOT / ".claude/skills/diseno-ui/scripts/contrast.py"
    spec = importlib.util.spec_from_file_location("contrast_lv530", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _render(**context):
    return render_to_string("generic/_id_ref.html", context)


def test_every_kind_has_its_own_class_icon_and_spoken_name():
    drawn = {kind: _render(kind=kind, value="X-1") for kind in KINDS}

    icons = {re.search(r"<svg.*?</svg>", html).group(0) for html in drawn.values()}
    names = {
        re.search(r'visually-hidden">([^<]+)<', html).group(1)
        for html in drawn.values()
    }
    assert len(icons) == len(names) == len(KINDS)
    for kind, html in drawn.items():
        assert f"id-ref--{kind}" in html
        assert '<span class="id-ref__v">X-1</span>' in html


def test_the_spoken_name_can_be_left_out_when_the_text_already_says_it():
    assert "visually-hidden" not in _render(kind="folio", value="DGAC: 1", nolabel=1)


INKS = {
    "permit": ("id-ref-permit", "ac-surface"),
    "folio": ("ac-text-secondary", "ac-surface"),
    # LV-534: sin casilla la píldora es neutra; los cinco tonos se miden en `test_lv534`.
    "cc": ("ac-text", "ac-surface"),
    "aircraft": ("id-ref-aircraft", "ac-surface"),
    "person": ("ac-text", "ac-surface"),
    "document": ("id-ref-document", "ac-surface"),
}


def _light(contrast):
    # LV-600: un solo tema.
    return [("claro", contrast.load(CSS_FILES)["claro"])]


@pytest.mark.parametrize("kind", KINDS)
def test_each_kind_reads_at_aa(kind):
    contrast = _contrast()
    ink, surface = INKS[kind]

    for theme, tokens in _light(contrast):
        ratio, why = contrast.measure(tokens, ink, surface)
        assert ratio is not None and ratio >= 4.5, (theme, kind, ratio, why)


def test_only_the_cost_centre_identifier_is_filled():
    _, screen = _screen_block()

    filled = [
        line.split("{")[0].strip()
        for line in screen.splitlines()
        if ".id-ref" in line and "background:" in line
    ]
    assert filled and all(line.startswith(".id-ref.id-ref--cc") for line in filled)
    assert "background: transparent;" in screen


def test_the_dgac_folio_and_a_person_are_plain_icon_and_text():
    _, screen = _screen_block()

    assert re.search(
        r"\.id-ref\.id-ref--folio, \.id-ref\.id-ref--person \{[^}]*padding: 0; border: 0;",
        screen,
    )
    assert (
        "white-space: normal"
        not in screen[screen.index(".id-ref__v") :].split("@media")[0]
    )


def test_the_chip_border_reaches_three_to_one():
    contrast = _contrast()

    for theme, tokens in _light(contrast):
        for surface in ("ac-surface", "ac-bg"):
            ratio, why = contrast.measure(tokens, "ac-control-border", surface)
            assert ratio is not None and ratio >= 3, (theme, surface, ratio, why)


def _screen_block():
    layer = TECH[TECH.index("LV-530") :]
    start = layer.index("@media screen {")
    return layer[:start], layer[start:]


def test_the_new_rules_are_screen_only():
    """Fuera de `@media screen` sólo quedan tokens y el icono oculto (que protege lo impreso)."""
    before, screen = _screen_block()

    selectors = re.findall(r"(?m)^([.:\[][^{\n]*?)\s*\{", before)
    assert selectors == [":root", ".id-ref__ico"]
    assert screen.rstrip().endswith("}") and screen.count("{") == screen.count("}")


def test_chips_share_one_height_are_centred_and_bordered():
    _, screen = _screen_block()

    assert "min-height: 1.5rem" in screen
    assert "align-content: center" in screen
    assert "justify-content: center" in screen
    assert "border-color: var(--ac-control-border) !important" in screen
    for selector in (".id-chip", ".cc-chip", ".op-qual", ".btn-outline-secondary"):
        assert selector in screen


def test_a_code_is_never_cut_only_names_and_titles_are():
    _, screen = _screen_block()

    ellipsis = [
        line for line in screen.splitlines() if "text-overflow: ellipsis" in line
    ]
    assert len(ellipsis) == 1
    assert ":is(.id-ref--person, .id-ref--document)" in ellipsis[0]


def test_no_listing_draws_a_bare_cost_centre_chip_any_more():
    bare = [
        f"{path.relative_to(TEMPLATES)}: {match}"
        for path in TEMPLATES.rglob("*.html")
        for match in re.findall(
            r'class="cc-chip[^"]*"', path.read_text(encoding="utf-8")
        )
        if "is-empty" not in match
    ]

    assert bare == []


@pytest.mark.parametrize(
    "status", ["approved", "in_review", "rejected", "editing", "draft"]
)
def test_a_plan_status_is_an_icon_and_a_word_and_prints_only_the_word(status):
    html = render_to_string(
        "geo/_status_badge.html", {"status": status, "label": "Word"}
    )

    assert re.search(
        r'<span class="d-print-none" aria-hidden="true">[^<\s]</span> Word', html
    )


def test_every_button_centres_its_text_and_the_filter_bar_has_one_height():
    """Un `<a class="btn">` con `min-height` y sin centrado deja el texto pegado arriba."""
    _, screen = _screen_block()

    centred = re.search(r"(?m)^  \.btn, [^{]*\{ align-content: center; \}", screen)
    assert centred, "la regla debe cubrir `.btn` a secas, no una sola variante"
    assert ".wt-controls :is(.btn, .worktable-view) { min-height: 2.25rem; }" in screen
    assert ".wt-controls details.wt-more { gap: 0; }" in screen


def test_every_list_has_one_filter_bar_with_its_buttons_in_a_row():
    """`.id-filter` es una columna: «Filtrar» y «Limpiar» quedaban uno encima del otro."""
    _, screen = _screen_block()

    assert ".id-filter.id-filter--action { flex-direction: row;" in screen
    assert (
        ".wt-controls { display: flex; flex-wrap: wrap; align-items: flex-end;"
        in screen
    )
    assert ".wt-controls > .id-filters { flex: 1 1 auto;" in screen
    assert ".wt-controls > .worktable-toolbar { flex: 0 0 auto;" in screen
