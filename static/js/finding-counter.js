/* LV-474: contador «N/180» de los textos de hallazgo del informe mensual.
   El campo ya trae `maxlength` (el navegador no deja pasar del límite) y el servidor recorta
   con aviso si llega más; esto solo muestra cuánto queda. Sin JavaScript queda el valor
   inicial que dibuja la plantilla. Archivo externo: la CSP es `script-src 'self'`. */
(function () {
  "use strict";
  var counters = document.querySelectorAll("[data-counter-for]");

  counters.forEach(function (counter) {
    var field = document.getElementById(counter.getAttribute("data-counter-for"));
    if (!field) return;
    var max = field.getAttribute("maxlength");

    function update() {
      counter.textContent = field.value.length + "/" + max;
      // Cerca del tope (últimos 15) el contador se marca: no depende solo del color.
      counter.classList.toggle("text-danger", field.value.length >= Number(max) - 15);
    }

    field.addEventListener("input", update);
    update();
  });
})();
