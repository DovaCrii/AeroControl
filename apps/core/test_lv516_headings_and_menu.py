"""`LV-516` (D8, P4, P7, P8): encabezado, orientación, menú y barra superior.

La posición del título se midió en el navegador (31 pantallas en 304,99 a
1366x768 y en 16,95 a 390 px). Python no dibuja, así que acá se vigila lo que la
produce: encima del título sólo va la línea de orientación, su rótulo es el del
menú y la barra superior deja a la vista la búsqueda, el tema y la persona.
"""

import re
from pathlib import Path

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import translation

from apps.core.navigation import NAV_FOOTER, NAV_GROUPS, NAV_TOP, build_sidebar
from apps.core.testing import AllowEverything

ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = ROOT / "templates"
CSS = ROOT / "static" / "css"
APP_JS = (ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")


def _sign_in(client, name):
    client.force_login(User.objects.create_superuser(name, password="x"))


def _main(client, url_name):
    body = client.get(reverse(url_name)).content.decode()
    return body[body.index('id="main-content"') : body.index("</main>")]


@pytest.mark.parametrize(
    "url_name, section",
    [
        ("aircraft-list", "Flota y personal"),
        ("compliance-report", "Informes"),
        ("work-tray", ""),
        ("permission-list", "Vuelo"),
        ("start", "Ayuda y administración"),
    ],
)
def test_the_only_thing_above_the_title_is_the_menu_section(
    client, db, url_name, section
):
    _sign_in(client, "lv516")

    with translation.override("es"):
        html = _main(client, url_name)

    above = html[: html.index("<h1")]
    orientation = above[above.index('class="ac-orientation') :]
    found = re.search(r'<p class="ac-section">([^<]*)</p>', orientation)
    assert (found.group(1) if found else "") == section
    assert "eyebrow" not in above and "module-tag" not in above


def test_no_template_writes_an_eyebrow_over_its_title():
    offenders = []
    for path in TEMPLATES.rglob("*.html"):
        source = path.read_text(encoding="utf-8")
        title = source.find("<h1")
        if title != -1 and re.search(r'class="(page-)?eyebrow', source[:title]):
            offenders.append(path.relative_to(TEMPLATES).as_posix())
    assert offenders == []


def test_the_page_title_has_one_size():
    app = (CSS / "app.css").read_text(encoding="utf-8")
    assert "--fs-title: 1.375rem;" in app
    # Sólo en pantalla: las hojas impresas conservan su tamaño.
    assert re.search(
        r"@media screen \{\s*main h1, main h1\[class\], \.page-title \{"
        r"[^}]*font-size: var\(--fs-title\);",
        app,
    )
    # Las hojas de una pantalla no lo agrandan.
    for name in ("start.css", "dashboard.css"):
        css = (CSS / name).read_text(encoding="utf-8")
        for selector, block in re.findall(r"([^{}]*)\{([^{}]*)\}", css):
            if re.search(r"h1\b|\.page-title", selector):
                assert "font-size" not in block, selector.strip()


@pytest.mark.parametrize(
    "template",
    [
        "generic/form.html",
        "generic/detail.html",
        "registry/aircraft_detail.html",
        "registry/operator_detail.html",
        "registry/costcenter_detail.html",
        "operations/permission_detail.html",
        "dashboard/index.html",
        "core/start.html",
    ],
)
def test_a_boxed_header_bleeds_so_its_title_does_not_move(template):
    assert "head-box" in (TEMPLATES / template).read_text(encoding="utf-8")


def test_the_menu_order():
    assert [group.key for group in NAV_GROUPS] == [
        "flight",
        "compliance",
        "fleet",
        "sites",
        "reports",
    ]
    assert [item.url_name for item in NAV_TOP] == [
        "dashboard",
        "work-tray",
        "alert-list",
    ]
    assert NAV_FOOTER[0].url_name == "start"


def test_the_section_label_follows_the_menu():
    user = AllowEverything()
    with translation.override("en"):
        assert str(build_sidebar(user, "monthly-report").section_label) == "Reports"
        assert (
            str(build_sidebar(user, "administration").section_label)
            == "Help and administration"
        )
        assert build_sidebar(user, "alert-list").section_label == ""


def test_only_the_group_in_use_opens_and_nothing_is_remembered():
    assert "setGroup(toggle, locked, false);" in APP_JS
    assert "nav-groups-open" not in APP_JS


def test_the_top_bar_keeps_search_theme_and_the_person(client, db):
    _sign_in(client, "lv516top")

    body = client.get(reverse("dashboard")).content.decode()
    bar = body[body.index('<nav class="navbar') : body.index('id="sidebar"')]
    bar = bar[: bar.index("</nav>")]
    visible, menu = bar.split('class="dropdown-menu', 1)

    assert 'class="global-search' in visible and 'id="theme-toggle"' in visible
    assert 'id="account-menu"' in visible and "lv516top" in visible
    for piece in (
        'name="language"',
        'id="density-toggle"',
        reverse("password_change"),
        reverse("logout"),
    ):
        assert piece in menu and piece not in visible, piece


def _css(name):
    return (CSS / name).read_text(encoding="utf-8")


def test_a_header_box_never_sticks_out_past_the_cards():
    """`main` y las tarjetas comparten borde: un margen lateral negativo se sale de ellas."""
    margins = re.findall(
        r"#main-content [^{}\n]*\.head-box[^{}]*\{[^}]*?margin:\s*([^;}]+)",
        _css("app.css"),
    )

    assert margins == ["0 0 1rem"]


def test_the_record_count_sits_on_the_title_baseline():
    rule = re.search(
        r"\.page-header--module > div:first-child \{[^}]*\}", _css("work-table.css")
    )[0]

    assert "align-items: baseline" in rule


def test_the_menu_header_is_not_styled_as_a_group_label():
    """Un selector colgando (`.sidebar-toolbar,`) lo unía a `.sidebar-label`."""
    css = re.sub(r"/\*.*?\*/", "", _css("app.css"), flags=re.S)
    rules = [
        ([part.strip() for part in selectors.split(",")], body)
        for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    ]
    toolbar = [rule for rule in rules if ".sidebar-toolbar" in rule[0]]

    assert any("flex: 0 0 auto" in body for _, body in toolbar)
    assert not [sel for sel, _ in toolbar if ".sidebar-label" in sel]
