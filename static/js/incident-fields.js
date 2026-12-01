/* LV-461: los campos de incidente solo se piden cuando el origen es
   «Incidente o accidente». Sin JavaScript todos siguen visibles y opcionales;
   el servidor rechaza los de incidente en otro origen, asi que aca los
   ocultos tambien se desactivan para que no viajen en el POST. */
(function () {
  "use strict";
  var source = document.querySelector("select[data-incident-source]");
  if (!source) return;
  var incident = source.getAttribute("data-incident-source");
  var controls = document.querySelectorAll("[data-incident-field]");

  function sync() {
    var show = source.value === incident;
    controls.forEach(function (control) {
      var wrapper = control.closest('[id^="div_id_"]') || control.parentElement;
      if (wrapper) wrapper.hidden = !show;
      control.disabled = !show;
    });
  }

  source.addEventListener("change", sync);
  sync();
})();
