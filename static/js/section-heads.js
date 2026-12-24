/* LV-553: dibujo decorativo en la cabecera, según el menú activo. No va en el HTML del servidor. */
(function () {
  "use strict";
  var GROUPS = ["flight", "compliance", "fleet", "sites", "reports"];
  var LAST = "ac-sh-section";
  var FIELDS = 'textarea, select, input:not([type]), input[type="text"], input[type="date"], input[type="number"], input[type="file"]';

  function sectionOf(item) {
    if (!item) return "";
    var group = item.closest(".nav-group");
    if (group) {
      var key = group.querySelector(".nav-group-toggle").getAttribute("data-nav-group");
      if (key === "help") return item.classList.contains("nav-admin") ? "admin" : ""; // «Cómo funciona» no
      return GROUPS.indexOf(key) === -1 ? "" : key;
    }
    var use = item.querySelector("use");
    return use && /#icon-(work-tray|alert-list)$/.test(use.getAttribute("href")) ? "inbox" : "";
  }

  function changed(section) {
    try {
      var before = window.sessionStorage.getItem(LAST);
      window.sessionStorage.setItem(LAST, section);
      return before !== section;
    } catch (error) {
      return false; // sin almacenamiento no se sabe: queda quieto
    }
  }

  var ART = {
    flight:
    '<path class="sh-dash sh-soft" d="M8 14L150 4L352 16L340 100L190 108L14 96Z"/><circle class="sh-fill" cx="48" cy="70" r="30"/>'+
    '<path stroke-width="6" d="M38 56V84M58 56V84M38 70H58"/><path class="sh-draw" pathLength="1" d="M78 70L140 28L220 74L312 40"/>'+
    '<path class="sh-fill sh-pop sh-d1" d="M140 11l17 17-17 17-17-17z"/><path class="sh-fill sh-pop sh-d2" d="M220 57l17 17-17 17-17-17z"/><g transform="translate(312 40)">'+
    '<g class="sh-fly"><path d="M-18-18L18 18M18-18L-18 18"/><circle class="sh-fill" cx="-20" cy="-20" r="14"/><circle class="sh-fill" cx="20" cy="-20" r="14"/>'+
    '<circle class="sh-fill" cx="-20" cy="20" r="14"/><circle class="sh-fill" cx="20" cy="20" r="14"/><rect class="sh-solid" x="-11" y="-11" width="22" height="22" rx="6"/></g></g>',
    compliance:
    '<path class="sh-soft sh-fill" d="M52 16h96v92H52z"/><path class="sh-fill" d="M84 4h108l28 28v76H84z"/><path d="M192 4v28h28"/>'+
    '<path d="M100 24h24v20h-24zM100 52h24v20h-24zM100 80h24v20h-24z"/><path d="M138 34h40M138 62h66M138 90h54"/>'+
    '<path class="sh-draw sh-d1" pathLength="1" stroke-width="5" d="M104 32l7 8 16-20"/><path class="sh-draw sh-d2" pathLength="1" stroke-width="5" d="M104 60l7 8 16-20"/>'+
    '<path class="sh-draw sh-d3" pathLength="1" stroke-width="5" d="M104 88l7 8 16-20"/><g transform="translate(282 60) rotate(-12)"><g class="sh-stamp">'+
    '<circle class="sh-fill" r="42" stroke-width="5"/><circle class="sh-dash" r="31"/><path stroke-width="8" d="M-18 1l12 13 24-28"/></g></g>',
    fleet:
    '<path d="M40 30L124 90M124 30L40 90"/><circle class="sh-fill" cx="40" cy="30" r="17"/><circle class="sh-fill" cx="124" cy="30" r="17"/>'+
    '<circle class="sh-fill" cx="40" cy="90" r="17"/><circle class="sh-fill" cx="124" cy="90" r="17"/><rect class="sh-solid" x="64" y="44" width="36" height="32" rx="9"/>'+
    '<path class="sh-draw sh-d1" pathLength="1" d="M26 6h112M26 1v10M138 1v10M152 12v96M147 12h10M147 108h10"/><rect class="sh-fill" x="184" y="14" width="50" height="94" rx="8"/>'+
    '<path stroke-width="7" d="M199 7h20"/><rect class="sh-solid sh-rise sh-d1" x="192" y="80" width="34" height="20" rx="3"/>'+
    '<rect class="sh-solid sh-rise sh-d2" x="192" y="55" width="34" height="20" rx="3"/><rect class="sh-solid sh-rise sh-d3" x="192" y="30" width="34" height="20" rx="3"/>'+
    '<g class="sh-pop sh-d4"><rect class="sh-fill" x="260" y="10" width="88" height="96" rx="10"/><path d="M292 22h24"/><circle cx="304" cy="50" r="15"/>'+
    '<path d="M278 86c4-26 48-26 52 0M284 96h40"/></g>',
    sites:
    '<path class="sh-soft" d="M4 92c50-44 92 6 140-22s76-50 118-30 62 2 94-20M4 110c56-40 96 4 148-20s80-44 118-26 52 6 86-10M20 40c34-30 62-6 92-22s40-14 64-12"/>'+
    '<path class="sh-fill sh-pop sh-d1" d="M22 70l17-29h34l17 29-17 29H39z"/><path class="sh-fill sh-pop sh-d2" d="M142 46l17-29h34l17 29-17 29h-34z"/>'+
    '<path class="sh-fill sh-pop sh-d3" d="M264 74l17-29h34l17 29-17 29h-34z"/><path class="sh-draw sh-d2" pathLength="1" d="M56 38Q110 -12 162 20"/>'+
    '<path class="sh-draw sh-d4" pathLength="1" d="M190 18Q250 -6 298 42"/><circle class="sh-solid" cx="56" cy="70" r="8"/><circle class="sh-solid" cx="176" cy="46" r="8"/>'+
    '<g transform="translate(298 74)"><g class="sh-carry"><path class="sh-fill" d="M-15-12h30v26h-30z"/><path d="M-15-4h30M0-12v26"/></g></g>',
    reports:
    '<rect class="sh-fill" x="24" y="4" width="78" height="104" rx="6"/><path stroke-width="6" d="M38 22h36"/><path d="M38 40h50M38 54h50M38 68h34"/><path d="M38 84h22v12H38z"/>'+
    '<path d="M128 6v100h220"/><rect class="sh-fill sh-rise" x="142" y="74" width="26" height="32"/><rect class="sh-fill sh-rise sh-d1" x="182" y="58" width="26" height="48"/>'+
    '<rect class="sh-fill sh-rise sh-d2" x="222" y="68" width="26" height="38"/><rect class="sh-fill sh-rise sh-d3" x="262" y="44" width="26" height="62"/>'+
    '<rect class="sh-fill sh-rise sh-d4" x="302" y="30" width="26" height="76"/>'+
    '<path class="sh-draw sh-d3" pathLength="1" stroke-width="4" d="M155 56L195 38L235 48L275 26L315 12"/><circle class="sh-solid sh-pop sh-d5" cx="315" cy="12" r="9"/>',
    inbox:
    '<circle class="sh-fill" cx="70" cy="56" r="52"/><circle class="sh-soft" cx="70" cy="56" r="34"/><circle class="sh-soft" cx="70" cy="56" r="17"/>'+
    '<path class="sh-soft" d="M18 56h104M70 4v104"/><g class="sh-sweep"><path class="sh-solid" opacity="0.35" d="M70 56L70 4A52 52 0 0 1 115 30z"/><path d="M70 56L115 30"/></g>'+
    '<circle class="sh-solid sh-pop sh-d1" cx="92" cy="30" r="7"/><circle class="sh-solid sh-pop sh-d3" cx="94" cy="80" r="6"/>'+
    '<circle class="sh-solid sh-pop sh-d4" cx="44" cy="70" r="6"/><path class="sh-fill" d="M176 66h38l10 16h50l10-16h38v40H176z"/><g class="sh-drop sh-d2">'+
    '<path class="sh-fill" d="M196 40h106v18H196z"/><path d="M208 49h60"/></g><g class="sh-drop sh-d4"><path class="sh-fill" d="M188 12h122v20H188z"/><path d="M202 22h72"/></g>',
    admin:
    '<path class="sh-draw" pathLength="1" d="M128 34v22M52 74V56h152v18M128 56v18"/><rect class="sh-fill" x="98" y="4" width="60" height="30" rx="7"/><path d="M112 19h32"/>'+
    '<rect class="sh-fill sh-pop sh-d1" x="22" y="74" width="60" height="32" rx="7"/><rect class="sh-fill sh-pop sh-d2" x="98" y="74" width="60" height="32" rx="7"/>'+
    '<rect class="sh-fill sh-pop sh-d3" x="174" y="74" width="60" height="32" rx="7"/><g class="sh-pop sh-d4"><path stroke-width="4" d="M193 74V64a11 11 0 0 1 22 0v10"/>'+
    '<rect class="sh-solid" x="188" y="74" width="32" height="26" rx="4"/></g><g transform="translate(300 56)"><g class="sh-gear"><circle class="sh-fill" r="32"/><circle r="13"/>'+
    '<path stroke-width="10" d="M0-34v-13M0 34v13M-34 0h-13M34 0h13M-24-24l-9-9M24 24l9 9M-24 24l-9 9M24-24l9-9"/></g></g>',
  };

  function artOf(section) {
    var source = '<svg xmlns="http://www.w3.org/2000/svg" class="sh-art d-print-none" viewBox="0 0 360 112" ' +
      'preserveAspectRatio="xMaxYMid meet" aria-hidden="true" focusable="false">' + ART[section] + "</svg>";
    return document.importNode(new DOMParser().parseFromString(source, "image/svg+xml").documentElement, true);
  }

  // El dibujo ocupa sólo el hueco libre junto al título.
  function gap(head, art) {
    var box = head.getBoundingClientRect();
    var title = head.firstElementChild;
    var top = title.getBoundingClientRect();
    var text = box.left, limit = box.right, height = box.height;
    var walker = document.createTreeWalker(title, NodeFilter.SHOW_TEXT);
    var range = document.createRange();
    while (walker.nextNode()) {
      if (!walker.currentNode.textContent.trim()) continue;
      range.selectNodeContents(walker.currentNode);
      Array.prototype.forEach.call(range.getClientRects(), function (rect) { text = Math.max(text, rect.right); });
    }
    Array.prototype.forEach.call(head.children, function (child) {
      if (child === title || child === art) return;
      var rect = child.getBoundingClientRect();
      if (!rect.width) return;
      if (rect.top < top.bottom) limit = Math.min(limit, rect.left);
      else height = top.height; // bajó de línea: el dibujo queda junto al título
    });
    return { width: Math.min(limit - text - 36, 380), right: limit - box.left - 16, height: height };
  }

  function place(head, art) {
    head.classList.remove("sh-head--room");
    var free = gap(head, art);
    if (free.width < 150 && head.classList.contains("page-header--module")) {
      head.classList.add("sh-head--room"); // los accesos rápidos bajan de línea y dejan sitio
      free = gap(head, art);
    }
    art.classList.toggle("sh-art--nofit", free.width < 150);
    art.style.left = free.right - free.width + "px";
    art.style.width = free.width + "px";
    art.style.height = free.height + 16 + "px";
  }

  var item = document.querySelector("#sidebar .nav-item.active:not(.nav-shortcut)");
  var section = sectionOf(item);
  var enter = changed(section);
  var main = document.getElementById("main-content");
  // Ni fichas ni formularios (los envíos en línea de una lista no cuentan).
  if (!section || !main || item.getAttribute("aria-current") === "true") return;
  var fields = main.querySelectorAll('form[method="post"]');
  if (Array.prototype.some.call(fields, function (form) {
    return !form.closest("table, details, .dropdown-menu, .worktable-toolbar") && form.querySelector(FIELDS);
  })) return;
  var head = Array.prototype.filter.call(main.querySelectorAll(".page-header"), function (node) {
    return !node.closest(".form-shell") && !node.classList.contains("page-header--hero");
  })[0];
  if (!head || !head.firstElementChild) return;

  var art = artOf(section);
  if (enter) art.classList.add("sh-art--enter");
  head.classList.add("sh-head");
  head.setAttribute("data-sh", section);
  head.appendChild(art);
  place(head, art);
  if ("ResizeObserver" in window) new ResizeObserver(function () { place(head, art); }).observe(head);
  if (document.fonts) document.fonts.ready.then(function () { place(head, art); });
})();
