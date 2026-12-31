"""A form drawn field by field also has to draw its non-field errors (LV-682).

``generic/_form_errors.html`` leaves them to crispy, which never sees them when
the template renders one ``as_crispy_field`` at a time: "Save" failed in silence.
"""

from django.conf import settings

TEMPLATES = settings.BASE_DIR / "templates"


def test_field_by_field_forms_draw_non_field_errors():
    checked = []
    silent = []
    for path in sorted(TEMPLATES.rglob("*.html")):
        html = path.read_text(encoding="utf-8")
        if "as_crispy_field" in html and "generic/_form_errors.html" in html:
            checked.append(path)
            if "non_field_errors" not in html:
                silent.append(path.name)
    assert checked
    assert not silent
