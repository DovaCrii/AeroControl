"""LV-673: list the API tokens, or revoke one person's. Keys are never printed."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.core.api_tokens import token_expired


class Command(BaseCommand):
    help = "List API tokens (without their keys) or revoke a user's token."

    def add_arguments(self, parser):
        parser.add_argument(
            "--revoke", metavar="USERNAME", help="Delete this user's token."
        )

    def handle(self, *args, **options):
        username = options["revoke"]
        if username is not None:
            self._revoke(username)
            return
        tokens = Token.objects.select_related("user").order_by("created")
        for token in tokens:
            age = (timezone.now() - token.created).days
            self.stdout.write(
                f"{token.user.get_username()}  "
                f"created={timezone.localtime(token.created):%Y-%m-%d}  "
                f"age_days={age}  "
                f"active={'yes' if token.user.is_active else 'no'}  "
                f"expired={'yes' if token_expired(token) else 'no'}"
            )
        self.stdout.write(f"{len(tokens)} token(s).")

    def _revoke(self, username):
        User = get_user_model()
        try:
            user = User.objects.get(**{User.USERNAME_FIELD: username})
        except User.DoesNotExist as error:
            raise CommandError(f"No user named {username!r}.") from error
        removed, _ = Token.objects.filter(user=user).delete()
        self.stdout.write(f"Revoked {removed} token(s) of {username}.")
