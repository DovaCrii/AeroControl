// LV-663: resumen lateral de un formulario `.fx-form`: marca cada sección con
// obligatorios vacíos o con errores del servidor. Nunca dice «válido»: eso lo
// decide el servidor. Sin texto propio (rótulos en `data-*`) y sin JS inline.
(function () {
  'use strict';

  function isEmpty(field) {
    if (field.disabled) return false;
    if (field.type === 'checkbox' || field.type === 'radio') return !field.checked;
    return !String(field.value).trim();
  }

  function isMissing(section) {
    var plain = Array.prototype.some.call(
      section.querySelectorAll('input[required], select[required], textarea[required]'),
      isEmpty
    );
    // Los rosters no usan `required` en sus casillas: se piden al menos una.
    return (
      plain ||
      Array.prototype.some.call(
        section.querySelectorAll('[data-roster-required]'),
        function (roster) {
          return !roster.querySelector('input[type="checkbox"][name]:checked');
        }
      )
    );
  }

  function fill(template, n) {
    return (template || '').replace('{n}', n);
  }

  // Cuántos hay elegidos en un roster y cuántos de ellos están vencidos.
  function paintCount(form, node) {
    var chosen = Array.prototype.slice.call(
      form.querySelectorAll('input[name="' + node.dataset.fxCount + '"]:checked')
    );
    var expired = chosen.filter(function (box) {
      var item = box.closest('[data-roster-item]');
      return item && item.dataset.rosterExpired;
    }).length;
    var text = fill(
      chosen.length === 1 ? node.dataset.one : node.dataset.many,
      chosen.length
    );
    if (expired) text += ' · ' + fill(node.dataset.expired, expired);
    node.textContent = text;
  }

  function setUp(summary) {
    var form = summary.closest('form');
    if (!form) return;
    var rows = Array.prototype.map.call(
      summary.querySelectorAll('li'),
      function (row) {
        var link = row.querySelector('a');
        return {
          link: link,
          state: row.querySelector('[data-fx-state]'),
          section: document.getElementById(link.hash.slice(1)),
        };
      }
    );

    var counts = summary.querySelectorAll('[data-fx-count]');

    function paint() {
      Array.prototype.forEach.call(counts, function (node) {
        paintCount(form, node);
      });
      rows.forEach(function (row) {
        if (!row.section || !row.state) return;
        var kind = '';
        if (row.section.querySelector('.is-invalid, .invalid-feedback')) kind = 'error';
        else if (isMissing(row.section)) kind = 'missing';
        row.state.setAttribute('data-fx-state', kind);
        row.state.textContent =
          kind === 'error'
            ? summary.dataset.fxErrorLabel
            : kind === 'missing'
              ? summary.dataset.fxMissingLabel
              : '';
      });
    }

    summary.addEventListener('click', function (event) {
      var link = event.target.closest('li a');
      if (!link) return;
      var section = document.getElementById(link.hash.slice(1));
      if (section && section.tagName === 'DETAILS') section.open = true;
    });
    form.addEventListener('input', paint);
    form.addEventListener('change', paint);
    paint();
  }

  function init() {
    document.querySelectorAll('[data-fx-summary]').forEach(setUp);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
