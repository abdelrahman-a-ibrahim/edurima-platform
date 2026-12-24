"""Mailer port and adapters.

Business code never talks SMTP directly. ``get_mailer`` returns the adapter
configured by ``MAIL_BACKEND``: SMTP (Mailpit locally, Brevo in production,
any SMTP relay such as Amazon SES later) or an in-memory outbox for tests.
"""

from dataclasses import dataclass, field
from email.message import EmailMessage
from functools import lru_cache
from typing import Protocol

import aiosmtplib

from edurima.core.config import Settings, get_settings


@dataclass
class Message:
    """A rendered email ready to send."""

    to: str
    subject: str
    html: str
    text: str
    # Where "Reply" goes, when it is not the sender (requests from the web form).
    reply_to: str | None = None


class Mailer(Protocol):
    """Sends rendered messages."""

    async def send(self, message: Message) -> None:
        """Deliver ``message`` or raise (the job will be retried)."""
        ...


@dataclass
class MemoryMailer:
    """Keeps sent messages in a list (tests and local inspection)."""

    sent: list[Message] = field(default_factory=list)

    async def send(self, message: Message) -> None:
        """Record the message instead of sending it."""
        self.sent.append(message)


class SmtpMailer:
    """Sends through an SMTP relay with optional STARTTLS and authentication."""

    def __init__(self, settings: Settings) -> None:
        """Keep the SMTP connection settings."""
        self.settings = settings

    async def send(self, message: Message) -> None:
        """Build a multipart (text + HTML) email and submit it to the relay."""
        # Plain-text first, HTML alternative second: clients show the richest they support.
        email = EmailMessage()
        email["From"] = self.settings.mail_from
        email["To"] = message.to
        email["Subject"] = message.subject
        if message.reply_to:
            email["Reply-To"] = message.reply_to
        email.set_content(message.text)
        email.add_alternative(message.html, subtype="html")

        await aiosmtplib.send(
            email,
            hostname=self.settings.smtp_host,
            port=self.settings.smtp_port,
            username=self.settings.smtp_username,
            password=self.settings.smtp_password,
            start_tls=self.settings.smtp_starttls,
            timeout=20,
        )


@lru_cache
def get_mailer() -> Mailer:
    """Return the process-wide mailer chosen by ``MAIL_BACKEND``."""
    settings = get_settings()
    return MemoryMailer() if settings.mail_backend == "memory" else SmtpMailer(settings)
