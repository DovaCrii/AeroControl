"""LV-672: `/admin/` can be limited to the tailnet or switched off."""

import pytest

ADMIN_URLS = ["/admin", "/admin/", "/admin/login/"]
TAILNET = {"Tailscale-User-Login": "someone@example.com"}


@pytest.mark.django_db
@pytest.mark.parametrize("url", ADMIN_URLS)
def test_default_leaves_admin_reachable(client, url):
    assert client.get(url).status_code != 404


@pytest.mark.django_db
@pytest.mark.parametrize("url", ADMIN_URLS)
@pytest.mark.parametrize("headers", [{}, {"Tailscale-Funnel-Request": "?1"}])
def test_tailnet_hides_admin_without_identity(client, settings, url, headers):
    settings.ADMIN_ACCESS = "tailnet"
    assert client.get(url, headers=headers).status_code == 404
    assert client.post(url, headers=headers).status_code == 404


@pytest.mark.django_db
def test_tailnet_lets_an_identified_user_in(client, admin_client, settings):
    settings.ADMIN_ACCESS = "tailnet"
    assert client.get("/admin/login/", headers=TAILNET).status_code == 200
    assert admin_client.get("/admin/", headers=TAILNET).status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize("mode", ["off", "tailnett"])
@pytest.mark.parametrize("url", ADMIN_URLS)
def test_off_and_unknown_values_close_admin(admin_client, settings, mode, url):
    settings.ADMIN_ACCESS = mode
    assert admin_client.get(url, headers=TAILNET).status_code == 404


@pytest.mark.django_db
def test_the_rest_of_the_app_is_not_affected(client, settings):
    settings.ADMIN_ACCESS = "off"
    assert client.get("/accounts/login/").status_code == 200
