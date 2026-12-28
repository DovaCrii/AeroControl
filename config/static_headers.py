"""Cache lifetime for static files served without a content hash (LV-613)."""

import posixpath

DAY = 86400

# CSS `url()` references are not rewritten to hashed names (see
# `config/static_storage.py`), so fonts and backgrounds were revalidated every
# minute. CSS and JavaScript are deliberately absent: they keep WhiteNoise's
# short default, so an unhashed copy never outlives a deploy.
MAX_AGE_BY_EXTENSION = {
    ".woff2": 7 * DAY,
    ".woff": 7 * DAY,
    ".svg": DAY,
    ".webp": DAY,
    ".png": DAY,
    ".jpg": DAY,
    ".ico": DAY,
}


def add_static_cache_headers(headers, path, url):
    """`WHITENOISE_ADD_HEADERS_FUNCTION`: never shortens a hashed file."""
    max_age = MAX_AGE_BY_EXTENSION.get(posixpath.splitext(url)[1].lower())
    if max_age and "immutable" not in headers.get("Cache-Control", ""):
        headers["Cache-Control"] = f"max-age={max_age}, public"
