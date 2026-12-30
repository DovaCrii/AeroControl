"""LV-673: API tokens that expire.

``API_TOKEN_MAX_AGE_DAYS`` counts from ``Token.created`` (0 = never, the
default). Kept apart from ``apps.core.api``: DRF imports the authentication class
while it is still building ``APIView``, which that module needs.
"""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import AuthenticationFailed


def token_expired(token):
    days = settings.API_TOKEN_MAX_AGE_DAYS
    return days > 0 and token.created <= timezone.now() - timedelta(days=days)


class ExpiringTokenAuthentication(TokenAuthentication):
    def authenticate_credentials(self, key):
        user, token = super().authenticate_credentials(key)
        if token_expired(token):
            raise AuthenticationFailed(_("The token has expired."))
        return user, token
