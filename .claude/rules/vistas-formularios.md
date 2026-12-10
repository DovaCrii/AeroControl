---
paths:
  - "apps/**/views.py"
  - "apps/**/forms.py"
  - "apps/**/views/*.py"
  - "templates/**/*.html"
---

# Reglas de vistas y formularios

Aplica al tocar vistas, formularios y plantillas. Texto movido sin cambios desde `AGENTS.md` § Lecciones operativas (índice allí); tiene su misma autoridad.

**Antes de agregar un método a una clase larga, listar los que ya tiene.** Pasó **dos veces el mismo día**: se insertó un `get_context_data` en `FlightPermissionList` y un `save` en `DocumentForm`, y las dos clases ya tenían uno más abajo — Python se queda con la última definición, así que el método nuevo **no se ejecuta y no hay error ninguno**. El síntoma es una clave que no llega al contexto o un campo que se guarda vacío, y se busca en el lugar equivocado. Un `Select-String "^    def "` sobre el rango de la clase cuesta un segundo.

**Agregar un campo al `Meta.fields` de un formulario obliga a agregarlo a la plantilla.** Varias plantillas de este repo dibujan campo por campo (`{{ form.x|as_crispy_field }}`) en vez de recorrer el formulario, así que un campo declarado y no dibujado llega vacío en cada POST y **se guarda vacío**. Es `LV-211`, que borraba cinco campos al editar un centro de costo, y se repitió como riesgo en `LV-224` con el motivo de excepción del plazo — un campo cuyo contenido se pierde justo cuando alguien se tomó el trabajo de escribirlo. Al sumar un campo, buscar la plantilla y comprobar si lista campos; si lo hace, sumarlo ahí y dejar un test de que está.

**`render(request, ...)` corre los context processors, así que una página de error no es autónoma por no extender `base.html`.** La pantalla de CSRF (`LV-215`) tenía la plantilla limpia y seguía pidiendo `request.user.has_perm(...)` y una consulta a la base, por el context processor de `compliance`. En el servidor no estalla —`AuthenticationMiddleware` deja un `AnonymousUser`— pero es apoyar la página de error en el orden de los middleware. En una vista de error, `render_to_string` **sin** `request`: no ejecuta ningún context processor.
