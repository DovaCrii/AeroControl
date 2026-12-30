"""LV-508: iconos de cabecera de grupo y segundo tono del menú."""

import re
from pathlib import Path

from django.conf import settings

from apps.core.navigation import NAV_GROUPS

BASE = Path(settings.BASE_DIR)


def _read(rel):
    return (BASE / rel).read_text(encoding="utf-8")


def test_app_js_draws_an_icon_for_exactly_the_menu_groups():
    """La lista vive en `app.js`: un grupo nuevo sin icono debe verse aquí."""
    found = re.search(r"NAV_GROUP_ICONS = \[([^\]]*)\]", _read("static/js/app.js"))

    assert re.findall(r"'([^']+)'", found.group(1)) == [g.key for g in NAV_GROUPS]


def test_the_second_tone_is_asked_by_the_symbol_and_falls_back_to_current_color():
    """Una regla CSS no alcanza el interior de un `<use>` externo: va en el símbolo."""
    groups = re.findall(
        r'<g class="ac-icon-detail"[^>]*>', _read("static/img/icons.svg")
    )

    assert len(groups) == 15  # LV-599: «Enlaces oficiales»; LV-669: «Documentos»
    assert all('stroke="var(--id-icon-detail, currentColor)"' in g for g in groups)


def test_the_sprite_has_no_scripts_nor_external_references():
    sprite = _read("static/img/icons.svg").lower()

    for marker in ("<script", "href=", "url(", "<image", "<foreignobject", " on"):
        assert marker not in sprite.split("<svg", 1)[1], marker
