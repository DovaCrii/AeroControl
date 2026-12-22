"""`LV-513`: volver de una ficha a su lista conserva filtro, orden y página.

Hoy (D1 de `docs/rediseno/sistema-visual.md`): `/operations/permissions/?status=approved&show=all`
→ ficha → miga «Permisos» → lista sin parámetros. La corrección es del lado del navegador
(`static/js/list-return.js`, `sessionStorage` por pestaña, clave por persona y ruta): el servidor sólo
carga el script donde corresponde y marca los botones «volver». Qué vigila este archivo:

- **Python**: el script se carga en una lista con fichas y en sus fichas, y **no** en el resto de las
  pantallas (los informes emitidos se comparan byte a byte con HTML que incluye `base.html`).
- **Node** (el repo no tiene otro modo de ejecutar JS): el comportamiento real del archivo sobre un
  DOM mínimo: guarda la consulta de su lista, la restituye en la miga y en los botones, no mezcla listas
  ni personas ni pestañas, no pisa un enlace que ya trae consulta, y con el almacenamiento bloqueado
  deja la miga limpia sin romper.
"""

import json
import shutil
import subprocess  # nosec B404 - se ejecuta node local con argumentos fijos del propio test
from datetime import date, timedelta
from pathlib import Path

import pytest
from django.urls import reverse

from apps.core.navigation import build_sidebar
from apps.core.testing import AllowEverything, login_as
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "list-return.js"
NODE = shutil.which("node")


# ── lo que decide el servidor ───────────────────────────────────────────────


def test_only_lists_with_a_detail_page_and_their_details_track_the_query():
    menu = build_sidebar(AllowEverything(), "permission-list")
    assert menu.tracks_list_state
    assert build_sidebar(AllowEverything(), "permission-detail").tracks_list_state
    # Un informe, el panel y una pantalla hija de una lista no la guardan ni la piden.
    for name in (
        "monthly-report",
        "dashboard",
        "permission-create",
        "permission-update",
    ):
        assert not build_sidebar(AllowEverything(), name).tracks_list_state, name


@pytest.fixture
def permit(db):
    center = CostCenter.objects.create(code="CC513", name="Faena")
    today = date(2026, 12, 1)
    return FlightPermission.objects.create(
        internal_folio="JEJ-513-1",
        cost_center=center,
        purpose="other",
        purpose_detail="Levantamiento",
        valid_from=today,
        valid_until=today + timedelta(days=30),
        location="Faena",
        status="requested",
    )


def _script_tag(body):
    return f"js/{SCRIPT}" in body


@pytest.mark.django_db
def test_the_script_and_the_back_buttons_are_only_where_they_are_needed(permit):
    client = login_as("view_flightpermission", "change_flightpermission")

    listing = client.get(
        reverse("permission-list") + "?status=approved"
    ).content.decode()
    detail = client.get(reverse("permission-detail", args=[permit.pk])).content.decode()

    assert _script_tag(listing)
    assert _script_tag(detail)
    # La miga y el «volver» de la ficha son los mismos enlaces que el menú: se les restituye la consulta.
    assert 'class="ac-breadcrumb' in detail
    assert 'href="' + reverse("permission-list") + '" data-list-back' in detail

    other = client.get(reverse("dashboard")).content.decode()
    assert not _script_tag(other)


@pytest.mark.django_db
def test_the_sidebar_entry_stays_a_clean_link(permit):
    """El menú lateral sigue llevando a la lista limpia: ningún enlace del menú se marca ni se reescribe."""
    client = login_as("view_flightpermission")
    body = client.get(reverse("permission-detail", args=[permit.pk])).content.decode()
    menu = body[body.index('<aside class="sidebar') : body.index("</aside>")]
    assert "data-list-back" not in menu
    assert f'href="{reverse("permission-list")}"' in menu


def test_the_script_has_no_inline_and_no_referrer_or_redirect_logic():
    source = (ROOT / "static" / "js" / SCRIPT).read_text(encoding="utf-8")
    for forbidden in (
        "document.referrer",
        "location.href =",
        "location.assign",
        "eval(",
    ):
        assert forbidden not in source, forbidden


# ── lo que hace el archivo, ejecutado ───────────────────────────────────────

HARNESS = r"""
const fs = require('fs');
const vm = require('vm');
const src = fs.readFileSync('static/js/list-return.js', 'utf8');

class Link {
  constructor(href, attrs) {
    this.url = new URL(href, 'http://app.test');
    this.attrs = attrs || {};
  }
  get origin() { return this.url.origin; }
  get pathname() { return this.url.pathname; }
  get search() { return this.url.search; }
  set search(v) { this.url.search = v; }
  get href() { return this.url.pathname + this.url.search; }
}

function makeStorage(shared, blocked) {
  return {
    getItem(k) { if (blocked) throw new Error('blocked'); return k in shared ? shared[k] : null; },
    setItem(k, v) { if (blocked) throw new Error('blocked'); shared[k] = String(v); },
    removeItem(k) { if (blocked) throw new Error('blocked'); delete shared[k]; },
  };
}

// Una "pestaña": una página cargada con su sessionStorage.
function load(page, store) {
  const bodyHandlers = {}, winHandlers = {};
  const loc = new URL(page.url, 'http://app.test');
  const links = (page.links || []).map(l => new Link(l.href));
  const crumbLinks = (page.crumbLinks || []).map(h => new Link(h));
  const backLinks = (page.back || []).map(h => new Link(h));
  const window = {
    location: loc,
    sessionStorage: store,
    addEventListener(n, f) { (winHandlers[n] = winHandlers[n] || []).push(f); },
  };
  const document = {
    body: { addEventListener(n, f) { (bodyHandlers[n] = bodyHandlers[n] || []).push(f); } },
    getElementById(id) {
      return id === 'command-palette' && page.user ? { dataset: { user: page.user } } : null;
    },
    querySelector(sel) {
      return sel === '.ac-breadcrumb' && page.ficha
        ? { querySelectorAll() { return crumbLinks; } } : null;
    },
    querySelectorAll(sel) { return sel === 'a[data-list-back]' ? backLinks : []; },
  };
  vm.runInNewContext(src, { window, document });
  return {
    crumb: crumbLinks.map(l => l.href),
    back: backLinks.map(l => l.href),
    navigate(url) { loc.href = new URL(url, 'http://app.test').href; },
    fire(name) {
      (bodyHandlers[name] || []).forEach(f => f());
      (winHandlers[name] || []).forEach(f => f());
    },
    state() { return { crumb: crumbLinks.map(l => l.href), back: backLinks.map(l => l.href) }; },
  };
}

const scenario = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = {};
const L = '/operations/permissions/';
const D = L + 'abc/';

// 1. lista filtrada → ficha: la miga y el botón recuperan la consulta.
{
  const store = {}; const s = makeStorage(store);
  load({ url: L + '?status=approved&show=all&sort=folio&page=2', user: '7' }, s);
  const f = load({ url: D, user: '7', ficha: true, crumbLinks: [L], back: [L] }, s);
  out.restored = f.state();
}
// 2. filtrar con htmx (la URL cambia sin recargar) se recuerda.
{
  const store = {}; const s = makeStorage(store);
  const list = load({ url: L, user: '7' }, s);
  list.navigate(L + '?q=dji');
  list.fire('htmx:pushedIntoHistory');
  out.htmx = load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, s).state();
  // y volver por el historial a la lista limpia la borra
  list.navigate(L);
  list.fire('popstate');
  out.afterClean = load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, s).state();
}
// 3. la lista limpia (menú lateral) borra lo guardado.
{
  const store = {}; const s = makeStorage(store);
  load({ url: L + '?status=approved', user: '7' }, s);
  load({ url: L, user: '7' }, s);
  out.cleared = load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, s).state();
}
// 4. no mezcla listas ni personas.
{
  const store = {}; const s = makeStorage(store);
  load({ url: '/registry/aircraft/?condition=ok', user: '7' }, s);
  out.otherList = load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, s).state();
  load({ url: L + '?status=approved', user: '7' }, s);
  out.otherUser = load({ url: D, user: '8', ficha: true, crumbLinks: [L] }, s).state();
  out.noUser = load({ url: D, ficha: true, crumbLinks: [L] }, s).state();
}
// 5. dos pestañas (dos sessionStorage) no se pisan.
{
  const a = makeStorage({}), b = makeStorage({});
  load({ url: L + '?status=approved', user: '7' }, a);
  load({ url: L + '?status=draft', user: '7' }, b);
  out.tabA = load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, a).state();
  out.tabB = load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, b).state();
}
// 6. un enlace que ya trae consulta (el `?back=` de aeronaves y operadores) no se toca.
{
  const store = {}; const s = makeStorage(store);
  load({ url: L + '?status=approved', user: '7' }, s);
  out.ownQuery = load({ url: D, user: '7', ficha: true, crumbLinks: [L], back: [L + '?q=propia'] }, s).state();
}
// 7. almacenamiento bloqueado: ni la lista ni la ficha lanzan, y la miga queda limpia.
{
  const s = makeStorage({}, true);
  load({ url: L + '?status=approved', user: '7' }, s);
  out.blocked = load({ url: D, user: '7', ficha: true, crumbLinks: [L], back: [L] }, s).state();
}
// 8. un valor guardado que no es una consulta no se aplica.
{
  for (const bad of ['//evil.test/', 'http://evil.test/?a=1', '?a=1#frag', '?a=1 b', '?' + 'x'.repeat(3000)]) {
    const store = { ['ac:list-return:7:' + L]: bad }; const s = makeStorage(store);
    (out.bad = out.bad || []).push(load({ url: D, user: '7', ficha: true, crumbLinks: [L] }, s).state().crumb[0]);
  }
}
process.stdout.write(JSON.stringify(out));
"""


@pytest.fixture(scope="module")
def run():
    if NODE is None:
        pytest.skip("node no está instalado")
    result = subprocess.run(  # nosec B603 B607 - node local, argumentos fijos del propio test
        [NODE, "-e", HARNESS],
        input=json.dumps({}),
        capture_output=True,
        text=True,
        cwd=ROOT,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


LIST = "/operations/permissions/"


def test_the_crumb_and_the_back_button_get_the_lists_filter_order_and_page(run):
    query = "?status=approved&show=all&sort=folio&page=2"
    assert run["restored"] == {"crumb": [LIST + query], "back": [LIST + query]}


def test_a_filter_applied_with_htmx_is_remembered_and_a_clean_list_forgets_it(run):
    assert run["htmx"]["crumb"] == [LIST + "?q=dji"]
    assert run["afterClean"]["crumb"] == [LIST]
    assert run["cleared"]["crumb"] == [LIST]


def test_lists_people_and_tabs_do_not_mix(run):
    assert run["otherList"]["crumb"] == [LIST]
    assert run["otherUser"]["crumb"] == [LIST]
    assert run["noUser"]["crumb"] == [LIST]
    assert run["tabA"]["crumb"] == [LIST + "?status=approved"]
    assert run["tabB"]["crumb"] == [LIST + "?status=draft"]


def test_a_link_that_already_carries_a_query_is_left_alone(run):
    assert run["ownQuery"]["crumb"] == [LIST + "?status=approved"]
    assert run["ownQuery"]["back"] == [LIST + "?q=propia"]


def test_blocked_storage_leaves_the_clean_link_and_does_not_throw(run):
    assert run["blocked"] == {"crumb": [LIST], "back": [LIST]}


def test_a_stored_value_that_is_not_a_query_string_is_never_applied(run):
    assert run["bad"] == [LIST] * 5
