"""LV-613: compressed HTML, and a cache lifetime for unhashed static files."""

import gzip
import importlib
import re

import pytest
from django.http import HttpResponse, StreamingHttpResponse
from django.test import Client, RequestFactory
from django.urls import reverse
from whitenoise import WhiteNoise

from apps.core.compression import HtmlGZipMiddleware
from config.static_headers import add_static_cache_headers

PAGE = "<p>operations</p>" * 100


def _through(response):
    request = RequestFactory().get("/", HTTP_ACCEPT_ENCODING="gzip")
    return HtmlGZipMiddleware(lambda _: response)(request)


@pytest.mark.django_db
def test_pages_are_compressed_and_the_forms_still_pass_csrf(django_user_model):
    django_user_model.objects.create_user("zipped", password="password-613-x")
    client = Client(enforce_csrf_checks=True)

    response = client.get(reverse("login"), HTTP_ACCEPT_ENCODING="gzip")

    assert response["Content-Encoding"] == "gzip"
    assert "Accept-Encoding" in response["Vary"]
    assert response.has_header("Content-Security-Policy-Report-Only") or (
        response.has_header("Content-Security-Policy")
    )
    html = gzip.decompress(response.content).decode()
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)[1]
    posted = client.post(
        reverse("login"),
        {
            "csrfmiddlewaretoken": token,
            "username": "zipped",
            "password": "password-613-x",
        },
    )
    assert posted.status_code == 302


@pytest.mark.django_db
def test_a_client_without_gzip_gets_plain_html(client):
    response = client.get(reverse("login"))

    assert not response.has_header("Content-Encoding")
    assert b"csrfmiddlewaretoken" in response.content


@pytest.mark.parametrize(
    "response",
    [
        HttpResponse(PAGE, content_type="text/csv"),
        HttpResponse(PAGE, content_type="application/pdf"),
        StreamingHttpResponse(iter([PAGE]), content_type="text/html"),
    ],
    ids=["csv", "pdf", "stream"],
)
def test_downloads_and_streams_are_left_alone(response):
    assert not _through(response).has_header("Content-Encoding")


def _cache_control(tmp_path, name):
    target = tmp_path / name
    target.write_bytes(b"x")
    app = WhiteNoise(
        None,
        root=str(tmp_path),
        prefix="static/",
        max_age=60,
        add_headers_function=add_static_cache_headers,
        immutable_file_test=r"\.[0-9a-f]{12}\.\w+$",
    )
    sent = {}
    body = app(
        {"REQUEST_METHOD": "GET", "PATH_INFO": f"/static/{name}"},
        lambda status, headers: sent.update(headers),
    )
    getattr(body, "close", lambda: None)()
    return sent["Cache-Control"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("font.woff2", "max-age=604800, public"),
        ("background.svg", "max-age=86400, public"),
        ("photo.webp", "max-age=86400, public"),
        ("app.css", "max-age=60, public"),
        ("app.js", "max-age=60, public"),
    ],
)
def test_only_unhashed_fonts_and_images_live_longer(tmp_path, name, expected):
    assert _cache_control(tmp_path, name) == expected


def test_a_hashed_file_stays_immutable(tmp_path):
    assert "immutable" in _cache_control(tmp_path, "logo.0123456789ab.svg")


def test_production_uses_the_static_cache_rule(monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS", "testserver")

    prod = importlib.import_module("config.settings.prod")

    assert prod.WHITENOISE_ADD_HEADERS_FUNCTION is add_static_cache_headers
