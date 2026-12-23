"""LV-518: los formularios se recorren y se corrigen con el teclado.

El recorrido con Tab se midió en Edge; aquí se vigila lo que lo sostiene: el resumen de errores en
las páginas de formulario, y que cada enlace y el modal lleven el foco al campo (con Node).
"""

import shutil
import subprocess  # nosec B404 - se ejecuta node local con argumentos fijos del propio test
from pathlib import Path

import pytest
from django.urls import reverse

ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
APP_JS = ROOT / "static/js/app.js"


@pytest.mark.parametrize(
    "name",
    [
        "compliance/document_bulk_form.html",
        "compliance/document_form.html",
        "generic/form.html",
        "operations/notam_review_form.html",
        "operations/permission_form.html",
        "registration/password_change_form.html",
        "registry/costcenter_form.html",
        "reporting/early_freeze_form.html",
    ],
)
def test_full_page_forms_draw_the_error_summary(name):
    template = (ROOT / "templates" / name).read_text(encoding="utf-8")
    assert '{% include "generic/_form_errors.html" %}' in template


def test_the_cost_center_form_says_it_was_not_saved(admin_client):
    html = admin_client.post(reverse("costcenter-create"), {}).content.decode()

    assert 'id="form-error-summary"' in html
    assert 'href="#id_code"' in html


def test_a_checkbox_group_gets_a_usable_link(admin_client):
    """Un grupo de casillas no tiene `id_for_label`: el enlace quedaba en `#`."""
    html = admin_client.post(reverse("permission-create"), {}).content.decode()

    summary = html.split('id="form-error-summary"', 1)[1].split("</ul>", 1)[0]
    assert 'href="#id_operators"' in summary
    assert 'href="#"' not in summary


_HARNESS = r"""
const fs = require('fs'); const vm = require('vm');
const src = fs.readFileSync(process.argv[1], 'utf8');
const block = src.slice(src.indexOf('/* LV-318 y LV-518'));
const listeners = {}; const log = [];
const box = { open: false, parentElement: { closest: () => null } };
const control = { matches: () => true, closest: () => box, focus: () => log.push('control') };
const group = { matches: () => false, querySelector: () => control };
const summary = { closest: () => null, focus: () => log.push('summary') };
const link = { hash: '#id_operators',
  closest: () => ({ querySelector: (s) => (s === '[name="operators"]' ? group : null) }) };
const document = {
  getElementById: (id) => (id === 'form-error-summary' ? summary : null),
  addEventListener: (type, fn) => { listeners[type] = fn; },
};
vm.runInNewContext(block, { document });
listeners.click({ target: { closest: () => link }, preventDefault: () => log.push('prevented') });
console.log(log.join(), box.open);
"""


@pytest.mark.skipif(NODE is None, reason="node no está instalado")
def test_the_summary_takes_focus_and_each_link_reaches_its_field():
    result = subprocess.run(  # nosec B603 B607 - node local, argumentos fijos del propio test
        [NODE, "-e", _HARNESS, str(APP_JS)],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert result.stdout.strip() == "summary,prevented,control true"


def test_the_modal_focuses_a_visible_field():
    js = APP_JS.read_text(encoding="utf-8")
    assert 'MODAL_FIELDS = \'input:not([type="hidden"])' in js
    assert "content.querySelector(MODAL_FIELDS)" in js
