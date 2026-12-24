"""LV-553: cabeceras de sección con dibujo.

El dibujo lo inserta `section-heads.js`; el servidor no lo escribe. Se vigila la detección (ejecutada con
node), que el SVG sea decorativo y esté acotado, que las animaciones sean finitas y opcionales, que la hoja
sólo toque su cabecera en pantalla y el contraste, que se calcula.
"""

import json
import re
import shutil
import subprocess  # nosec B404 - se ejecuta node local con argumentos fijos del propio test
from pathlib import Path

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.core.test_lv207_one_colour_per_section import contrast

ROOT = Path(__file__).resolve().parents[2]
JS = (ROOT / "static/js/section-heads.js").read_text(encoding="utf-8")
CSS = re.sub(
    r"/\*.*?\*/",
    "",
    (ROOT / "static/css/section-heads.css").read_text(encoding="utf-8"),
    flags=re.S,
)
BASE = (ROOT / "templates/base.html").read_text(encoding="utf-8")
APP_CSS = (ROOT / "static/css/app.css").read_text(encoding="utf-8")
IDENTITY = (ROOT / "static/css/identity.css").read_text(encoding="utf-8")
NODE = shutil.which("node")
SECTIONS = ["flight", "compliance", "fleet", "sites", "reports", "inbox", "admin"]


def _function(name):
    match = re.search(rf"(?ms)^  function {name}\(.*?^  }}$", JS)
    assert match, name
    return match.group(0)


def _art():
    """El marcado de cada dibujo, tal como queda al concatenar las cadenas."""
    block = JS[JS.index("var ART = {") : JS.index("function artOf")]
    parts = re.split(r"(?m)^    (\w+):$", block)
    return {
        name: "".join(re.findall(r"'([^']*)'", body))
        for name, body in zip(parts[1::2], parts[2::2])
    }


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
@pytest.mark.parametrize(
    "url_name, expected",
    [
        ("permission-list", "flight"),
        ("monthly-review", "compliance"),
        ("aircraft-list", "fleet"),
        ("costcenter-list", "sites"),
        ("compliance-report", "reports"),
        ("alert-list", "inbox"),
        ("work-tray", "inbox"),
        ("administration", "admin"),
        ("start", ""),
        ("dashboard", ""),
    ],
)
def test_the_section_comes_from_the_active_menu_entry(client, db, url_name, expected):
    client.force_login(User.objects.create_superuser("lv553", password="x"))
    html = client.get(reverse(url_name)).content.decode()
    sidebar = html[html.index('id="sidebar"') : html.index("</aside>")]
    # La entrada activa y el grupo (último botón anterior) tal como los sirve el menú.
    link = re.search(
        r'<a [^>]*class="nav-item (nav-\w+) active"[^>]*>.*?</a>', sidebar, re.S
    )
    groups = re.findall(r'data-nav-group="([\w-]+)"', sidebar[: link.start()])
    icon = re.search(r'href="([^"]*)"/></svg>', link.group(0)).group(1)
    script = f"""
    var group = {json.dumps(groups[-1] if groups else None)};
    var item = {{
      closest: function () {{
        return group && {{ querySelector: function () {{
          return {{ getAttribute: function () {{ return group; }} }}; }} }};
      }},
      classList: {{ contains: function (c) {{ return c === {json.dumps(link.group(1))}; }} }},
      querySelector: function () {{
        return {{ getAttribute: function () {{ return {json.dumps(icon)}; }} }}; }}
    }};
    var GROUPS = ["flight", "compliance", "fleet", "sites", "reports"];
    {_function("sectionOf")}
    console.log(JSON.stringify([sectionOf(item), sectionOf(null)]));
    """
    result = subprocess.run(  # nosec B603 B607 - node local, argumentos fijos del propio test
        [NODE, "-e", script], capture_output=True, text=True, check=True
    )

    assert json.loads(result.stdout) == [expected, ""]


def test_one_drawing_per_section_big_shapes_and_few_moving_parts():
    art = _art()

    assert sorted(art) == sorted(SECTIONS)
    for name, svg in art.items():
        assert not re.search(
            r"<(text|use|image|script)\b|href=|style=|\bon\w+=", svg
        ), name
        moving = re.findall(
            r"\bsh-(?:draw|pop|rise|stamp|fly|carry|sweep|gear|drop)\b", svg
        )
        assert 1 <= len(moving) <= 8, (name, moving)
        # Una animación CSS pisa el atributo `transform`: nunca en el mismo nodo.
        for tag in re.findall(r"<[^>]+>", svg):
            if " transform=" in tag:
                assert "class=" not in tag, (name, tag)
        for tag in re.findall(r'<[^>]*class="[^"]*sh-draw[^>]*>', svg):
            assert 'pathLength="1"' in tag, (name, tag)
    assert 'viewBox="0 0 360 112"' in JS and 'aria-hidden="true"' in JS
    assert "d-print-none" in JS
    assert "innerHTML" not in JS and "fetch(" not in JS


def test_the_drawing_animates_once_and_only_on_a_new_section():
    assert re.search(r"try \{\s*var before = window\.sessionStorage\.getItem", JS)
    assert 'if (enter) art.classList.add("sh-art--enter");' in JS
    assert 'getAttribute("aria-current") === "true"' in JS
    assert 'node.closest(".form-shell")' in JS
    # Los envíos en línea de una lista no la convierten en formulario.
    assert 'form.closest("table, details, .dropdown-menu, .worktable-toolbar")' in JS


def test_the_server_html_never_carries_the_drawing(client, db):
    client.force_login(User.objects.create_superuser("lv553", password="x"))
    html = client.get(reverse("aircraft-list")).content.decode()

    assert "sh-art" not in html and "sh-head" not in html
    assert re.search(r'section-heads[^"]*\.css" media="screen"', html)
    assert re.search(r'section-heads[^"]*\.js" defer', html)
    assert BASE.index("section-heads.js") < BASE.index("ambient-motion.js")


def _blocks(text):
    """(selector o at-rule, cuerpo) del primer nivel."""
    depth, start, head, out = 0, 0, "", []
    for index, char in enumerate(text):
        if char == "{":
            if depth == 0:
                head, start = text[start:index].strip(), index + 1
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                out.append((head, text[start:index]))
                start = index + 1
    return out


def test_the_sheet_only_touches_its_header_on_screen():
    top = _blocks(CSS)
    assert [head for head, _ in top] == ["@media screen"]
    pending = _blocks(top[0][1])
    while pending:
        head, body = pending.pop()
        if head.startswith("@keyframes"):
            continue
        if head.startswith("@"):
            pending.extend(_blocks(body))
            continue
        for selector in re.split(r",(?![^(]*\))", head):
            assert re.match(
                r"(#main-content \.page-header)?\.sh-head", selector.strip()
            ), selector
    assert set(re.findall(r"(?m)^\s*(--[\w-]+)\s*:", CSS)) <= {
        "--id-sh-from",
        "--id-sh-to",
        "--id-sh-edge",
    }
    assert set(re.findall(r"(--[\w-]+):", CSS)) <= {
        "--id-sh-c",
        "--id-sh-from",
        "--id-sh-to",
        "--id-sh-edge",
    }
    assert "url(" not in CSS and "@import" not in CSS
    for path in ("static/css/section-heads.css", "static/js/section-heads.js"):
        assert len((ROOT / path).read_bytes().replace(b"\r\n", b"\n")) < 10 * 1024


def test_motion_is_optional_finite_and_cheap():
    start = CSS.index("@media (prefers-reduced-motion: no-preference)")
    assert not re.search(r"animation|@keyframes", CSS[:start])
    assert "infinite" not in CSS
    motion = CSS[start:]
    for line in motion.splitlines():
        if "animation" in line:
            assert ".sh-art--enter" in line, line
    for frames in re.findall(r"@keyframes [\w-]+ \{((?:[^{}]*\{[^{}]*\})+)", motion):
        properties = set(re.findall(r"([\w-]+):", frames))
        assert properties <= {"transform", "opacity", "stroke-dashoffset"}
    assert "@container sh (max-width: 55.99rem)" in CSS
    assert "@media (max-width: 767.98px)" in CSS
    # Con movimiento reducido todo tiene transición (app.css) y la medición del hueco oscilaba.
    assert ".sh-head > div:first-child { transition: none !important; }" in CSS


def _hex(value):
    return tuple(int(value[i : i + 2], 16) for i in (1, 3, 5))


def _token(sheet, name, theme):
    values = re.findall(rf"{name}:\s*(#[0-9a-fA-F]{{6}});", sheet)
    return _hex(values[0 if theme == "light" else 1])


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("section", SECTIONS)
def test_text_and_strokes_read_on_the_tinted_surface(theme, section):
    """`color-mix` en sRGB, calculado: texto >= 4,5:1 y trazo >= 3:1 en los dos extremos."""
    name = {"inbox": "--ac-primary", "admin": "--ac-text-secondary"}.get(section)
    sheet = APP_CSS if name else IDENTITY
    colour = _token(sheet, name or f"--id-sec-{section}", theme)
    base = _token(APP_CSS, "--ac-surface", theme)

    def mix(share):
        return tuple(round(c * share + b * (1 - share)) for c, b in zip(colour, base))

    def code(rgb):
        return "#%02x%02x%02x" % rgb

    ends = [
        int(re.search(rf"--id-sh-{end}: color-mix\(in srgb, [^)]*\) (\d+)%", CSS)[1])
        for end in ("from", "to")
    ]
    fill = int(re.search(r"\.sh-fill \{ fill: color-mix\([^%]*?(\d+)%", CSS)[1])
    for share in ends:
        surface = code(mix(share / 100))
        for text in ("--ac-text", "--ac-text-secondary"):
            ratio = contrast(code(_token(APP_CSS, text, theme)), surface)
            assert ratio >= 4.5, (text, ratio)
        assert contrast(code(colour), surface) >= 3, surface
    assert contrast(code(colour), code(mix(fill / 100))) >= 2.5
