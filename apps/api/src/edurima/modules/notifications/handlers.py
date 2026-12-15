"""Job handlers: react to other modules' events by sending emails.

Subscriptions (event topic -> job kind) are declared at the bottom. Payload
shapes are documented in ``docs/architecture/events.md``. Handlers are
idempotent at the queue level (one job per event and subscriber); sending the
same email twice after a crash is acceptable for these messages.
"""

from typing import Any

from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext, job_handler, subscribe
from edurima.modules.notifications.mailer import Message, get_mailer
from edurima.modules.notifications.render import render


async def _send(template: str, payload: dict[str, Any], context: dict[str, Any]) -> None:
    """Render ``template`` in the recipient's language and send it."""
    subject, html, text = render(template, payload.get("locale", "ar"), context)
    await get_mailer().send(Message(to=payload["email"], subject=subject, html=html, text=text))


@job_handler("notifications.send_verification_email")
async def send_verification_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the link that confirms a new account's address."""
    locale = payload.get("locale", "ar")
    # Link to the web app's verify page; the token is single-use and expires.
    link = f"{get_settings().web_base_url}/{locale}/verify-email?token={payload['token']}"
    await _send(
        "verify_email",
        payload,
        {"name": payload["name"], "link": link, "expires_hours": payload["expires_hours"]},
    )


@job_handler("notifications.send_password_reset_email")
async def send_password_reset_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the single-use password reset link."""
    locale = payload.get("locale", "ar")
    link = f"{get_settings().web_base_url}/{locale}/reset-password?token={payload['token']}"
    await _send(
        "reset_password",
        payload,
        {"name": payload["name"], "link": link, "expires_minutes": payload["expires_minutes"]},
    )


@job_handler("notifications.send_session_reminder")
async def send_session_reminder(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Remind an enrolled student that a live session starts soon (enqueued by cohorts)."""
    await _send(
        f"session_reminder_{payload['kind']}",
        payload,
        {
            k: payload[k]
            for k in ("name", "session_title", "cohort_name", "starts_local", "timezone", "link")
        },
    )


@job_handler("notifications.send_payment_receipt")
async def send_payment_receipt(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the receipt when a payment is confirmed (enqueued by billing, #114)."""
    locale = payload.get("locale", "ar")
    await _send(
        "payment_receipt",
        payload,
        {
            "name": payload["name"],
            "order_number": payload["order_number"],
            "course_title": payload["course_title"],
            "cohort_name": payload["cohort_name"],
            "amount": format_money(payload["amount_minor"], payload["currency"], locale),
            "paid_on": payload["paid_at"][:10],
            "link": f"{get_settings().web_base_url}/{locale}/dashboard",
        },
    )


def format_money(minor: int, currency: str, locale: str) -> str:
    """Amount for emails, e.g. "EGP 4,500" / "4,500 ج.م." (minor units in)."""
    amount = minor / 100
    number = f"{amount:,.0f}" if minor % 100 == 0 else f"{amount:,.2f}"
    if locale == "ar":
        return f"{number} {'ج.م.' if currency == 'EGP' else '$'}"
    return f"{currency} {number}"


# Event subscriptions: which events trigger which emails.
subscribe("auth.verification_requested", "notifications.send_verification_email")
subscribe("auth.password_reset_requested", "notifications.send_password_reset_email")
