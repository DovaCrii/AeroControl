// LV-513: volver de una ficha a su lista conserva filtro, orden y página.
//
// Dos papeles, según la página:
//  * Una LISTA con fichas guarda su cadena de consulta (`?status=…&page=2`) cada vez que cambia: al
//    cargar, al filtrar o paginar con htmx (la URL cambia sin recargar) y al volver por el historial.
//    Una lista sin consulta borra lo guardado: el menú lateral lleva a la lista limpia y eso manda.
//  * Una FICHA (la que tiene migas) le devuelve esa consulta a la miga y a los botones marcados con
//    `data-list-back`, que son los enlaces «volver a la lista».
//
// Lo que NO hace, a propósito: no lee el referente del navegador; no acepta un destino de ningún lado (el
// enlace conserva su propia ruta y sólo se le agrega una cadena de consulta, ya validada); un enlace que
// ya trae consulta (el `?back=` que arma el servidor en aeronaves y operadores) no se toca; el menú
// lateral no se toca.
//
// Almacenamiento: `sessionStorage`, que es por pestaña (dos pestañas con filtros distintos no se pisan),
// con la clave por persona y por ruta de lista (no mezcla listas ni usuarios en un mismo navegador). Todo
// acceso va envuelto: en una ventana privada o con el sitio bloqueado lanza, y no debe romper la página.
// Sin JS la miga queda como el servidor la dibujó: lleva a la lista limpia.
(function () {
  'use strict';

  var PREFIX = 'ac:list-return:';
  var MAX_LENGTH = 2000;

  function userKey() {
    // El mismo dato que ya usa la paleta de comandos (`base.html`): no se agrega marcado nuevo.
    var palette = document.getElementById('command-palette');
    var id = palette && palette.dataset ? palette.dataset.user : '';
    return id ? PREFIX + id + ':' : '';
  }

  function read(key) {
    try {
      return window.sessionStorage.getItem(key);
    } catch (error) {
      return null;
    }
  }

  function write(key, value) {
    try {
      if (value) window.sessionStorage.setItem(key, value);
      else window.sessionStorage.removeItem(key);
    } catch (error) {
      /* almacenamiento bloqueado o lleno: se pierde la memoria, nunca la página */
    }
  }

  // Sólo una cadena de consulta: empieza en «?», sin fragmento, sin espacios ni saltos de línea.
  function validSearch(search) {
    return (
      typeof search === 'string' &&
      search.length > 1 &&
      search.length <= MAX_LENGTH &&
      search.charAt(0) === '?' &&
      !/[#\s]/.test(search)
    );
  }

  var prefix = userKey();
  if (!prefix) return;

  var crumbs = document.querySelector('.ac-breadcrumb');

  if (crumbs) {
    // Ficha: la miga lleva al listado, con la consulta que éste tenía.
    var links = Array.prototype.slice.call(
      crumbs.querySelectorAll('a[href]')
    ).concat(
      Array.prototype.slice.call(document.querySelectorAll('a[data-list-back]'))
    );
    links.forEach(function (link) {
      if (link.origin !== window.location.origin || link.search) return;
      var saved = read(prefix + link.pathname);
      if (validSearch(saved)) link.search = saved;
    });
    return;
  }

  // Lista: recordar la consulta de ESTA ruta.
  function remember() {
    var search = window.location.search;
    write(prefix + window.location.pathname, validSearch(search) ? search : '');
  }

  remember();
  document.body.addEventListener('htmx:pushedIntoHistory', remember);
  document.body.addEventListener('htmx:replacedInHistory', remember);
  document.body.addEventListener('htmx:historyRestore', remember);
  window.addEventListener('popstate', remember);
  window.addEventListener('pageshow', remember);
})();
