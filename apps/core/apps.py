from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Core"

    def ready(self):
        # `LV-514` (D3): la opción vacía de todo `<select>` de un campo con `choices` es
        # `BLANK_CHOICE_LABEL` de Django 6.1, y el catálogo español de Django no la traduce
        # (`msgstr ""`): salía «- Select an option -» en un formulario en español. Django deja
        # este punto único para eso (`fields/__init__.py`: «any app's ready() method can
        # overwrite BLANK_CHOICE_LABEL»). Se vuelve a declarar aquí, con el MISMO msgid, para que
        # `makemessages` lo extraiga del código del proyecto y su traducción no se marque como
        # obsoleta. No cambia el valor enviado (`""`) ni la validación: sólo el rótulo.
        from django.db.models import fields

        fields.BLANK_CHOICE_LABEL = _("- Select an option -")
