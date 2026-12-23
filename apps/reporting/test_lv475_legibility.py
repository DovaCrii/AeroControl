"""LV-475: ninguna letra impresa del diseño 3 baja de 11,3 px, y las brechas de lectura.

Dos guardianes del mínimo: uno estático (cada `font-size` de `report-a4-v3.css`) y otro
medido en Edge sin cabeza sobre el HTML real de las hojas (el tamaño calculado de cada nodo de
texto, así también se atrapa lo que llega de `report-a4.css` / `report-a4-v2.css`, que no se
tocan, y que el CSS del diseño 3 tiene que subir).
"""

import json
import re
from pathlib import Path

import pytest

from apps.reporting import layout3_case
from apps.reporting.test_lv378_summary_coverage_v2 import ROOT, _edge, _run_edge
from apps.reporting.test_lv464_fleet_templates import login, render

MIN_PX = 11.3
V3_CSS = ROOT / "static" / "css" / "report-a4-v3.css"

PROBE = """
<script>
window.addEventListener('load', function () {
  var small = [], seen = {};
  var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    var node = walker.currentNode;
    if (!node.nodeValue.trim()) continue;
    var el = node.parentElement;
    if (!el.closest('.rpt-page') || el.closest('script, style, noscript')) continue;
    var cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    var size = parseFloat(cs.fontSize);
    if (size < %s) {
      var key = el.className + '|' + size;
      if (seen[key]) continue;
      seen[key] = 1;
      small.push({cls: String(el.className), tag: el.tagName, size: size,
                  text: node.nodeValue.trim().slice(0, 40)});
    }
  }
  var broken = [];
  var dateRe = /\d{2}-\d{2}(?:-\d{4})?(?: [\u2192\u00b7] \d{2}-\d{2}(?:-\d{4})?)?(?: \u00b7 \d+ d\b)?/g;
  var texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    var tn = texts.currentNode, m;
    if (!tn.parentElement.closest('.rpt-page') || tn.parentElement.closest('script, style')) continue;
    dateRe.lastIndex = 0;
    while ((m = dateRe.exec(tn.nodeValue))) {
      var range = document.createRange();
      range.setStart(tn, m.index);
      range.setEnd(tn, m.index + m[0].length);
      var tops = {};
      Array.prototype.forEach.call(range.getClientRects(), function (r) {
        if (r.width > 0) tops[Math.round(r.top / 4)] = 1;
      });
      if (Object.keys(tops).length > 1) {
        broken.push({text: m[0], cls: String(tn.parentElement.className)});
      }
    }
  }
  var pages = [];
  document.querySelectorAll('.rpt-page').forEach(function (page, i) {
    var body = page.querySelector('.rpt-body');
    var limit = body ? body.getBoundingClientRect().bottom : page.getBoundingClientRect().bottom;
    var low = 0, wide = [];
    (body || page).querySelectorAll('*').forEach(function (el) {
      var r = el.getBoundingClientRect();
      if (r.height && r.bottom > low) low = r.bottom;
      var cs = getComputedStyle(el);
      if (cs.overflow !== 'visible' && cs.textOverflow !== 'ellipsis'
          && el.scrollWidth > el.clientWidth + 1) wide.push(String(el.className));
    });
    pages.push({page: i + 1, slack: Math.round((limit - low) * 10) / 10,
                bodyH: body ? body.scrollHeight - body.clientHeight : 0, wide: wide});
  });
  var out = document.createElement('pre');
  out.id = 'probe-out';
  out.textContent = JSON.stringify({small: small, pages: pages, broken: broken});
  document.body.appendChild(out);
});
</script>
"""


def inline_css(html):
    def inline(match):
        href = re.search(r'href="([^"]+)"', match.group(0)).group(1)
        path = ROOT / "static" / href.split("/static/", 1)[1].split("?")[0]
        return f"<style>{path.read_text(encoding='utf-8')}</style>"

    page = re.sub(r'<link[^>]*rel="stylesheet"[^>]*>', inline, html)
    return re.sub(r"<script\b[^>]*>.*?</script>", "", page, flags=re.S)


def small_text(html, directory):
    """`(pequeños, hojas, fechas partidas)`: los nodos de texto con letra calculada menor al
    mínimo, el espacio libre de cada hoja y las fechas que el navegador parte en dos renglones."""
    page = inline_css(html).replace("</body>", (PROBE % MIN_PX) + "</body>")
    source = Path(directory) / "probe.html"
    source.write_text(page, encoding="utf-8")
    output = _run_edge(
        lambda attempt: [
            _edge(),
            "--headless=new",
            "--disable-gpu",
            f"--user-data-dir={Path(directory) / f'probe-profile-{attempt}'}",
            "--virtual-time-budget=2000",
            "--dump-dom",
            source.as_uri(),
        ],
        timeout=300,
        source=source,
        capture=True,
    )
    dom = output.decode("utf-8", "replace")
    found = re.search(r'<pre id="probe-out">(.*?)</pre>', dom, re.S)
    assert found, "la sonda no corrió"
    import html as htmllib

    result = json.loads(htmllib.unescape(found.group(1)))
    return result["small"], result["pages"], result["broken"]


def font_sizes(css):
    return [
        (float(m.group(1)), m.start())
        for m in re.finditer(r"font-size:\s*([\d.]+)px", css)
    ]


def test_every_font_size_declared_in_the_v3_stylesheet_is_legible():
    css = V3_CSS.read_text("utf-8")
    low = [
        (size, css[:at].count("\n") + 1)
        for size, at in font_sizes(css)
        if size < MIN_PX
    ]
    assert not low, (
        f"letra menor a {MIN_PX}px en report-a4-v3.css (tamaño, línea): {low}"
    )


@pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome")
@pytest.mark.parametrize("variant", ["proto", "heavy"])
def test_no_printed_text_in_layout_3_is_below_the_minimum(
    client, db, tmp_path, variant
):
    login(client)
    data = (
        layout3_case.prototype_payload()
        if variant == "proto"
        else layout3_case.heavy_payload()
    )
    small, pages, broken = small_text(render(client, data).content.decode(), tmp_path)
    print("PAGES", pages)
    for s in small:
        print("SMALL {cls!r:40} {tag:7} {size:5} {text}".format(**s))
    print("BROKEN", broken)
    assert not small, small
    assert not broken, broken
    # Con la letra más grande ninguna hoja desborda su cuerpo (`overflow: hidden` recortaría en
    # silencio) y todas dejan aire sobre el pie; la portada no tiene `.rpt-body`.
    assert all(page["bodyH"] <= 0 for page in pages), pages
    assert all(page["slack"] > 20 for page in pages[1:]), pages
    assert not any(page["wide"] for page in pages), pages


# -- «continúa en la página siguiente», el ○ del anexo y su columna «Estado» ----------------------

MORE = "Continúa en la página siguiente"


def _expected_marks(context):
    marks = sum(
        1
        for key in ("hab_sheets", "fleet_sheets")
        for sheet in context[key]
        for run in sheet["runs"]
        if run.get("continues")
    )
    return marks + sum(
        1 for sheet in context["roster_sheets"] if sheet["index"] < sheet["of"]
    )


@pytest.mark.parametrize("variant", ["proto", "heavy"])
def test_a_table_that_splits_between_sheets_says_it_continues(client, db, variant):
    login(client)
    data = (
        layout3_case.prototype_payload()
        if variant == "proto"
        else layout3_case.heavy_payload()
    )
    response = render(client, data)
    html = response.content.decode()
    expected = _expected_marks(response.context)

    assert html.count(MORE) == expected
    if variant == "heavy":
        assert expected >= 1, (
            "el caso pesado ya no parte ninguna tabla: la prueba no mide"
        )


def test_only_the_run_that_the_next_sheet_picks_up_is_marked():
    from apps.reporting.pagination import hab_sheets
    from apps.reporting.fleet_sheet import habilitation_blocks

    sheets = hab_sheets(habilitation_blocks(layout3_case.heavy_payload()), first_page=3)

    for sheet, following in zip(sheets, sheets[1:]):
        last, first = sheet["runs"][-1], following["runs"][0]
        assert last["continues"] == (
            first["continued"] and first["kind"] == last["kind"]
        )
        assert all("continues" not in run for run in sheet["runs"][:-1])
    assert "continues" not in sheets[-1]["runs"][-1]


@pytest.mark.parametrize("extras", [True, False])
def test_the_roster_note_about_the_circle_only_appears_with_a_flagged_row(
    client, db, extras
):
    login(client)
    response = render(client, layout3_case.prototype_payload(extras=extras))
    html = response.content.decode()
    note = "○ junto al CC: faena sin operación"

    assert ('title="Sin operación">○' in html) is extras
    assert (note in html) is extras
    assert [s["has_outside"] for s in response.context["roster_sheets"]] == [extras]


def test_every_permit_in_the_roster_says_its_state(client, db):
    login(client)
    response = render(client, layout3_case.prototype_payload())
    html = response.content.decode()
    table = html[html.index("rpt3-roster") :]

    assert "<div>Estado</div>" in table
    for word in ("Vigente", "En trámite", "Vencido"):
        assert word in table
    assert (
        table.count('class="rpt3-nw"') == response.context["roster_sheets"][0]["total"]
    )
