"""Gzip for the HTML the app renders (LV-613)."""

from django.middleware.gzip import GZipMiddleware


class HtmlGZipMiddleware(GZipMiddleware):
    """Django's GZipMiddleware, limited to rendered HTML.

    Downloads and streamed or file responses are left alone: most are already
    compressed formats, and compressing a stream drops its `Content-Length`.
    Static files do not pass through here (WhiteNoise serves them earlier,
    pre-compressed).

    BREACH: the CSRF token is masked differently in every response, and
    Django's middleware pads each gzip stream with a random number of bytes.
    """

    def process_response(self, request, response):
        content_type = response.get("Content-Type", "")
        if response.streaming or not content_type.startswith("text/html"):
            return response
        return super().process_response(request, response)
