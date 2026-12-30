"""LV-672: who can reach Django's `/admin/` when the app is published on the internet.

``ADMIN_ACCESS`` is ``all`` (default, nothing changes), ``tailnet`` or ``off``.
A refused request gets the same 404 as any address that does not exist.

``tailnet`` requires the ``Tailscale-User-Login`` header that ``tailscale serve``
adds for tailnet users and never for Funnel visitors. It demands the header
instead of looking for the Funnel marker, so anything unexpected fails closed.
This relies on gunicorn listening on 127.0.0.1 only: the proxy strips incoming
``Tailscale-*`` headers, a direct client could write them itself.
"""

from django.conf import settings
from django.http import HttpResponseNotFound
from django.template.loader import render_to_string

IDENTITY_HEADER = "Tailscale-User-Login"


def _is_admin_path(path):
    return path == "/admin" or path.startswith("/admin/")


def _allowed(request):
    mode = settings.ADMIN_ACCESS
    if mode == "all":
        return True
    if mode == "tailnet":
        return bool(request.headers.get(IDENTITY_HEADER))
    # "off", and any mistyped value: closed.
    return False


class AdminAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if _is_admin_path(request.path_info) and not _allowed(request):
            # Rendered without request: this runs before sessions and authentication.
            return HttpResponseNotFound(render_to_string("404.html"))
        return self.get_response(request)
