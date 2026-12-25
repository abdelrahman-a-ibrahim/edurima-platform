"""Send every email template, in both languages, to the local Mailpit for review.

Runs the real job handlers with sample payloads, so the result is what students
receive. Local only: refuses to run unless SMTP points at this machine.

    SMTP_HOST=localhost SMTP_PORT=1025 uv run python scripts/preview_emails.py
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext
from edurima.modules.notifications import handlers as h


def starts_in(hours: float) -> str:
    """A lecture start this many hours from now (ISO, UTC)."""
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def payload(locale: str) -> dict[str, Any]:
    """Sample data covering what every template needs."""
    ar = locale == "ar"
    titles = ("Why Kubernetes", "Kubernetes architecture", "Workloads and resources")
    web = get_settings().web_base_url
    first = datetime(2027, 1, 24, 18, tzinfo=UTC)
    return {
        "email": f"preview-{locale}@example.com",
        "locale": locale,
        "name": "سارة علي" if ar else "Sara Ali",
        "token": "preview",
        "expires_hours": 48,
        "expires_minutes": 30,
        "course_title": "Kubernetes from zero to production",
        "cohort_name": "Kubernetes، مجموعة 24 يناير 2027"
        if ar
        else "Kubernetes, 24 January 2027 group",
        "session_title": titles[0],
        "cohort_starts_on": "2027-01-24",
        "timezone": "Africa/Cairo",
        "link": f"{web}/{locale}/dashboard",
        "order_id": str(uuid4()),
        "order_number": "18FE8614",
        "amount_minor": 450000,
        "currency": "EGP",
        "paid_at": "2026-12-15T17:42:00+00:00",
        "expires_at": "2026-12-17T17:42:00+00:00",
        "pay_to": "edurima@instapay",
        "reference_code": "EDU-7K3M9Q",
        "schedule": [
            {"title_en": t, "title_ar": t, "starts_at": (first + timedelta(weeks=i)).isoformat()}
            for i, t in enumerate(titles)
        ],
    }


async def main() -> None:
    """Send the previews in Arabic, then in English."""
    if get_settings().smtp_host not in ("localhost", "127.0.0.1"):
        raise SystemExit("Refusing to send previews: SMTP_HOST is not local.")
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    for locale in ("ar", "en"):
        data = payload(locale)
        await h.send_verification_email(ctx, data)
        await h.send_password_reset_email(ctx, data)
        await h.send_new_email(ctx, data)
        for done in (False, True):
            await h.send_email_change(ctx, {**data, "new_email": "m•••@example.com", "done": done})
        await h.send_instapay_instructions(ctx, data)
        await h.send_payment_receipt(ctx, data)
        await h.send_session_reminder(ctx, {**data, "kind": "24h", "starts_at": starts_in(24)})
        await h.send_session_reminder(ctx, {**data, "kind": "1h", "starts_at": starts_in(1)})
        # A student whose transfer was confirmed 20 minutes before the lecture.
        await h.send_session_reminder(ctx, {**data, "kind": "1h", "starts_at": starts_in(1 / 3)})
        await h.send_recording_available(ctx, data)
        for kind in ("given", "moved"):
            await h.send_place(ctx, {**data, "kind": kind, "student": ""})
        await h.send_group_message(
            ctx,
            {
                **data,
                "student": "",
                "author": "Ahmed Samy",
                "title": "Before Sunday",
                "body": "Install Docker first:\nhttps://docs.docker.com/get-docker/\n\nSee you!",
            },
        )
        for student in ("", "Omar Ali"):
            await h.send_certificate(ctx, {**data, "student": student})
        await h.send_waitlist_offer(
            ctx,
            {
                **data,
                "offer_expires_at": data["expires_at"],
                "link": f"{data['link'].rsplit('/', 1)[0]}/checkout/k8s-jan-2027",
            },
        )
        await h.send_community_activity(
            ctx,
            {
                **data,
                "kind": "comment",
                "actor": "Mona A.",
                "post_title": "Why does my pod restart?",
                "settings_link": data["link"],
            },
        )
    print("Sent 36 emails. Open http://localhost:8025")


if __name__ == "__main__":
    asyncio.run(main())
