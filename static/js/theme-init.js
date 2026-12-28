// Fija el tema y las preferencias de vista antes de pintar.
// Extracted from an inline <script> so the page needs no 'unsafe-inline' in the
// Content-Security-Policy (MASTER_PLAN V.10). Must stay render-blocking in the
// document <head>.
//
// LV-598: un solo tema, el claro, pida lo que pida el sistema operativo. La clave
// `theme` que dejó el botón retirado se borra; densidad y barra no se tocan.
//
// `UX-08` suma acá la densidad de las tablas, por lo mismo que el tema: es un
// atributo en `<html>` que decide el alto de cada fila, y ponerlo después de
// pintar haría saltar la lista entera a la vista.
//
// ⚠️ **Los dos accesos van envueltos, y no es prolijidad.** `localStorage`
// **lanza** —no devuelve `null`— en una ventana privada o con el almacenamiento
// de sitio bloqueado. Este archivo era el único de los cuatro con JS del
// proyecto que leía sin `try`, y es el que corre **primero en cada página**: la
// excepción abortaba el resto de la función, así que `data-theme` no se ponía y
// quien prefiere el tema oscuro veía la aplicación en claro, en todas las
// pantallas, sin forma de saber por qué. Es exactamente la lección que
// `AGENTS.md` ya tenía escrita de cuando pasó en `app.js`.
(function () {
  function stored(key) {
    try {
      return localStorage.getItem(key);
    } catch (error) {
      return null;
    }
  }

  var h = document.documentElement;

  try {
    localStorage.removeItem('theme');
  } catch (error) {
    /* sin almacenamiento no hay nada que borrar */
  }
  h.setAttribute('data-theme', 'light');
  h.setAttribute('data-bs-theme', 'light');

  // Sin preferencia guardada, cómoda: es la densidad que la aplicación ha
  // tenido siempre, y estrenar a alguien en compacta sería cambiarle la
  // pantalla sin que lo pidiera.
  if (stored('density') === 'compact') {
    h.setAttribute('data-density', 'compact');
  }

  // LV-595: el ancho y el modo icono se aplican antes de pintar. `app.js` corre
  // al final de la página y llegaba tarde: la barra se dibujaba abierta y
  // saltaba. Los límites del ancho son los de `sidebar-resize.js`.
  if (window.innerWidth >= 769) {
    var width = parseInt(stored('sidebar-width'), 10);
    if (width) {
      h.style.setProperty('--ac-sidebar-width-user', Math.min(420, Math.max(240, width)) + 'px');
    }
    var rail = stored('sidebar-collapsed');
    if (rail === 'true' || (rail === null && window.innerWidth < 1200)) {
      new MutationObserver(function (changes, observer) {
        var sidebar = document.getElementById('sidebar');
        if (!sidebar) return;
        sidebar.classList.add('is-collapsed');
        observer.disconnect();
      }).observe(h, { childList: true, subtree: true });
    }
  }
})();
