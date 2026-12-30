"""LV-673: changing a password revokes the person's API tokens."""

from django.contrib.auth.password_validation import MinimumLengthValidator
from rest_framework.authtoken.models import Token


class RevokingMinimumLengthValidator(MinimumLengthValidator):
    """The stock length rule plus a ``password_changed()`` hook.

    Django calls it when a password set with ``set_password()`` is saved (the web
    form, ``/admin/`` and ``changepassword``), not when it only upgrades the hash
    at sign-in, which a signal on ``User`` could not tell apart.
    """

    def password_changed(self, password, user=None):
        if user is not None and user.pk is not None:
            Token.objects.filter(user=user).delete()
