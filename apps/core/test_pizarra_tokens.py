"""`LV-594`: tema «Pizarra & Niebla» (`docs/rediseno/DESIGN.md`).

Lee los tokens **del CSS** y calcula cada par con la aritmética de `contrast.py`; ningún color
medido se escribe aquí a mano. El shell (menú y barra) reasigna `--ac-*` en su propio bloque,
así que se mide resolviendo ese bloque sobre los tokens del claro.
"""

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CSS_DIR = ROOT / "static" / "css"
APP = CSS_DIR / "app.css"
IDENTITY = CSS_DIR / "identity.css"
LOGIN = CSS_DIR / "login.css"
SHELL = CSS_DIR / "shell.css"

_spec = importlib.util.spec_from_file_location(
    "contrast_tool",
    ROOT / ".claude" / "skills" / "diseno-ui" / "scripts" / "contrast.py",
)
contrast_tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(contrast_tool)

PREFIX = "html:root"  # la especificidad con que la hoja se impone a las anteriores
WORKSPACE = ("ac-bg", "ac-surface", "ac-surface-raised", "id-tile")
TEXTS = ("ac-text", "ac-text-secondary", "ac-text-muted", "ac-primary")
SEVERITIES = ("critical", "warning", "caution", "advisory", "nominal")
SECTIONS = ("flight", "compliance", "documents", "fleet", "sites", "reports")


def _tokens():
    return contrast_tool.load([APP, IDENTITY, SHELL])["claro"]


def _css(path=APP):
    return re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)


def _body(selector, path=APP):
    bodies = re.findall(rf"(?m)^{re.escape(selector)} \{{([^}}]*)\}}", _css(path))
    assert bodies, selector
    return "".join(bodies)


def _shell_tokens():
    """Los tokens tal como se ven dentro del menú (el tema «shell» del verificador)."""
    return contrast_tool.load([APP, IDENTITY, SHELL])["shell"]


def test_the_contrast_tool_knows_the_light_theme_and_the_shell_and_no_other():
    """LV-602: sin tema oscuro; el shell sólo existe si se le pasa su hoja."""
    themes = contrast_tool.load([APP, IDENTITY, SHELL])

    assert list(themes) == ["claro", "shell"]
    assert themes["claro"]["ac-surface"].startswith("#")
    assert themes["shell"]["ac-surface"] == "var(--ac-shell-bg)"
    assert contrast_tool.load([APP, IDENTITY])["shell"] == {}


def _ratio(tokens, fg, bg):
    """`fg` y `bg` son nombres de token o colores `#rrggbb`."""

    def rgb(value):
        if not value.startswith("#"):
            value = contrast_tool.resolve(tokens, tokens[value])
        return contrast_tool.to_rgb(value)

    return contrast_tool.ratio(rgb(fg), rgb(bg))


@pytest.mark.parametrize("surface", WORKSPACE + ("ac-primary-soft",))
@pytest.mark.parametrize("text", TEXTS)
def test_workspace_text_and_action_read_on_every_layer(text, surface):
    assert _ratio(_tokens(), text, surface) >= 4.5


@pytest.mark.parametrize("surface", WORKSPACE)
@pytest.mark.parametrize("token", ["ac-control-border", "id-edge", "ac-focus-ring"])
def test_control_borders_and_focus_reach_three_to_one(token, surface):
    assert _ratio(_tokens(), token, surface) >= 3


@pytest.mark.parametrize("fill", ["ac-primary", "ac-primary-hover"])
def test_white_reads_on_the_action(fill):
    assert _ratio(_tokens(), "#ffffff", fill) >= 4.5


def test_the_approved_surfaces():
    """Decisión del propietario: superficie `#F7F9FA`, controles blancos, aviso `#245C94`."""
    tokens = _tokens()

    assert tokens["ac-surface"].upper() == "#F7F9FA"
    assert tokens["ac-surface-raised"].upper() == "#FFFFFF"
    assert tokens["sev-advisory-text"].upper() == "#245C94"
    assert tokens["sev-advisory-text"].lower() != tokens["ac-primary"].lower()


@pytest.mark.parametrize("surface", WORKSPACE[:3])
@pytest.mark.parametrize("severity", SEVERITIES)
def test_severities_read_on_the_new_layers(severity, surface):
    assert _ratio(_tokens(), f"sev-{severity}-text", surface) >= 4.5


@pytest.mark.parametrize("severity", SEVERITIES)
def test_severities_read_on_their_chip(severity):
    tokens = _tokens()
    assert _ratio(tokens, f"sev-{severity}-text", f"sev-{severity}-bg") >= 4.5


@pytest.mark.parametrize(
    "surface", ["ac-shell-bg", "ac-shell-raised", "ac-shell-selected"]
)
@pytest.mark.parametrize("text", ["ac-shell-text", "ac-shell-muted", "ac-shell-focus"])
def test_shell_text_reads_on_every_shell_layer(text, surface):
    assert _ratio(_tokens(), text, surface) >= 4.5


@pytest.mark.parametrize(
    "surface", ["ac-shell-bg", "ac-shell-raised", "ac-shell-selected"]
)
@pytest.mark.parametrize("mark", ["ac-shell-accent", "ac-shell-edge"])
def test_shell_marks_reach_three_to_one(mark, surface):
    assert _ratio(_tokens(), mark, surface) >= 3


@pytest.mark.parametrize("surface", ["ac-bg", "ac-surface", "ac-surface-raised"])
def test_what_the_menu_actually_paints(surface):
    """Dentro del menú, los `--ac-*` reasignados se leen sobre las capas del shell."""
    tokens = _shell_tokens()

    for text in ("ac-text", "ac-text-secondary", "ac-text-muted"):
        assert _ratio(tokens, text, surface) >= 4.5, text
    for mark in ("ac-primary", "ac-control-border", "ac-focus-ring"):
        assert _ratio(tokens, mark, surface) >= 3, mark


@pytest.mark.parametrize("section", SECTIONS)
def test_section_edges_read_on_the_menu_block(section):
    assert _ratio(_shell_tokens(), f"id-sec-{section}", "ac-bg") >= 3


def test_menu_rows_are_grey_and_the_amber_marks_only_the_current_one():
    """Pedido del propietario: iconos de fila en gris claro; ámbar sólo en la fila actual."""
    shell, light = _shell_tokens(), _tokens()

    # `.sidebar .nav-icon`, el tinte al apuntar y el resto leen `--ac-primary`.
    assert contrast_tool.resolve(shell, shell["ac-primary"]) == light["ac-shell-muted"]
    icon = _body(f"{PREFIX} .sidebar a.active .nav-icon", SHELL)
    assert "color: var(--ac-shell-accent)" in icon
    active = _body(f"{PREFIX} .sidebar a.active", SHELL)
    assert "var(--ac-shell-selected)" in active
    assert "inset 3px 0 0 var(--ac-shell-accent)" in active
    assert "var(--ac-primary)" not in active
    assert _css(SHELL).count("var(--ac-shell-accent)") == 2
    assert _ratio(light, "ac-primary", "ac-shell-bg") < 3, "la acción no va en el shell"
    assert _ratio(light, "ac-shell-accent", "ac-surface") < 3, "ni el acento fuera"


def test_the_top_bar_is_shell_coloured():
    bar = _body(f"{PREFIX} .navbar.navy", SHELL)
    assert "background: var(--ac-shell-bg)" in bar
    assert "var(--ac-shell-focus)" in bar
    # El menú de la cuenta es claro: ahí el anillo vuelve a ser pizarra.
    menu = _body(f"{PREFIX} .navbar.navy .dropdown-menu", SHELL)
    assert "var(--ac-navy)" in menu
    assert _ratio(_tokens(), "ac-navy", "#ffffff") >= 3


def test_the_shell_sheet_prefixes_every_rule_and_only_declares_shell_tokens():
    """Sin el prefijo una regla empata en especificidad y la decide el orden de carga."""
    selectors = [s.strip() for s, _ in re.findall(r"([^{}]+)\{([^{}]*)\}", _css(SHELL))]

    assert selectors[0] == ":root"
    assert all(s.startswith(PREFIX) for s in selectors[1:]), selectors
    assert set(re.findall(r"(--[\w-]+)\s*:", _body(":root", SHELL))) == {
        f"--ac-shell-{name}"
        for name in ("bg raised selected text muted accent edge border focus".split())
    }


def test_the_shell_sheet_is_screen_only_loads_after_identity_and_stays_small():
    """`media="screen"`: no entra en la huella de los informes emitidos ni toca el papel."""
    base = (ROOT / "templates" / "base.html").read_text(encoding="utf-8")
    link = '{% static \'css/shell.css\' %}" media="screen"'

    assert base.index("css/identity.css") < base.index(link)
    assert len(SHELL.read_bytes().replace(b"\r\n", b"\n")) < 5 * 1024


@pytest.mark.parametrize("name", ["danger", "success"])
def test_bootstrap_red_and_green_text_read_on_the_grey_layers(name):
    """Línea base: «Archivar» daba 4,03:1 con el rojo de Bootstrap."""
    token = "sev-critical-text" if name == "danger" else "id-ok-text"
    button = _body(f"{PREFIX} .btn-outline-{name}", SHELL)
    text = _body(f"{PREFIX} .text-{name}", SHELL)

    assert f"--bs-btn-color: var(--{token})" in button
    assert f"var(--{token}) !important" in text
    for surface in ("ac-bg", "ac-surface"):
        assert _ratio(_tokens(), token, surface) >= 4.5
    assert _ratio(_tokens(), "#ffffff", token) >= 4.5  # el relleno al apuntar


def test_red_text_that_sits_on_the_grey_background_uses_the_severity_red():
    """El asterisco de campo obligatorio daba 4,34:1 sobre el fondo nuevo."""
    selector = (
        f"{PREFIX} :is(.requiredField .asteriskField, .kanban-due.is-overdue, "
        ".readiness-pct.is-below)"
    )
    assert "color: var(--sev-critical-text)" in _body(selector, SHELL)
    assert _ratio(_tokens(), "sev-critical-text", "ac-bg") >= 4.5
    assert _ratio(_tokens(), "ac-primary-hover", "ac-surface") >= 4.5  # `<code>`


def test_the_muted_dash_reads_on_the_critical_fill():
    """Línea base: el guion del panel sobre fondo rosado daba 4,21:1."""
    assert _ratio(_tokens(), "ac-text-muted", "sev-critical-bg") >= 4.5


def test_the_login_footer_reads_on_its_card():
    """Línea base: «Sistema interno» daba 3,84:1."""
    light = dict(contrast_tool.DECL.findall(_body(":root", LOGIN)))

    assert (
        _ratio(_tokens(), light["login-footer"], light["login-card-bg"].strip()) >= 4.5
    )
