"""LV-673: API tokens expire, are revoked and can be switched off."""

from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

PASSWORD = "a-long-test-passphrase-1"
NEW_PASSWORD = "another-long-passphrase-2"


@pytest.fixture(autouse=True)
def _fresh_throttle():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def person(django_user_model):
    return django_user_model.objects.create_user("token-person", password=PASSWORD)


def aged_token(user, days):
    token = Token.objects.create(user=user)
    Token.objects.filter(pk=token.pk).update(
        created=timezone.now() - timedelta(days=days)
    )
    return token


def call_api(client, token):
    # The API index is a plain view; this one authenticates through DRF.
    return client.get(
        reverse("api-v1-registry-aircraft"),
        headers={"Authorization": f"Token {token.key}"},
    )


def ask_for_token(client, user):
    return client.post(
        reverse("api-token"), {"username": user.username, "password": PASSWORD}
    )


@pytest.mark.django_db
def test_without_a_maximum_age_an_old_token_still_works(client, person, settings):
    settings.API_TOKEN_MAX_AGE_DAYS = 0
    token = aged_token(person, days=4000)
    # 403: authenticated, just without the permission.
    assert call_api(client, token).status_code == 403
    assert ask_for_token(client, person).json()["token"] == token.key


@pytest.mark.django_db
def test_an_expired_token_is_refused(client, person, settings):
    settings.API_TOKEN_MAX_AGE_DAYS = 30
    response = call_api(client, aged_token(person, days=31))
    assert response.status_code == 401


@pytest.mark.django_db
def test_a_recent_token_is_accepted(client, person, settings):
    settings.API_TOKEN_MAX_AGE_DAYS = 30
    assert call_api(client, aged_token(person, days=29)).status_code == 403


@pytest.mark.django_db
def test_asking_again_replaces_an_expired_token(client, person, settings):
    settings.API_TOKEN_MAX_AGE_DAYS = 30
    old = aged_token(person, days=31)
    new_key = ask_for_token(client, person).json()["token"]
    assert new_key != old.key
    assert list(Token.objects.values_list("key", flat=True)) == [new_key]


@pytest.mark.django_db
def test_the_web_password_change_revokes_the_token(client, person):
    Token.objects.create(user=person)
    client.force_login(person)
    response = client.post(
        reverse("password_change"),
        {
            "old_password": PASSWORD,
            "new_password1": NEW_PASSWORD,
            "new_password2": NEW_PASSWORD,
        },
    )
    assert response.status_code == 302
    assert not Token.objects.filter(user=person).exists()


@pytest.mark.django_db
def test_upgrading_an_old_hash_at_sign_in_keeps_the_token(person, settings):
    settings.PASSWORD_HASHERS = [
        "django.contrib.auth.hashers.PBKDF2PasswordHasher",
        "django.contrib.auth.hashers.MD5PasswordHasher",
    ]
    person.password = make_password(PASSWORD, hasher="md5")
    person.save()
    Token.objects.create(user=person)
    assert person.check_password(PASSWORD)
    person.refresh_from_db()
    assert person.password.startswith("pbkdf2_")
    assert Token.objects.filter(user=person).exists()


@pytest.mark.django_db
def test_the_token_endpoint_can_be_closed(client, person, settings):
    settings.API_TOKEN_ENDPOINT_ENABLED = False
    assert ask_for_token(client, person).status_code == 404
    assert client.get(reverse("api-token")).status_code == 404
    assert not Token.objects.exists()


@pytest.mark.django_db
def test_command_lists_without_keys(person, settings):
    settings.API_TOKEN_MAX_AGE_DAYS = 30
    token = aged_token(person, days=31)
    out = StringIO()
    call_command("api_tokens", stdout=out)
    assert "token-person" in out.getvalue()
    assert "expired=yes" in out.getvalue()
    assert token.key not in out.getvalue()


@pytest.mark.django_db
def test_command_revokes_one_user(person, django_user_model):
    other = django_user_model.objects.create_user("other-person")
    Token.objects.create(user=person)
    Token.objects.create(user=other)
    call_command("api_tokens", revoke="token-person", stdout=StringIO())
    assert list(Token.objects.values_list("user__username", flat=True)) == [
        "other-person"
    ]


@pytest.mark.django_db
def test_command_rejects_an_unknown_user():
    with pytest.raises(CommandError):
        call_command("api_tokens", revoke="nobody", stdout=StringIO())
