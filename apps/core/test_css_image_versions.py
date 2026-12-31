"""SVG images referenced from CSS carry a content version (LV-680).

``collectstatic`` does not rewrite ``url()`` to hashed names (see
``config/static_storage.py``) and SVG files are cached for a day, so a redrawn
image kept showing the old drawing after a deploy.
"""

import hashlib
import re

from django.conf import settings

CSS = settings.BASE_DIR / "static" / "css"
REFERENCE = re.compile(
    r"""url\(\s*["']?(\.\./img/[^"')?]+\.svg)(\?v=([0-9a-f]+))?["']?\s*\)"""
)


def _version(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:8]


def test_every_svg_in_css_is_versioned_with_its_content():
    wrong = []
    found = 0
    for sheet in sorted(CSS.glob("*.css")):
        for target, _, version in REFERENCE.findall(sheet.read_text(encoding="utf-8")):
            found += 1
            expected = _version(sheet.parent / target)
            if version != expected:
                wrong.append(f"{sheet.name}: {target}?v={expected}")
    assert found, "the pattern no longer matches any reference"
    assert not wrong, "update these url() references:\n" + "\n".join(wrong)
