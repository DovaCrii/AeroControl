"""`LV-536` (estilo «Instrumento»): la sección en la orientación y en los subtítulos.

La marca la pone `app.js` a partir del grupo activo de la barra: la plantilla no cambia, porque su
HTML forma parte de los informes congelados. Aquí se vigila el HTML del que depende, la función
(ejecutada con node sobre un DOM mínimo), las reglas CSS y el contraste, que se calcula.
"""

import json
import re
import shutil
import subprocess  # nosec B404 - se ejecuta node local con argumentos fijos del propio test
from pathlib import Path

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.core.navigation import NAV_GROUPS
from apps.core.test_lv207_one_colour_per_section import _tokens, contrast

ROOT = Path(__file__).resolve().parents[2]
APP_JS = (ROOT / "static/js/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "static/css/identity.css").read_text(encoding="utf-8")
APP_CSS = (ROOT / "static/css/app.css").read_text(encoding="utf-8")
KEYS = [group.key for group in NAV_GROUPS]
NODE = shutil.which("node")


@pytest.mark.parametrize(
    "url_name, key",
    [
        ("permission-list", "flight"),
        ("monthly-review", "compliance"),
        ("document-list", "documents"),
        ("company-documents", "documents"),
        ("aircraft-list", "fleet"),
        ("costcenter-list", "sites"),
        ("compliance-report", "reports"),
        ("dashboard", None),
        ("work-tray", None),
        ("start", None),
    ],
)
def test_the_menu_tells_the_section_of_each_view(client, db, url_name, key):
    """Lo que lee `markSection`: la entrada activa dentro del grupo de su botón."""
    client.force_login(User.objects.create_superuser("lv536", password="x"))

    html = client.get(reverse(url_name)).content.decode()
    sidebar = html[html.index('id="sidebar"') : html.index("</aside>")]
    found = [
        name
        for name, items in re.findall(
            r'data-nav-group="([a-z-]+)".*?class="nav-group-items"[^>]*>(.*?)</div>',
            sidebar,
            flags=re.S,
        )
        if name in KEYS and re.search(r'class="nav-item [^"]*\bactive\b', items)
    ]

    assert found == ([key] if key else [])
    assert "data-section" not in html and "ac-section-icon" not in html


def _function(name):
    match = re.search(rf"(?ms)^  function {name}\(.*?^  }}$", APP_JS)
    assert match, name
    return match.group(0)


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
@pytest.mark.parametrize(
    "key, marked",
    [
        *[(k, True) for k in KEYS],
        ("help", False),
        ("official-links", False),
        (None, False),
    ],
)
def test_app_js_marks_the_line_with_the_active_group(key, marked):
    script = f"""
    function element(tag) {{
      return {{ tag: tag, attributes: {{}}, children: [],
        setAttribute: function (n, v) {{ this.attributes[n] = v; }},
        appendChild: function (c) {{ this.children.push(c); }},
        insertBefore: function (c) {{ this.children.unshift(c); }} }};
    }}
    var line = element('div');
    var key = {json.dumps(key)};
    var toggle = {{ dataset: {{ navGroup: key }} }};
    var group = {{ querySelector: function () {{ return toggle; }} }};
    var here = key && {{ closest: function () {{ return group; }} }};
    var document = {{
      createElementNS: function (ns, tag) {{ return element(tag); }},
      querySelector: function (s) {{ return s === '.ac-orientation' ? line : here; }}
    }};
    var NAV_GROUP_ICONS = {json.dumps(KEYS)};
    {_function("groupIcon")}
    {_function("markSection")}
    markSection('/static/img/icons.svg');
    console.log(JSON.stringify(line));
    """
    result = subprocess.run(  # nosec B603 B607 - node local, argumentos fijos del propio test
        [NODE, "-e", script], capture_output=True, text=True, check=True
    )
    line = json.loads(result.stdout)

    if not marked:
        assert line["attributes"] == {} and line["children"] == []
        return
    assert line["attributes"] == {"data-section": key}
    (icon,) = line["children"]
    assert icon["attributes"] == {
        "class": "ac-section-icon",
        "aria-hidden": "true",
        "focusable": "false",
    }
    assert icon["children"][0]["attributes"]["href"].endswith(f"#icon-group-{key}")


def test_app_js_calls_the_marker():
    assert "markSection(spriteUrl);" in APP_JS


def _block():
    start = CSS.index("/* LV-536 «Instrumento»")
    return CSS[start : CSS.index("Tipografía de AeroAcademy (LV-307)", start)]


@pytest.mark.parametrize("key", KEYS)
def test_each_section_hands_its_colour_to_main(key):
    block = _block()

    assert (
        f'main:has([data-section="{key}"]) {{ --id-sec: var(--id-sec-{key}); }}'
        in block
    )


def test_the_room_for_the_icon_is_reserved_only_with_scripting():
    reserve = _block().split("@media screen and (scripting: enabled) {")[1]

    # El pie (ayuda y administración) es un grupo sin color: queda fuera.
    assert (
        "body:has(.nav-group:not(.nav-admin-zone) .nav-item.active) .ac-orientation "
        "{ padding-left: 22px; }"
    ) in reserve


def test_the_mark_exists_only_with_a_section_and_only_on_screen():
    block = _block()

    assert ".ac-orientation[data-section]::after" in block
    assert not re.search(r"\.ac-orientation::after", CSS)
    assert "32px 2px no-repeat" in block
    assert "repeating-linear-gradient" not in block  # LV-651: sin rayas
    rules = re.sub(r"/\*.*?(\*/|\Z)", "", block, flags=re.S)
    top_level = re.findall(r"(?m)^[^\s}].*$", rules)
    assert top_level and all(line.startswith("@media screen") for line in top_level)


def test_the_subtitles_get_square_and_line_but_not_legends_nor_sigo():
    block = _block()
    target = ":is(.section-title:not(legend, summary), .wx-h, .admin-section-title)"

    before = block.split(f"{target}::before {{")[1].split("}")[0]
    assert "width: 6px" in before and "height: 6px" in before
    assert "border: 1.5px solid var(--id-sec, var(--ac-control-border))" in before
    assert "background" not in before
    assert "height: 1px" in block.split(f"{target}::after {{")[1].split("}")[0]
    rule = block.split(f"{target} {{")[1].split("}")[0]
    assert "display: flex" in rule and "font-weight: 600" in rule
    assert "font-size" not in rule
    wx = re.search(r"(?m)^\.wx-h \{([^}]*)\}", CSS).group(1)
    admin = re.search(r"(?m)^\.admin-section-title \{([^}]*)\}", APP_CSS).group(1)
    for base in (wx, admin):
        assert "font-weight: 600" in base
        assert "color: var(--ac-text-secondary)" in base
    assert "sigo" not in block


def test_the_line_is_drawn_once_and_only_with_motion_allowed():
    motion = CSS[CSS.index("@media (prefers-reduced-motion: no-preference) {") :]
    motion = motion[: motion.index("@media (prefers-reduced-motion: reduce)", 1)]

    assert "animation: ac-sec-in 260ms ease-out both" in motion
    assert "clip-path: inset(0 100% 0 0)" in motion


@pytest.mark.parametrize("theme", ["light"])
def test_the_section_colours_clear_three_to_one_on_page_and_card(theme):
    # LV-600: un solo tema; la primera declaración es la de pantalla (la del papel va al final).
    surfaces = [
        re.findall(rf"{name}:\s*(#[0-9a-fA-F]{{6}});", APP_CSS)[0]
        for name in ("--ac-bg", "--ac-surface", "--ac-control-border")
    ]
    colours = [*_tokens(theme).values(), surfaces.pop()]

    assert len(colours) == len(KEYS) + 1
    for colour in colours:
        for surface in surfaces:
            assert contrast(colour, surface) >= 3, f"{theme} {colour} / {surface}"
