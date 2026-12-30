/* LV-661: «Entorno hoy». El selector de hora copia a la cabecera la fila de la tabla y mueve el
 * cursor de los carriles; al volver a la pestaña pasados 30 minutos se pide el fragmento de nuevo
 * (sin sondeo). Sin este archivo quedan el dibujo y la tabla. */
(function () {
  "use strict";

  var STALE_MS = 30 * 60 * 1000;
  var SLOT = 10; // unidades del viewBox por hora (ver day_panel.SLOT_WIDTH)
  var loadedAt = Date.now();

  function paint(strip, input) {
    var index = Number(input.value);
    var row = strip.querySelectorAll("tr[data-env-row]")[index];
    if (!row) {
      return;
    }
    strip.querySelectorAll("[data-env-out]").forEach(function (node) {
      node.textContent = row.getAttribute("data-" + node.getAttribute("data-env-out")) || "";
    });
    // La sensación térmica sólo se conoce para ahora.
    strip.querySelectorAll("[data-env-now]").forEach(function (node) {
      node.hidden = index !== 0;
    });
    var x = index * SLOT + SLOT / 2;
    strip.querySelectorAll("[data-env-cursor]").forEach(function (node) {
      var height = node.ownerSVGElement.viewBox.baseVal.height;
      node.setAttribute("d", "M" + x + " 0V" + height);
    });
    var dot = strip.querySelector("[data-env-dot]");
    if (dot) {
      var y = dot.getAttribute("data-ys").split(",")[index];
      dot.setAttribute("d", y ? "M" + x + " " + y + "h0" : "");
    }
    input.setAttribute("aria-valuetext", row.getAttribute("data-when"));
  }

  function init() {
    document.querySelectorAll("[data-env-range]").forEach(function (input) {
      if (input.hidden) {
        input.value = "0";
        input.hidden = false;
        loadedAt = Date.now();
      }
    });
  }

  function guard(handler) {
    return function (event) {
      try {
        handler(event);
      } catch (error) {
        console.error(error);
      }
    };
  }

  document.addEventListener("input", guard(function (event) {
    var input = event.target;
    if (input.matches && input.matches("[data-env-range]")) {
      paint(input.closest("#env-strip"), input);
    }
  }));

  document.addEventListener("htmx:load", guard(init));

  // Una sesión vencida contesta con la pantalla de ingreso: no se mete dentro del panel.
  document.addEventListener("htmx:beforeSwap", guard(function (event) {
    var detail = event.detail;
    if (detail.target && detail.target.id === "env-strip" &&
        detail.xhr.responseText.indexOf('id="env-strip"') === -1) {
      detail.shouldSwap = false;
    }
  }));

  document.addEventListener("visibilitychange", guard(function () {
    if (document.visibilityState !== "visible" || Date.now() - loadedAt < STALE_MS) {
      return;
    }
    var strip = document.getElementById("env-strip");
    if (strip && strip.hasAttribute("hx-get") && window.htmx) {
      loadedAt = Date.now();
      window.htmx.trigger(strip, "env-refresh");
    }
  }));

  guard(init)();
})();
