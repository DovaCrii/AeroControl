"""LV-519: un caso de cada estado (error y sin acceso) con la siguiente acción a la vista.

El vacío (nada aún o filtro sin resultados) ya lo vigilan las pruebas de las listas, y la carga
la de `LV-419`.
"""

import shutil
import subprocess  # nosec B404 - se ejecuta node local con argumentos fijos del propio test
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.urls import reverse
from django.utils import translation
from django.views.defaults import server_error

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
JS = ROOT / "static/js/htmx-state.js"


@pytest.fixture
def plain_user_client(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("lv519", password="x"))
    return client


@pytest.mark.parametrize("name", ["403.html", "404.html", "500.html"])
def test_error_pages_render_without_request_nor_base(name):
    """Sin `request` no corre ningún context processor: así no puede fallar por la base."""
    with translation.override("es"):
        html = render_to_string(name)
    assert "Ir al panel" in html
    assert 'id="sidebar"' not in html


def test_no_access_says_so_and_offers_a_way_out(plain_user_client):
    with translation.override("es"):
        response = plain_user_client.get(reverse("aircraft-list"))
    assert response.status_code == 403
    html = response.content.decode()
    assert "No tiene acceso a esta página" in html
    assert 'href="/">Ir al panel' in html


def test_a_missing_page_offers_a_way_out(plain_user_client):
    with translation.override("es"):
        response = plain_user_client.get("/nowhere-at-all/")
    assert response.status_code == 404
    assert "Ir al panel" in response.content.decode()


def test_a_server_error_offers_retry():
    with translation.override("es"):
        response = server_error(RequestFactory().get("/"))
    assert response.status_code == 500
    html = response.content.decode()
    assert 'href="">Volver a intentarlo' in html and "Ir al panel" in html


_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
const [status, verb] = process.argv.slice(2);
const listeners = {}; const calls = [];
const node = () => ({ children: [], textContent: '', appendChild(c) { this.children.push(c); },
  addEventListener(type, fn) { this[type] = fn; }, setAttribute() {}, removeAttribute() {},
  classList: { add() {}, remove() {} } });
const region = node();
region.dataset = { errorLabel: 'failed', deniedLabel: 'denied', retryLabel: 'Retry' };
const document = { getElementById: () => region, createElement: node,
  body: { addEventListener: (type, fn) => { listeners[type] = fn; }, contains: () => false } };
const window = { setTimeout: (fn, ms) => { if (ms === 50) fn(); }, clearTimeout: () => {},
  htmx: { ajax: (v, path) => calls.push(v + ' ' + path) } };
vm.runInNewContext(src, { document, window, WeakMap });
listeners['htmx:responseError']({ detail: { xhr: { status: Number(status) }, target: node(),
  requestConfig: { verb, path: '/list/' } } });
region.children.forEach((b) => b.click());
console.log([region.textContent, region.children.length, calls.join()].join('|'));
"""


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
@pytest.mark.parametrize(
    ("status", "verb", "expected"),
    [
        ("500", "get", "failed|1|GET /list/"),
        ("500", "post", "failed|0|"),
        ("403", "get", "denied|0|"),
    ],
)
def test_a_failed_request_says_what_happened(status, verb, expected):
    result = subprocess.run(  # nosec B603 B607 - node local, argumentos fijos del propio test
        [NODE, "-e", _HARNESS, str(JS), status, verb],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert result.stdout.strip() == expected
