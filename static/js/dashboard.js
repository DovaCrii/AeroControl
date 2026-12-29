// Dashboard charts. Extracted from inline <script> blocks in dashboard/index.html
// so the page carries no inline JavaScript (MASTER_PLAN V.10). Reads the figures
// from the #chart-data json_script and each chart's translated series label from
// the canvas element's data-label attribute. Loads after the deferred Chart.js
// vendor bundle.
// LV-522: filtro de «Requiere atención». Las pestañas nacen `hidden`; sin este script no existen y se
// ven todas las filas. Son botones (teclado: Tab, Enter y Espacio); `aria-pressed` dice cuál está activa.
(function () {
  var bar = document.querySelector('[data-attention-filters]');
  var rows = document.querySelectorAll('.pn-row[data-group]');
  if (!bar || !rows.length) return;
  bar.hidden = false;
  var buttons = bar.querySelectorAll('[data-attention-filter]');
  buttons.forEach(function (button) {
    button.addEventListener('click', function () {
      var wanted = button.getAttribute('data-attention-filter');
      buttons.forEach(function (other) {
        other.setAttribute('aria-pressed', other === button ? 'true' : 'false');
      });
      rows.forEach(function (row) {
        row.hidden = wanted !== 'all' && row.getAttribute('data-group') !== wanted;
      });
    });
  });
})();

(function () {
  var dataNode = document.getElementById('chart-data');
  if (!dataNode || typeof Chart === 'undefined') return;
  var chartData = JSON.parse(dataNode.textContent);

  function labelFor(id) {
    var el = document.getElementById(id);
    return el ? el.dataset.label || '' : '';
  }

  var palette = ['#172737', '#00708a', '#B4471F', '#9A5B12', '#1F7A6E', '#5B3FD0', '#C22835', '#3A6A8C'];
  var textColor = getComputedStyle(document.body).color;
  var charts = [];
  // LV-109: a chart is built only when **both** halves are there -- its data and
  // its canvas. The panel kept building two charts LV-89 had already removed
  // from the template, and Chart.js throwing on the missing canvas took down
  // every chart declared after it: the two that *were* on the page never
  // appeared, so the panel showed two empty boxes and two console errors on
  // every load. The comment below already described this exact failure for
  // missing **data**; this is its other half, and the half that actually bit.
  function build(id, data, config) {
    var canvas = document.getElementById(id);
    if (!canvas || !data || !data.length) return;
    charts.push(new Chart(canvas, config));
  }

  // LV-89 replaced "Aircraft by status" and "Permissions by status" with the
  // three-indicator strip; their canvases are gone from the template, so no
  // chart is declared for them here either. LV-237 finally took the two series
  // out of the view as well: they were still being aggregated and shipped inside
  // `chart-data` on every login for nobody to read, held up by a test that used
  // `permissions_by_status` as evidence of the cost-centre filter. That test now
  // reads `readiness` instead -- a figure the page actually draws.

  // LV-310: "Maintenance by Type" (doughnut) is gone -- "Próximas mantenciones"
  // replaces it with a list. Its canvas and its series left together, as LV-109
  // requires: a chart is built only when both halves exist.

  // LV-78/LV-89: "Tasks per Stage" removed with the Kanban board's retirement.
  // The view no longer sends `tasks_by_stage`, so reading it here would throw on
  // `.length` and take every chart below it down with the same script.

  // ── Monthly Flights (line) ──
  var flightData = chartData.monthly_flights;
  build('chart-monthly-flights', flightData, {
      type: 'line',
      data: {
        labels: flightData.map(function (d) { return d.month ? new Date(d.month).toLocaleString('default', { month: 'short', year: '2-digit' }) : ''; }),
        datasets: [{
          label: labelFor('chart-monthly-flights'),
          data: flightData.map(function (d) { return d.count; }),
          borderColor: palette[1],
          backgroundColor: palette[1] + '26',
          fill: true,
          tension: 0.3,
          pointBackgroundColor: palette[1],
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { labels: { color: textColor } } },
        scales: { y: { beginAtZero: true, ticks: { color: textColor } }, x: { ticks: { color: textColor } } }
      }
  });
})();
