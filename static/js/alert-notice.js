/* LV-509: «Copiar aviso» — el aviso con formato (text/html) y en texto plano, para Outlook.

   El HTML se arma desde la vista previa, en un documento aparte: la página no lleva estilos en
   línea y el texto de usuario ya viene escapado por el DOM. Sin textos acá (vienen en
   `data-label-*`), igual que `sigo-copy.js`. */
(function () {
  "use strict";

  var CLEAR_MS = 4000;
  var FONT = "font-family:Calibri,Arial,sans-serif;font-size:11pt;color:#1b1b1b;";
  var CELL = "border:1px solid #c5d0dc;padding:6px 10px;vertical-align:top;text-align:left;";
  var STYLES = {
    root: FONT,
    p: "margin:0 0 12px 0;",
    logo: "display:block;border:0;",
    table: "border-collapse:collapse;margin:0 0 12px 0;" + FONT,
    th: CELL + "background-color:#eaf1f8;color:#0b3d6b;font-weight:bold;",
    "th-date": CELL + "background-color:#eaf1f8;color:#0b3d6b;font-weight:bold;white-space:nowrap;",
    td: CELL,
    "td-date": CELL + "white-space:nowrap;",
    "td-overdue": CELL + "color:#a3150f;font-weight:bold;",
    signature: "margin:0;color:#0b3d6b;"
  };

  function mailHtml(source) {
    var doc = document.implementation.createHTMLDocument("");
    var copy = doc.importNode(source, true);
    [copy].concat([].slice.call(copy.querySelectorAll("*"))).forEach(function (node) {
      var role = node.getAttribute("data-mail");
      node.removeAttribute("class");
      node.removeAttribute("id");
      node.removeAttribute("data-mail");
      node.removeAttribute("scope");
      if (role && STYLES[role]) {
        node.setAttribute("style", STYLES[role]);
      }
      if (role === "table") {
        node.setAttribute("cellspacing", "0");
        node.setAttribute("cellpadding", "6");
        node.setAttribute("border", "1");
      }
    });
    return copy.outerHTML;
  }

  /* Sin contexto seguro (intranet por http) no hay `navigator.clipboard`: el evento `copy`
     de `execCommand` permite entregar los dos formatos igual. */
  function legacyCopy(html, text) {
    var written = false;
    function fill(event) {
      event.clipboardData.setData("text/html", html);
      event.clipboardData.setData("text/plain", text);
      event.preventDefault();
      written = true;
    }
    document.addEventListener("copy", fill);
    var ran = false;
    try {
      ran = document.execCommand("copy");
    } catch (error) {
      ran = false;
    }
    document.removeEventListener("copy", fill);
    return ran && written;
  }

  function announce(button, copied) {
    var region = document.getElementById("copy-status");
    var message = copied ? button.dataset.labelCopied : button.dataset.labelFailed;
    if (!region || !message) {
      return;
    }
    region.textContent = message;
    window.setTimeout(function () {
      if (region.textContent === message) {
        region.textContent = "";
      }
    }, CLEAR_MS);
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-notice-copy]");
    if (!button) {
      return;
    }
    event.preventDefault();
    var source = document.getElementById(button.dataset.noticeCopy);
    var plain = document.getElementById("notice-text");
    if (!source || !plain) {
      return;
    }
    var html = mailHtml(source);
    var text = plain.value;
    if (navigator.clipboard && navigator.clipboard.write && window.ClipboardItem) {
      navigator.clipboard
        .write([
          new window.ClipboardItem({
            "text/html": new Blob([html], { type: "text/html" }),
            "text/plain": new Blob([text], { type: "text/plain" })
          })
        ])
        .then(
          function () {
            announce(button, true);
          },
          function () {
            announce(button, legacyCopy(html, text));
          }
        );
      return;
    }
    announce(button, legacyCopy(html, text));
  });
})();
