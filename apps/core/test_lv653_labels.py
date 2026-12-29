"""LV-653: una sola forma para las etiquetas (`labels.css`, sólo pantalla)."""

import importlib.util
import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string

from apps.compliance.digest import SUBJECT_TONE_CSS
from apps.registry.models import QualificationType

ROOT = Path(__file__).resolve().parents[2]
CSS = ROOT / "static" / "css"
LABELS = re.sub(r"/\*.*?\*/", "", (CSS / "labels.css").read_text("utf-8"), flags=re.S)
RULES = [
    ([s.strip() for s in selectors.split(",")], body)
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", LABELS)
]

STATE_TOKENS = (
    "sev-critical-text",
    "sev-warning-text",
    "sev-advisory-text",
    "id-ok-text",
)
TYPE_TOKENS = ("label-permit", "label-person", "label-aircraft", "label-document")
PAIRS = [
    ("sev-critical-text", "sev-critical-bg"),
    ("sev-warning-text", "sev-warning-bg"),
    ("sev-caution-text", "sev-caution-bg"),
    ("sev-advisory-text", "sev-advisory-bg"),
    ("label-count-fg", "label-count-bg"),
    *[
        (ink, surface)
        for ink in (*TYPE_TOKENS, "label-ok", "sev-nominal-text")
        for surface in ("ac-surface", "ac-bg")
    ],
    # El relleno nuevo también se lee bajo el texto de una fila teñida.
    ("ac-text", "sev-critical-bg"),
    ("ac-text-muted", "sev-critical-bg"),
    ("ac-text", "sev-warning-bg"),
    ("ac-text", "ac-primary-soft"),
]

# Las pruebas LV-444 (banco), LV-158 (resultado) y LV-8 (habilitación vencida)
# piden esas clases; `labels.css` las dibuja igual que los demás estados.
BOOTSTRAP_ALLOWED = {
    "registry/_qualification_rows.html": 1,
    "registry/assessment_bank_list.html": 1,
    "registry/assessment_detail.html": 2,
}


def _contrast():
    path = ROOT / ".claude/skills/diseno-ui/scripts/contrast.py"
    spec = importlib.util.spec_from_file_location("contrast_lv653", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tokens():
    files = [
        str(CSS / name)
        for name in ("app.css", "identity.css", "tech.css", "labels.css")
    ]
    return _contrast().load(files)["claro"]


@pytest.mark.parametrize(("ink", "surface"), PAIRS)
def test_every_pair_of_the_palette_reads_at_aa(ink, surface):
    ratio, why = _contrast().measure(_tokens(), ink, surface)

    assert ratio is not None and ratio >= 4.5, (ink, surface, ratio, why)


def test_the_palette_applies_on_screen_only_and_after_the_shared_sheets():
    base = (ROOT / "templates" / "base.html").read_text("utf-8")
    link = 'href="{% static \'css/labels.css\' %}" media="screen"'

    assert base.index("css/section-heads.css") < base.index(link)
    assert "@media print" not in LABELS


def test_no_type_or_qualification_tone_is_a_state_colour():
    tokens = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6});", LABELS))
    states = {tokens[name] for name in STATE_TOKENS}
    classes = [css.split()[-1] for css in SUBJECT_TONE_CSS.values()]
    classes += [css.split()[0] for css in QualificationType.CHIP_PALETTE]

    for cls in classes:
        colours = [
            re.search(r"(?<![\w-])color:\s*var\(--([\w-]+)\)", body)
            for selectors, body in RULES
            if any(s.endswith(f".{cls}") for s in selectors)
        ]
        names = [match.group(1) for match in colours if match]
        assert len(names) == 1 and names[0] in TYPE_TOKENS, (cls, names)
        assert tokens[names[0]] not in states, cls


def test_only_exception_states_and_the_alert_counter_are_filled():
    """La píldora de Centro de Costo la vigila `test_lv530`; los filtros no son etiquetas."""
    exception = re.compile(
        r"(sev-(critical|warning|caution|advisory)|--(critical|warning|info|none|wait)"
        r"|al-flag|bg-(danger|warning|info)|alert-count|op-quick-chip|wt-chip)"
    )
    filled = [
        selector
        for selectors, body in RULES
        if any(
            value.strip().split()[0] != "transparent"
            for value in re.findall(r"background(?:-color)?:\s*([^;]+);", body)
        )
        for selector in selectors
        if selector != ":root"
    ]

    assert filled
    assert [s for s in filled if not exception.search(s)] == []


def test_no_template_draws_a_bootstrap_badge():
    found = {}
    for path in (ROOT / "templates").rglob("*.html"):
        hits = re.findall(
            r"(?<![\w-])(?:text-bg-\w+|badge [^\"]*?bg-[\w{])|[%}]bg-(?:danger|success)",
            path.read_text("utf-8"),
        )
        if hits:
            found[path.relative_to(ROOT / "templates").as_posix()] = len(hits)

    assert found == BOOTSTRAP_ALLOWED


@pytest.mark.parametrize("css", SUBJECT_TONE_CSS.values())
def test_a_kind_is_an_icon_and_a_word(css):
    html = render_to_string("generic/_kind_tag.html", {"css": css, "label": "Word"})

    assert f'class="{css}"' in html
    assert re.search(r'<svg [^>]*width="12"[^>]*>.+</svg>Word</span>', html)


def test_an_identifier_sits_on_the_text_baseline():
    """«S/N …» junto a la matrícula: la caja flex tomaba la base del icono."""
    tech = (CSS / "tech.css").read_text("utf-8")

    assert (
        ".id-ref:not(.id-ref--cc) { align-items: baseline; vertical-align: baseline; }"
        in tech
    )
    assert ".id-ref:not(.id-ref--cc) .id-ref__ico { align-self: center; }" in tech
