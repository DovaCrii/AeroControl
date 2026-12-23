"""LV-525: el diseño 3 sin choques de texto (R9, R10) y el diseño 4 sin hojas medio vacías.

Se mide en Edge sin cabeza sobre el HTML real, con 12 y con 20 faenas ficticias
(`layout3_case`). Las huellas de los congelados siguen en `test_lv473_layout3_views.py`.
"""

import html as htmllib
import json
import re
from pathlib import Path

import pytest

from apps.reporting import layout3_case
from apps.reporting.builder import LAYOUT
from apps.reporting.summary import executive_summary_v3
from apps.reporting.test_lv378_summary_coverage_v2 import _edge, _run_edge
from apps.reporting.test_lv464_fleet_templates import login, render
from apps.reporting.test_lv475_legibility import inline_css, small_text
from apps.reporting.views import MonthlyReportView

pytestmark = pytest.mark.django_db

CASES = {"12": layout3_case.prototype_payload, "20": layout3_case.heavy_payload}
#: Un período con el plan como Anexo B (`REPORT_PLAN_ANNEX_FROM`): el orden de hojas que
#: llevan los informes nuevos.
ANNEX_PERIOD = "2026-12"

PROBE = r"""
<script>
window.addEventListener('load', function () {
  function box(e) { return e.getBoundingClientRect(); }
  function hit(a, b) {
    return a.left < b.right - 0.5 && b.left < a.right - 0.5
      && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
  }
  var out = {spill: [], labels: [], halo: [], code: 0};
  document.querySelectorAll('.rpt3-barline').forEach(function (line) {
    var cell = box(line.parentElement);
    var limit = cell.right - parseFloat(getComputedStyle(line.parentElement).paddingRight);
    line.querySelectorAll('*').forEach(function (e) {
      if (box(e).right > limit + 0.5) out.spill.push('barline ' + e.textContent);
    });
  });
  document.querySelectorAll('.rpt3-act .rpt-pending').forEach(function (e) {
    var cell = e.parentElement;
    var limit = box(cell).right - parseFloat(getComputedStyle(cell).paddingRight);
    if (box(e).right > limit + 0.5) out.spill.push('pending');
  });
  document.querySelectorAll('svg.rpt2-strip').forEach(function (svg) {
    var labels = [].slice.call(svg.querySelectorAll('.rpt2-label-svg'));
    labels.forEach(function (a, i) {
      out.halo.push(parseFloat(getComputedStyle(a).strokeWidth));
      labels.slice(i + 1).forEach(function (b) {
        var r = box(a), s = box(b);
        /* La caja del texto incluye el interlineado: se mira el centro vertical. */
        if (hit(r, s) && Math.abs(r.top - s.top) < 8) out.labels.push(a.textContent + '/' + b.textContent);
      });
    });
  });
  document.querySelectorAll('.rpt-pending-row').forEach(function (e) {
    if (getComputedStyle(e).display !== 'none') out.code += 1;
  });
  var pre = document.createElement('pre');
  pre.id = 'probe-out';
  pre.textContent = JSON.stringify(out);
  document.body.appendChild(pre);
});
</script>
"""


def payload(case, layout, period=None):
    data = CASES[case]()
    if period:
        data["meta"]["period"] = period
    data["meta"]["layout"] = layout
    return data


def collisions(html, directory):
    page = inline_css(html).replace("</body>", PROBE + "</body>")
    source = Path(directory) / "collisions.html"
    source.write_text(page, encoding="utf-8")
    output = _run_edge(
        lambda attempt: [
            _edge(),
            "--headless=new",
            "--disable-gpu",
            f"--user-data-dir={Path(directory) / f'collisions-profile-{attempt}'}",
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
    return json.loads(htmllib.unescape(found.group(1)))


@pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome")
@pytest.mark.parametrize("layout", [3, 4])
@pytest.mark.parametrize("case", sorted(CASES))
def test_no_text_collides(client, tmp_path, case, layout):
    login(client)
    found = collisions(render(client, payload(case, layout)).content.decode(), tmp_path)

    assert not found["spill"], found["spill"]
    assert not found["labels"], found["labels"]
    assert found["halo"] and min(found["halo"]) >= 8  # tapa las guías punteadas
    assert found["code"] == 0  # «(LV-227)» no se imprime


@pytest.mark.skipif(_edge() is None, reason="sin Edge/Chrome")
@pytest.mark.parametrize("period", [None, ANNEX_PERIOD])
@pytest.mark.parametrize("case", sorted(CASES))
def test_layout_four_clips_nothing_and_keeps_the_minimum_size(
    client, tmp_path, case, period
):
    login(client)
    small, pages, broken = small_text(
        render(client, payload(case, 4, period)).content.decode(), tmp_path
    )

    assert not small, small
    assert not broken, broken
    assert all(page["bodyH"] <= 0 for page in pages), pages
    assert all(page["slack"] > 5 for page in pages[1:]), pages
    assert not any(page["wide"] for page in pages), pages


def test_new_reports_are_emitted_with_layout_four():
    assert LAYOUT >= 4


@pytest.mark.parametrize("period", [None, ANNEX_PERIOD])
def test_layout_four_saves_a_sheet_with_twenty_sites_and_never_adds_one(period):
    pages = {
        (case, layout): MonthlyReportView._sheets(payload(case, layout, period))[
            "total_pages"
        ]
        for case in CASES
        for layout in (3, 4)
    }

    assert pages["12", 4] <= pages["12", 3], pages
    assert pages["20", 4] < pages["20", 3], pages


@pytest.mark.parametrize("case", sorted(CASES))
def test_layout_four_keeps_every_block_and_numbers_the_sheets(client, case):
    login(client)
    response = render(client, payload(case, 4))
    context = response.context
    html = response.content.decode()
    total = context["total_pages"]

    assert html.count('<div class="rpt-page') == total
    for number in range(1, total + 1):
        assert f"Página {number} de {total}" in html
    # Cada permiso del anexo sigue una sola vez, y las acciones de la sección 2 completas.
    listed = [row["folio"] for s in context["roster_sheets"] for row in s["rows"]]
    assert sorted(listed) == sorted(p["folio"] for p in payload(case, 4)["permits"])
    assert html.count('class="rpt4-note"') >= 3


def test_layout_four_lists_more_actions_only_when_they_fit():
    data = payload("20", 4)
    free = executive_summary_v3(data, [])
    full = executive_summary_v3(
        data, [{"severity": "critical", "title": "T" * 80, "text": "x " * 90}] * 5
    )

    assert len(free["actions"]) == 10
    assert len(full["actions"]) == 5
    assert len(executive_summary_v3(payload("20", 3), [])["actions"]) == 5
