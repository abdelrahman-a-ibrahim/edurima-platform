"""Identity provider port: "sign in with Google" (#82).

Business code depends only on :class:`IdentityProvider`. The Google
implementation lives in ``edurima.adapters.google``. Sign-in with Google is on
when ``GOOGLE_CLIENT_ID`` and ``GOOGLE_CLIENT_SECRET`` are set.
"""

from dataclasses import dataclass
from typing import Protocol

from edurima.core.config import Settings


class IdentityProviderError(Exception):
    """The provider refused, is unreachable, or answered something we don't trust."""


@dataclass(frozen=True)
class ExternalIdentity:
    """Who the provider says just signed in (already verified by the adapter)."""

    # The provider's permanent id for the account; the email can change.
    subject: str
    email: str
    full_name: str
    # The provider checked that the person owns the email at some point.
    email_verified: bool
    # The provider runs this mailbox today (Gmail or Google Workspace), so the
    # email proves ownership now. Needed to link an account that exists already.
    email_authoritative: bool


class IdentityProvider(Protocol):
    """An OpenID Connect provider using the authorization code flow with PKCE."""

    def authorize_url(self, *, state: str, nonce: str, code_challenge: str) -> str:
        """Where to send the browser to sign in."""
        ...

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalIdentity:
        """Trade the one-time ``code`` for a verified identity.

        Raises:
            IdentityProviderError: Anything that stops us from trusting the answer.
        """
        ...


def create_google_provider(settings: Settings) -> IdentityProvider | None:
    """Google, or ``None`` when no client is configured (the feature is off)."""
    if not settings.google_enabled:
        return None
    from edurima.adapters.google import GoogleProvider

    # Both are set: google_enabled checked them.
    assert settings.google_client_id and settings.google_client_secret  # noqa: S101
    return GoogleProvider(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        redirect_uri=settings.google_redirect_uri,
    )
