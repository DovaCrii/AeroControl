// LV-419 (UX T10): estado de carga y de error de htmx, global.
//
// Antes, una búsqueda en vivo sólo decía "Buscando…" y, si el servidor
// respondía 500, la tabla vieja se quedaba en pantalla sin aviso alguno: se
// leía como "no hay resultados nuevos". Acá se hacen dos cosas, ambas fuera del
// camino de la respuesta (nada de esto puede impedir un swap):
//
//  * Mientras dura la petición, el destino lleva `aria-busy="true"` y la clase
//    `.is-loading` (ver `htmx-state.css`). Se cuenta por elemento porque la
//    búsqueda en vivo dispara una petición nueva antes de que termine la
//    anterior: sin contador, la primera en terminar apagaría el estado de la
//    segunda.
//  * Si la petición falla (error HTTP no manejado, red caída, tiempo agotado) se
//    escribe un mensaje en la región viva `#htmx-status` de `base.html`. El
//    texto viene del atributo `data-error-label` de esa región, ya traducido por
//    la plantilla: este archivo no lleva texto visible. El 422 de los
//    formularios inválidos NO pasa por acá: `app.js` lo marca `isError = false`
//    y se pinta como formulario con errores.
(function () {
  'use strict';

  var pending = new WeakMap();
  var clearTimer = null;
  var HIDE_AFTER_MS = 10000;

  function mark(target) {
    if (!target || !target.setAttribute) return;
    pending.set(target, (pending.get(target) || 0) + 1);
    target.setAttribute('aria-busy', 'true');
    target.classList.add('is-loading');
  }

  function unmark(target) {
    if (!target || !target.removeAttribute) return;
    var left = (pending.get(target) || 1) - 1;
    if (left > 0) {
      pending.set(target, left);
      return;
    }
    pending.delete(target);
    target.removeAttribute('aria-busy');
    target.classList.remove('is-loading');
  }

  // LV-519: sin permiso (403) se dice tal cual y no se ofrece reintentar. Si falla una
  // lectura (GET) hay botón «Reintentar»; un envío no se repite solo. En el cuadro emergente el
  // aviso va dentro (la región de la página queda detrás) y un envío fallido conserva lo escrito.
  function retryButton(label, detail) {
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-sm btn-outline-secondary ms-2';
    button.textContent = label;
    button.addEventListener('click', function () {
      var options = { target: detail.target };
      if (detail.elt && document.body.contains(detail.elt)) options.source = detail.elt;
      window.htmx.ajax('GET', detail.requestConfig.path, options);
    });
    return button;
  }

  function modalBox(target, verb) {
    var box = target.querySelector('[data-htmx-error]');
    if (box && verb !== 'get') return box;
    box = document.createElement('div');
    box.className = 'alert alert-danger';
    box.setAttribute('role', 'alert');
    box.setAttribute('data-htmx-error', '');
    // Una lectura fallida deja «Cargando…» puesto: se reemplaza.
    if (verb === 'get') target.textContent = '';
    target.insertBefore(box, target.firstChild);
    return box;
  }

  function announceError(event) {
    var region = document.getElementById('htmx-status');
    if (!region) return;
    var detail = event.detail || {};
    var config = detail.requestConfig || {};
    var denied = !!detail.xhr && detail.xhr.status === 403;
    var inModal = !!detail.target && detail.target.id === 'modal-content';
    var label = (denied && region.dataset.deniedLabel) ||
      (inModal && region.dataset.loadLabel) || region.dataset.errorLabel;
    if (!label) return;
    var retry = !denied && config.verb === 'get' && config.path && region.dataset.retryLabel;
    var box = inModal ? modalBox(detail.target, config.verb) : region;
    // Vaciar y volver a escribir: un lector de pantalla no repite un texto que
    // no cambió, y el segundo fallo seguido también hay que anunciarlo.
    box.textContent = '';
    window.setTimeout(function () {
      box.textContent = label;
      if (retry) box.appendChild(retryButton(retry, detail));
    }, 50);
    window.clearTimeout(clearTimer);
    // Con un botón el aviso no se borra solo: quien usa teclado no alcanzaría.
    if (!retry && !inModal) {
      clearTimer = window.setTimeout(function () {
        region.textContent = '';
      }, HIDE_AFTER_MS);
    }
  }

  document.body.addEventListener('htmx:beforeRequest', function (event) {
    var region = document.getElementById('htmx-status');
    if (region) region.textContent = '';
    mark(event.detail.target);
  });
  document.body.addEventListener('htmx:afterRequest', function (event) {
    unmark(event.detail.target);
  });
  document.body.addEventListener('htmx:sendAbort', function (event) {
    unmark(event.detail.target);
  });
  document.body.addEventListener('htmx:responseError', announceError);
  document.body.addEventListener('htmx:sendError', announceError);
  document.body.addEventListener('htmx:timeout', announceError);
})();
