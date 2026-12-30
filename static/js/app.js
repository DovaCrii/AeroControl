// Base layout behaviour: sidebar and generic modal wiring.
// Extracted from an inline <script> in base.html so the page carries no inline
// JavaScript and the CSP needs no 'unsafe-inline' for scripts (MASTER_PLAN
// V.10). Loads at the end of <body>, after the Bootstrap bundle (uses the
// `bootstrap` global). Translatable labels ride on the buttons' data-* set by
// the template; the htmx CSRF header comes from the body's hx-headers
// attribute, so no token is needed here.
(function () {
  var modalTrigger = null;
  var MODAL_FIELDS = 'input:not([type="hidden"]), select, textarea';

  // LV-570: htmx guardaba el `body` ya modificado por los scripts y al volver
  // atrás lo restauraba re-ejecutándolos (listeners y menús duplicados). Sin
  // caché de historial, «Atrás» vuelve a pedir la página completa.
  if (window.htmx) {
    window.htmx.config.historyCacheSize = 0;
    window.htmx.config.refreshOnHistoryMiss = true;
  }

  // LV-208: `localStorage` **lanza** —no devuelve null— en una ventana privada o
  // con el almacenamiento de sitio bloqueado. Encontrado escribiendo el tirador
  // del ancho, que sí llevaba su `try/catch`. En este archivo **dos de los
  // cuatro accesos ya estaban protegidos** —los de `nav-groups-collapsed`, con
  // su comentario y todo— y los otros dos no, que es la forma en que este tipo
  // de defecto sobrevive: el patrón correcto está a la vista unas líneas más
  // abajo. Una excepción acá no deja un ajuste sin recordar, **corta la función
  // entera**. En
  // `setSidebarCollapsed`, el `classList.toggle` ya ejecutado y el botón sin
  // rotular — o sea, el menú colapsado y su botón diciendo lo contrario.
  //
  // Envolver sólo el acceso y no el cuerpo: si no se puede guardar, la
  // preferencia vale para esta visita, que es mucho mejor que no funcionar.
  function remember(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch (error) {
      /* sin almacenamiento la preferencia no sobrevive a la recarga */
    }
  }

  function recall(key) {
    try {
      return localStorage.getItem(key);
    } catch (error) {
      return null;
    }
  }

  // LV-381 F0: la barra lateral y la superior son fijas, y la lateral cuelga de
  // la altura **real** de la superior (61 px medidos, no los 58 que decia el CSS)
  // mas el aviso sin conexion cuando esta visible. Se mide y se escribe en
  // `documentElement`; el CSS trae el mismo valor de reserva para el caso sin JS.
  function syncChromeHeights() {
    var navbar = document.querySelector('.navbar');
    var banner = document.getElementById('offline-banner');
    var bannerH = banner && banner.offsetParent !== null ? banner.offsetHeight : 0;
    var navH = navbar ? navbar.offsetHeight : 61;
    var root = document.documentElement.style;
    root.setProperty('--ac-banner-h', bannerH + 'px');
    root.setProperty('--ac-sidebar-top', (bannerH + navH) + 'px');
  }
  syncChromeHeights();
  window.addEventListener('resize', syncChromeHeights);
  window.addEventListener('load', syncChromeHeights);  // tipografias y estilos ya asentados
  if (window.ResizeObserver) {
    var chromeObserver = new ResizeObserver(syncChromeHeights);
    ['.navbar', '#offline-banner'].forEach(function (selector) {
      var node = document.querySelector(selector);
      if (node) chromeObserver.observe(node);
    });
  }

  // LV-381 F5 (V10): bajo 769 px la barra es un cajon. Un cajon abierto es modal:
  // fondo oscuro que cierra al tocar fuera, el foco entra al primer enlace y
  // vuelve al boton que lo abrio, y el resto de la pagina queda `inert` (ni se
  // tabula, ni se lee, ni recibe clics) mientras esta abierto. `inert` va sobre
  // los hermanos y no sobre `body`: el cajon cuelga de `body` y quedaria inerte
  // con todo lo demas.
  var DRAWER_BELOW = 769;
  var INERT_WHILE_OPEN = '.skip-link, #offline-banner, body > .navbar, #main-content';
  function isNarrow() {
    return window.innerWidth < DRAWER_BELOW;
  }
  function setPageInert(on) {
    document.querySelectorAll(INERT_WHILE_OPEN).forEach(function (node) {
      node.inert = on;
    });
  }
  function setSidebar(open) {
    var sidebar = document.getElementById('sidebar');
    var toggle = document.getElementById('sidebar-toggle');
    var backdrop = document.getElementById('sidebar-backdrop');
    var narrow = isNarrow();
    var wasOpen = sidebar.classList.contains('is-open');
    sidebar.classList.toggle('is-open', open);
    if (toggle && narrow) toggle.setAttribute('aria-expanded', String(open));
    var modal = narrow && open;
    if (backdrop) backdrop.hidden = !modal;
    document.body.classList.toggle('drawer-open', modal);
    setPageInert(modal);
    syncToolbarLabel();
    if (narrow && open && !wasOpen) {
      var first = sidebar.querySelector('nav a[href]');
      if (first) first.focus();
    } else if (narrow && !open && wasOpen && toggle) {
      toggle.focus();
    }
  }
  // LV-595: en las secciones del final la entrada actual quedaba bajo el borde.
  // Se mueve sólo la zona de grupos; `scrollIntoView` movería también la página.
  function revealActive() {
    var zone = document.querySelector('.sidebar-scroll');
    var item = zone && zone.querySelector('.nav-item.active');
    if (!item) return;
    // En modo icono la fila está en el panel: se muestra el botón de su sección.
    if (!item.getClientRects().length) item = item.closest('.nav-group') || item;
    var box = item.getBoundingClientRect();
    var view = zone.getBoundingClientRect();
    // En modo icono el bloque de arriba queda fijo y tapa esa franja de la zona.
    var head = zone.querySelector('.nav-top');
    var covered = head && window.getComputedStyle(head).position === 'sticky' ? head.offsetHeight : 0;
    var top = view.top + covered;
    if (box.top < top || box.bottom > view.bottom) {
      zone.scrollTop += box.top - top - (view.bottom - top - box.height) / 2;
    }
  }
  // El boton de la cabecera de la barra colapsa a modo icono en escritorio y
  // **cierra el cajon** en el telefono: su rotulo tiene que decir lo que hace.
  function syncToolbarLabel() {
    var sidebar = document.getElementById('sidebar');
    var button = document.getElementById('sidebar-collapse');
    if (!sidebar || !button) return;
    var label = isNarrow()
      ? button.dataset.labelClose
      : (sidebar.classList.contains('is-collapsed') ? button.dataset.labelExpand : button.dataset.labelCollapse);
    if (label) {
      button.setAttribute('aria-label', label);
      button.setAttribute('title', label);
    }
    var expanded = isNarrow()
      ? sidebar.classList.contains('is-open')
      : !sidebar.classList.contains('is-collapsed');
    button.setAttribute('aria-expanded', String(expanded));
  }
  // Si se agranda la ventana con el cajon abierto, deja de ser cajon: sin esto el
  // contenido quedaria inerte en escritorio sin forma de cerrarlo.
  window.addEventListener('resize', function () {
    var sidebar = document.getElementById('sidebar');
    if (!isNarrow() && sidebar && sidebar.classList.contains('is-open')) setSidebar(false);
    syncToolbarLabel();
  });
  function setSidebarCollapsed(collapsed, persist) {
    var sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    sidebar.classList.toggle('is-collapsed', collapsed);
    // `persist === false`: el modo icono por defecto de la tableta no es una
    // preferencia de la persona y no debe quedar guardado como si lo fuera.
    if (persist !== false) remember('sidebar-collapsed', String(collapsed));
    var toggle = document.getElementById('sidebar-toggle');
    if (toggle && window.innerWidth >= 769) toggle.setAttribute('aria-expanded', String(!collapsed));
    syncToolbarLabel();
    syncRail();
    revealActive();
  }

  // `LV-516`: sólo se abre el grupo en uso, y no se recuerda entre páginas: el
  // menú dice siempre dónde se está y cabe entero. Los demás se abren a mano y
  // duran lo que dura la página. Sin JS todos quedan abiertos, que es el estado
  // correcto para degradar: el HTML ya trae `aria-expanded="true"`.
  // La altura solo se anima si la persona no pidio reducir el movimiento; con
  // `reduce` el grupo se abre y se cierra de golpe.
  function mayAnimate() {
    return !!(window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: no-preference)').matches);
  }
  function setGroup(toggle, expanded, animate) {
    var items = document.getElementById(toggle.getAttribute('aria-controls'));
    toggle.setAttribute('aria-expanded', String(expanded));
    if (!items) return;
    if (!animate || !mayAnimate() || items.hidden === !expanded) {
      items.style.height = '';
      items.classList.remove('is-animating');
      items.hidden = !expanded;
      return;
    }
    var timer;
    var onEnd = function (event) { if (event.target === items) finish(); };
    var finish = function () {
      items.removeEventListener('transitionend', onEnd);
      clearTimeout(timer);
      items.classList.remove('is-animating');
      items.style.height = '';
      items.hidden = !expanded;
    };
    timer = setTimeout(finish, 320);  // por si la transicion nunca se dispara.
    items.addEventListener('transitionend', onEnd);
    items.classList.add('is-animating');
    if (expanded) {
      items.hidden = false;
      items.style.height = '0px';
      void items.offsetHeight;
      items.style.height = items.scrollHeight + 'px';
    } else {
      items.style.height = items.scrollHeight + 'px';
      void items.offsetHeight;
      items.style.height = '0px';
    }
  }
  var navToggles = document.querySelectorAll('.nav-group-toggle');
  var activeName = null;  // el grupo de la página actual

  // LV-599: en modo icono cada sección es un botón que abre su menú flotante; las
  // filas no se listan en la barra. El botón y su `aria-controls` son los mismos.
  var rail = document.getElementById('sidebar');
  var railOn = false;
  function inRail() {
    return !!rail && !isNarrow() && rail.classList.contains('is-collapsed');
  }
  function itemsOf(toggle) {
    return document.getElementById(toggle.getAttribute('aria-controls'));
  }
  function openToggle() {
    return rail && rail.querySelector('.nav-group.is-flyout > .nav-group-toggle');
  }
  // Junto a su botón, sin pasar bajo la barra superior ni salirse por abajo.
  function placeFlyout(toggle) {
    var items = itemsOf(toggle);
    var lowest = window.innerHeight - items.offsetHeight - 8;
    var y = Math.max(rail.getBoundingClientRect().top,
      Math.min(toggle.getBoundingClientRect().top, lowest));
    items.style.setProperty('--fly-y', Math.round(y) + 'px');
  }
  function closeFlyout(giveFocusBack) {
    var toggle = openToggle();
    if (!toggle) return;
    toggle.parentNode.classList.remove('is-flyout');
    setGroup(toggle, false, false);
    if (giveFocusBack) toggle.focus();
  }
  function openFlyout(toggle) {
    closeFlyout(false);
    toggle.parentNode.classList.add('is-flyout');
    setGroup(toggle, true, false);
    placeFlyout(toggle);
  }
  // Al entrar en modo icono se cierran todos; al salir vuelve lo que había.
  function syncRail() {
    var on = inRail();
    if (on === railOn) {
      if (on && openToggle()) placeFlyout(openToggle());
      return;
    }
    closeFlyout(false);
    railOn = on;
    navToggles.forEach(function (toggle) {
      var current = toggle.dataset.navGroup === activeName;
      if (on) {
        toggle.dataset.wide = toggle.getAttribute('aria-expanded');
        setGroup(toggle, false, false);
        toggle.removeAttribute('aria-disabled');
        toggle.title = toggle.textContent.trim();
        if (current) toggle.setAttribute('aria-current', 'true');
      } else {
        setGroup(toggle, toggle.dataset.wide === 'true', false);
        if (current) toggle.setAttribute('aria-disabled', 'true');
        toggle.removeAttribute('title');
        toggle.removeAttribute('aria-current');
      }
    });
  }
  if (rail) {
    rail.addEventListener('keydown', function (event) {
      var group = inRail() && event.target.closest('.nav-group');
      if (!group) return;
      var toggle = group.querySelector('.nav-group-toggle');
      var links = Array.prototype.slice.call(itemsOf(toggle).querySelectorAll('a.nav-item'));
      var key = event.key;
      if (event.target === toggle && (key === 'ArrowRight' || key === 'ArrowDown')) {
        event.preventDefault();
        openFlyout(toggle);
        links[0].focus();
        return;
      }
      if (!group.classList.contains('is-flyout')) return;
      if (key === 'Escape' || key === 'ArrowLeft') {
        event.preventDefault();
        closeFlyout(true);
        return;
      }
      var at = links.indexOf(event.target);
      if (at === -1) return;
      var next = null;
      if (key === 'ArrowDown') next = at + 1;
      else if (key === 'ArrowUp') next = at - 1;
      else if (key === 'Home') next = 0;
      else if (key === 'End') next = links.length - 1;
      if (next === null) return;
      event.preventDefault();
      links[(next + links.length) % links.length].focus();
    });
    rail.addEventListener('focusout', function (event) {
      var group = rail.querySelector('.nav-group.is-flyout');
      if (group && event.relatedTarget && !group.contains(event.relatedTarget)) closeFlyout(false);
    });
    document.addEventListener('click', function (event) {
      var group = rail.querySelector('.nav-group.is-flyout');
      if (group && !group.contains(event.target)) closeFlyout(false);
    });
    var scroller = rail.querySelector('.sidebar-scroll');
    if (scroller) scroller.addEventListener('scroll', function () {
      if (openToggle()) placeFlyout(openToggle());
    });
    window.addEventListener('resize', syncRail);
  }
  // LV-508: icono de cada grupo (`icon-group-<clave>` del sprite). Se inserta
  // aqui y no en la plantilla: el HTML del menu forma parte de los informes
  // congelados. Es decorativo (sin JS no hay icono y nada se pierde) y va como
  // hermano del boton para seguir visible en modo icono, donde el rotulo no se
  // dibuja. «Enlaces oficiales» tiene simbolo, pero no color de seccion.
  var NAV_GROUP_ICONS = ['flight', 'compliance', 'documents', 'fleet', 'sites', 'reports'];
  function groupIcon(spriteUrl, key, className) {
    var SVG_NS = 'http://www.w3.org/2000/svg';
    var icon = document.createElementNS(SVG_NS, 'svg');
    icon.setAttribute('class', className);
    icon.setAttribute('aria-hidden', 'true');
    icon.setAttribute('focusable', 'false');
    var use = document.createElementNS(SVG_NS, 'use');
    use.setAttribute('href', spriteUrl + '#icon-group-' + key);
    icon.appendChild(use);
    return icon;
  }
  // LV-536: la linea de orientacion dice la misma seccion que la barra. Se marca
  // desde aqui, con el grupo de la entrada activa: `.ac-orientation` esta dentro
  // del HTML que los informes congelan.
  function markSection(spriteUrl) {
    var line = document.querySelector('.ac-orientation');
    var here = document.querySelector('.nav-group-items .nav-item.active');
    if (!line || !here) return;
    var key = here.closest('.nav-group').querySelector('.nav-group-toggle').dataset.navGroup;
    if (NAV_GROUP_ICONS.indexOf(key) === -1) return;
    line.setAttribute('data-section', key);
    line.insertBefore(groupIcon(spriteUrl, key, 'ac-section-icon'), line.firstChild);
  }
  var spriteUse = document.querySelector('.sidebar .nav-icon use');
  if (spriteUse) {
    var spriteUrl = spriteUse.getAttribute('href').split('#')[0];
    markSection(spriteUrl);
    navToggles.forEach(function (toggle) {
      var key = toggle.dataset.navGroup;
      var items = itemsOf(toggle);
      items.dataset.title = toggle.textContent.trim();
      if (NAV_GROUP_ICONS.indexOf(key) === -1 && key !== 'official-links') {
        // Sin símbolo de grupo: en modo icono usa el de su primera entrada.
        var use = items.querySelector('.nav-icon use');
        if (!use) return;
        var only = groupIcon(spriteUrl, key, 'nav-icon nav-group-icon nav-rail-icon');
        only.firstChild.setAttribute('href', use.getAttribute('href'));
        toggle.parentNode.insertBefore(only, toggle.nextSibling);
        return;
      }
      var icon = groupIcon(spriteUrl, key, 'nav-icon nav-group-icon');
      // `nav-<clave>` en el contenedor: toma el color de seccion (`LV-207`).
      toggle.parentNode.classList.add('nav-' + key);
      toggle.parentNode.insertBefore(icon, toggle);
    });
  }
  if (navToggles.length) {
    // El grupo que contiene la pagina actual **siempre** esta abierto y no se
    // puede cerrar: si no, la pantalla en la que estas parado no aparece en el
    // menu y el menu contradice a la pagina.
    var active = document.querySelector('.nav-group-items .nav-item.active');
    var activeOwner = active ? active.closest('.nav-group').querySelector('.nav-group-toggle') : null;
    activeName = activeOwner ? activeOwner.dataset.navGroup : null;
    if (activeOwner) activeOwner.parentNode.classList.add('has-current');
    navToggles.forEach(function (toggle) {
      var locked = toggle.dataset.navGroup === activeName;
      setGroup(toggle, locked, false);
      if (locked) toggle.setAttribute('aria-disabled', 'true');
      toggle.addEventListener('click', function (event) {
        if (inRail()) {
          if (toggle.parentNode.classList.contains('is-flyout')) {
            closeFlyout(false);
            return;
          }
          openFlyout(toggle);
          // `detail` 0 = activado con el teclado: el foco entra al panel.
          var first = event.detail === 0 && itemsOf(toggle).querySelector('a.nav-item');
          if (first) first.focus();
          return;
        }
        if (locked) return;
        setGroup(toggle, toggle.getAttribute('aria-expanded') !== 'true', true);
      });
    });
  }

  // Selects that submit their form on change (former inline onchange handlers).
  document.querySelectorAll('[data-autosubmit]').forEach(function (select) {
    select.addEventListener('change', function () { this.form.submit(); });
  });

  document.getElementById('sidebar-toggle').addEventListener('click', function () {
    if (window.innerWidth >= 769) {
      setSidebarCollapsed(!document.getElementById('sidebar').classList.contains('is-collapsed'));
    } else {
      setSidebar(!document.getElementById('sidebar').classList.contains('is-open'));
    }
  });
  document.getElementById('sidebar-collapse').addEventListener('click', function () {
    if (isNarrow()) {
      setSidebar(false);  // en el telefono este boton cierra el cajon
    } else {
      setSidebarCollapsed(!document.getElementById('sidebar').classList.contains('is-collapsed'));
    }
  });
  var drawerBackdrop = document.getElementById('sidebar-backdrop');
  if (drawerBackdrop) drawerBackdrop.addEventListener('click', function () { setSidebar(false); });
  // LV-381 F5 (D5): una preferencia guardada manda; sin ella, la tableta
  // (769-1199 px) arranca en modo icono para no quitarle un tercio al contenido, y
  // eso **no se guarda**: no es una eleccion de la persona.
  if (!isNarrow()) {
    var savedRail = recall('sidebar-collapsed');
    if (savedRail === 'true') setSidebarCollapsed(true);
    else if (savedRail === null && window.innerWidth < 1200) setSidebarCollapsed(true, false);
  }
  syncRail();
  syncToolbarLabel();
  revealActive();
  window.addEventListener('load', revealActive);  // con las tipografias ya puestas
  // LV-381 F0: en modo icono el rotulo de cada enlace es una burbuja. Dentro del
  // contenedor con scroll (y del `overflow:hidden` del propio enlace) quedaba
  // recortada, asi que el rail mostraba 24 iconos sin nombre. La burbuja pasa a
  // `position:fixed` (ver identity.css) y esto le da su altura al apuntar o enfocar.
  function placeRailTip(event) {
    var link = event.target.closest ? event.target.closest('#sidebar a.nav-item') : null;
    if (!link) return;
    var box = link.getBoundingClientRect();
    link.style.setProperty('--tip-y', Math.round(box.top + box.height / 2) + 'px');
  }
  var railSidebar = document.getElementById('sidebar');
  if (railSidebar) {
    railSidebar.addEventListener('pointerover', placeRailTip);
    railSidebar.addEventListener('focusin', placeRailTip);
  }
  document.querySelectorAll('#sidebar a').forEach(function (link) {
    link.addEventListener('click', function () { setSidebar(false); });
  });
  // ⚠️ UX-25: con la paleta abierta, `Escape` es suyo. Los dos escuchan en el
  // `document`, y ahí `stopPropagation` no sirve —no detiene a otro oyente del
  // mismo elemento— y `stopImmediatePropagation` sólo alcanza a los que se
  // registraron después, o sea que dependería del orden de las dos etiquetas
  // `<script>`. Una comprobación explícita no depende de nada de eso: sin ella,
  // un `Esc` para cerrar la paleta cerraba además la barra lateral, que la
  // persona no había tocado.
  document.addEventListener('keydown', function (event) {
    var palette = document.getElementById('command-palette');
    if (palette && !palette.hidden) return;
    if (event.key === 'Escape') { closeFlyout(false); }
    if (event.key === 'Escape') { setSidebar(false); }
  });
  document.body.addEventListener('click', function (event) {
    var trigger = event.target.closest('[data-bs-target="#generic-modal"]');
    if (trigger) { modalTrigger = trigger; }
  });
  // LV-108: htmx does not swap error responses -- by default only 2xx replaces
  // anything. This app answers an invalid modal form with **422 plus the
  // re-rendered form** (HtmxFormMixin.form_invalid, AlertResolve,
  // FlightPermissionCorrectStatus), so without this the server said exactly
  // what was wrong and the screen showed nothing at all: the person clicks
  // "Save" and the modal just sits there. Verified in the browser, both ways.
  // Only 422, which is this app's "your input is invalid, here is the form
  // again" -- a 500 is not a form and must not be swapped into the page.
  document.body.addEventListener('htmx:beforeSwap', function (event) {
    if (event.detail.xhr && event.detail.xhr.status === 422) {
      event.detail.shouldSwap = true;
      event.detail.isError = false;
    }
  });
  // UX-19: la guardia de cambios sin guardar del modal genérico.
  //
  // El criterio de la fila es literal -- cerrar con `Esc` o con "Cancelar"
  // habiendo tocado un campo pide confirmación -- y hasta acá el modal se
  // cerraba callado. Importa porque el modal es donde se cargan los formularios
  // largos del proyecto: un permiso de vuelo a medio llenar, un `Esc` de más, y
  // no queda nada.
  //
  // Se engancha en `hide.bs.modal` y no en cada botón porque ese evento es
  // **cancelable** y cubre las cuatro salidas de una sola vez: `Esc`, la cruz,
  // cualquier `data-bs-dismiss="modal"` y el clic fuera del cuadro. Enganchar
  // botón por botón habría dejado `Esc` sin cubrir, que es justo el accidente
  // más común.
  var modalDirty = false;
  // "Tocado" y no "distinto del original", tal como está escrito el criterio.
  // Se decidió así a propósito: comparar contra un estado inicial obliga a
  // serializar el formulario, y con `<input type="file">` y los campos que otro
  // script muestra u oculta esa comparación miente en los dos sentidos. Escribir
  // y borrar deja el aviso puesto -- es el falso positivo, y es el barato: sobra
  // una pregunta, no se pierde lo escrito.
  document.body.addEventListener('input', function (event) {
    if (event.target.closest('#modal-content')) modalDirty = true;
  });
  document.body.addEventListener('change', function (event) {
    if (event.target.closest('#modal-content')) modalDirty = true;
  });
  document.getElementById('generic-modal').addEventListener('hide.bs.modal', function (event) {
    if (!modalDirty) return;
    var message = this.dataset.unsavedMessage;
    if (message && !window.confirm(message)) {
      event.preventDefault();
      return;
    }
    modalDirty = false;
  });
  document.body.addEventListener('htmx:afterSwap', function (event) {
    if (!event.detail.target || event.detail.target.id !== 'modal-content') return;
    var modal = document.getElementById('generic-modal');
    // Contenido nuevo, formulario nuevo: lo tecleado en el anterior ya no está
    // en pantalla.
    //
    // ⚠️ **Salvo en el 422**, que es el caso que importa. Ese swap no trae un
    // formulario en blanco: trae el mismo, con los errores marcados y **con todo
    // lo que la persona escribió**. Reiniciar ahí dejaría sin guardia
    // precisamente el momento en que hay más escrito y más ganas de cerrar.
    var failed = event.detail.xhr && event.detail.xhr.status === 422;
    if (!failed) modalDirty = false;
    // LV-92: a PDF viewer inside the default dialog is a letterbox. Decided
    // from what was actually swapped in, rather than by having each template
    // declare its own width -- a flag the fragments had to remember to set
    // would be wrong the first time somebody forgot it, and wrong silently.
    var dialog = modal.querySelector('.modal-dialog');
    var showsDocument = !!modal.querySelector(
      '.document-preview, .document-preview-image'
    );
    dialog.classList.toggle('modal-xl', showsDocument);
    dialog.classList.toggle('modal-lg', !showsDocument);
    bootstrap.Modal.getOrCreateInstance(modal).show();
    // LV-34: apply the responsible-type toggle to a form just loaded into the modal.
    if (window.initResponsibleType) window.initResponsibleType();
    // A validation re-render swaps the content of an already-open modal, so
    // shown.bs.modal never fires again: the errors appeared with no focus and
    // no announcement. Focus the first invalid field when there is one.
    window.setTimeout(function () {
      var invalid = modal.querySelector('.is-invalid, [aria-invalid="true"]');
      if (invalid) { invalid.focus(); return; }
      // LV-518: el contenido puede llegar después de `shown.bs.modal`, con el foco en el cuadro.
      var content = modal.querySelector('#modal-content');
      var field = content.querySelector(MODAL_FIELDS);
      if (field && !content.contains(document.activeElement)) field.focus();
    }, 50);
  });
  document.getElementById('generic-modal').addEventListener('shown.bs.modal', function () {
    var modal = this;
    window.setTimeout(function () {
      // LV-518: sin los ocultos; el primer `input` de un formulario es el token CSRF.
      var first = modal.querySelector(MODAL_FIELDS + ', button:not(.btn-close)');
      if (first) first.focus();
    }, 50);
  });
  document.getElementById('generic-modal').addEventListener('hidden.bs.modal', function () {
    if (modalTrigger) { modalTrigger.focus(); }
  });
  // LV-421: guardar en el modal sin recargar. La lista que se quiere refrescar
  // se marca con `data-refresh-on-save` y un `id`; se pide la página de nuevo
  // SIN la cabecera HX-Request (con ella las vistas de lista devuelven sólo el
  // cuerpo de la tabla) y se reemplazan la región y `#page-messages`, que
  // trae el aviso de éxito de la sesión. Si no hay región o algo falla, se
  // recarga guardando la posición de la página.
  var SCROLL_KEY = 'ac-scroll-restore';
  function here() { return window.location.pathname + window.location.search; }
  function reloadKeepingScroll() {
    try {
      window.sessionStorage.setItem(
        SCROLL_KEY, JSON.stringify({ path: here(), y: window.scrollY })
      );
    } catch (e) { /* sin almacenamiento: se recarga sin posición */ }
    window.location.reload();
  }
  function restoreScroll() {
    var saved = null;
    try {
      saved = JSON.parse(window.sessionStorage.getItem(SCROLL_KEY));
      window.sessionStorage.removeItem(SCROLL_KEY);
    } catch (e) { return; }
    if (saved && saved.path === here() && typeof saved.y === 'number') {
      window.scrollTo(0, saved.y);
    }
  }
  restoreScroll();
  function announceMessages() {
    var box = document.getElementById('page-messages');
    var alert = box && box.querySelector('.alert');
    if (!alert) return;
    alert.setAttribute('tabindex', '-1');
    alert.focus({ preventScroll: true });
    var rect = alert.getBoundingClientRect();
    if (rect.bottom < 0 || rect.top > window.innerHeight) {
      // Fuera de la vista: se reutiliza el mismo aviso, flotante un momento.
      box.classList.add('page-messages--floating');
      window.setTimeout(function () {
        box.classList.remove('page-messages--floating');
      }, 6000);
    }
  }
  function refreshAfterSave() {
    var region = document.querySelector('[data-refresh-on-save][id]');
    if (!region || !window.fetch || !window.DOMParser) {
      reloadKeepingScroll();
      return;
    }
    window.fetch(window.location.href, { credentials: 'same-origin' })
      .then(function (response) {
        if (!response.ok || response.redirected) throw new Error('refresh');
        return response.text();
      })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        var fresh = doc.getElementById(region.id);
        if (!fresh) throw new Error('region');
        region.replaceWith(fresh);
        var box = document.getElementById('page-messages');
        var incoming = doc.getElementById('page-messages');
        if (box && incoming) {
          box.className = incoming.className;
          box.innerHTML = incoming.innerHTML;
        }
        if (window.htmx) window.htmx.process(fresh);
        // Mismo aviso que el intercambio de htmx: worktable.js rotula las filas
        // nuevas y reaplica columnas escondidas y casillas.
        (fresh.querySelector('table') || fresh).dispatchEvent(
          new CustomEvent('htmx:afterSwap', {
            bubbles: true, detail: { target: fresh, elt: fresh, xhr: null }
          })
        );
        announceMessages();
      })
      .catch(reloadKeepingScroll);
  }
  document.body.addEventListener('modal-form-success', function () {
    // UX-19: guardado quiere decir que ya no hay nada que perder. Sin esto, el
    // camino feliz terminaría preguntando "¿cerrar y perder los cambios?" justo
    // después de guardarlos — una guardia que miente es peor que no tenerla,
    // porque enseña a contestar que sí sin leer.
    modalDirty = false;
    bootstrap.Modal.getOrCreateInstance(document.getElementById('generic-modal')).hide();
    refreshAfterSave();
  });

  // Progressive enhancement for former inline JS (V.10 CSP: no inline handlers,
  // no javascript: URLs). `<form data-confirm>` lives in its own block at the
  // end of this file (LV-264): it was wired here too, so it asked twice.
  // <a data-history-back href="/fallback/"> goes back when there is history,
  // otherwise follows its real href (which works with CSP and no history).
  document.body.addEventListener('click', function (event) {
    var back = event.target.closest('[data-history-back]');
    if (back && window.history.length > 1) {
      event.preventDefault();
      window.history.back();
    }
  });
  // LV-5: <form data-loading-label="…"> shows a busy state on submit (button
  // disabled + label swap + an indeterminate progress bar) for requests with
  // no client-visible progress of their own (e.g. server-side KMZ parsing),
  // so a slow response does not look hung. The native submission still
  // proceeds and reloads the page normally; without JavaScript the form still
  // works, it just shows no feedback while it waits.
  document.body.addEventListener('submit', function (event) {
    var form = event.target.closest('form[data-loading-label]');
    if (!form) return;
    var button = form.querySelector('button[type="submit"]');
    if (button) {
      button.disabled = true;
      button.textContent = form.dataset.loadingLabel;
    }
    var progress = form.querySelector('[data-loading-progress]');
    if (progress) progress.classList.remove('d-none');
  });

  // LV-40: open the tab named by the URL hash (#tab-…). A redirect that lands on
  // a detail page with a hash (e.g. after uploading a document from a fiche,
  // which returns to costcenter-detail#tab-documents) then shows the right tab
  // instead of the default Summary one. Harmless when the tab is absent.
  var tabHash = window.location.hash;
  if (tabHash && /^#tab-[\w-]+$/.test(tabHash) && window.bootstrap && bootstrap.Tab) {
    var tabTrigger = document.querySelector(
      '[data-bs-toggle="tab"][data-bs-target="' + tabHash + '"]'
    );
    if (tabTrigger) bootstrap.Tab.getOrCreateInstance(tabTrigger).show();
  }

  // LV-34/LV-56: the cost-center "responsible type" picker shows only the
  // *extra* field its choice needs (operator / external contact) on top of
  // the contract administrator name, which is always required and always
  // visible -- not part of this toggle. Delegated so it works on the full
  // page and inside the HTMX modal alike.
  function applyResponsibleType(select) {
    var groups = {
      administrator: [],
      operator: ['div_id_responsible_operator'],
      external: ['div_id_responsible_contact_name', 'div_id_responsible_contact_email'],
    };
    var all = [
      'div_id_responsible_operator',
      'div_id_responsible_contact_name',
      'div_id_responsible_contact_email',
    ];
    var show = groups[select.value] || [];
    all.forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.style.display = show.indexOf(id) >= 0 ? '' : 'none';
    });
  }
  window.initResponsibleType = function () {
    var select = document.getElementById('id_responsible_type');
    if (select) applyResponsibleType(select);
  };
  document.body.addEventListener('change', function (event) {
    if (event.target && event.target.id === 'id_responsible_type') {
      applyResponsibleType(event.target);
    }
  });
  window.initResponsibleType();
})();

/* `UX-08`: la densidad de las tablas, recordada por persona.
 *
 * El estado inicial lo pone `theme-init.js` antes de pintar; acá sólo vive el
 * conmutador. Mismo reparto que el tema, y por el mismo motivo: aplicarlo
 * después de la primera pintura haría saltar la lista a la vista.
 *
 * `localStorage` **lanza** en una ventana privada, así que la escritura va
 * envuelta y el fallo es benigno: la preferencia no se recuerda entre visitas,
 * pero el botón sigue funcionando en ésta. Lo que no puede pasar es que la
 * excepción corte la función y deje el botón rotulado al revés.
 */
(function () {
  'use strict';
  var toggle = document.getElementById('density-toggle');
  if (!toggle) return;

  function paint() {
    var compact =
      document.documentElement.getAttribute('data-density') === 'compact';
    toggle.setAttribute('aria-pressed', compact ? 'true' : 'false');
    toggle.title = compact ? toggle.dataset.labelComfortable : toggle.dataset.labelCompact;
  }

  toggle.addEventListener('click', function () {
    var h = document.documentElement;
    var compact = h.getAttribute('data-density') === 'compact';
    if (compact) h.removeAttribute('data-density');
    else h.setAttribute('data-density', 'compact');
    try {
      localStorage.setItem('density', compact ? 'comfortable' : 'compact');
    } catch (error) {
      /* Ventana privada: no se recuerda, pero la vista actual ya cambió. */
    }
    paint();
  });

  paint();
})();

/* Formularios que preguntan antes de enviar (`R5`).
 *
 * `<form data-confirm="…">` y no `onsubmit="…"`: la política de seguridad de
 * contenido de esta aplicación no lleva `unsafe-inline` en `script-src`, así
 * que un manejador escrito en el atributo **no se ejecuta en producción** — el
 * formulario se enviaría sin preguntar y la pantalla parecería tener una
 * confirmación que no tiene. Peor que no tenerla.
 *
 * Delegado en `document` y no enganchado a cada formulario: los que llegan por
 * htmx después de la carga quedan cubiertos sin volver a inicializar nada.
 *
 * ⚠️ **Un solo manejador** (`LV-264`). Había otro igual sobre `document.body`, más
 * arriba, y como el envío sube de `body` a `document` la pregunta salía **dos
 * veces** — y la segunda aun después de contestar «Cancelar» a la primera. Por
 * eso además `defaultPrevented`: si alguien ya canceló el envío, no se pregunta.
 */
(function () {
  'use strict';
  document.addEventListener('submit', function (event) {
    var form = event.target;
    if (event.defaultPrevented) return;
    if (!form || !form.dataset || !form.dataset.confirm) return;
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
})();

/* LV-263 · Descargar el informe en PDF.
 *
 * `<button data-print data-print-title="…">` abre el diálogo de impresión, donde
 * se elige «Guardar como PDF». El título del documento se cambia mientras dura
 * el diálogo porque **es el nombre que el navegador propone para el archivo**:
 * sin esto se guarda como «JEJ-…-2026-09 - AeroControl.pdf». Se restaura en
 * `afterprint`, que corre también cuando se cancela el diálogo. */
(function () {
  'use strict';
  document.addEventListener('click', function (event) {
    var button = event.target.closest('[data-print]');
    if (!button) return;
    event.preventDefault();
    var original = document.title;
    if (button.dataset.printTitle) document.title = button.dataset.printTitle;
    window.addEventListener('afterprint', function restore() {
      document.title = original;
      window.removeEventListener('afterprint', restore);
    });
    window.print();
  });
})();

/* LV-318 y LV-518: errores de formulario con teclado. Al volver con errores el foco va al
 * resumen (en el modal ya lo lleva al primer campo el `htmx:afterSwap` de arriba). Cada enlace
 * del resumen enfoca su campo: un grupo de casillas no tiene `id` propio y un campo puede estar
 * dentro de un `<details>` cerrado, y ahí el ancla del navegador no mueve el foco. */
(function () {
  'use strict';
  var CONTROLS = 'input:not([type="hidden"]), select, textarea, button';
  var summary = document.getElementById('form-error-summary');
  if (summary && !summary.closest('.modal')) summary.focus();

  document.addEventListener('click', function (event) {
    var link = event.target.closest('#form-error-summary a');
    if (!link) return;
    var scope = link.closest('form') || document;
    var target = document.getElementById(link.hash.slice(1)) ||
      scope.querySelector('[name="' + link.hash.slice('#id_'.length) + '"]');
    if (target && !target.matches(CONTROLS)) target = target.querySelector(CONTROLS);
    if (!target) return;
    event.preventDefault();
    for (var box = target.closest('details'); box; box = box.parentElement.closest('details')) {
      box.open = true;
    }
    target.focus();
  });
})();
