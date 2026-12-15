"""Send every email template, in both languages, to the local Mailpit for review.

Runs the real job handlers with sample payloads, so the result is what students
receive. Local only: refuses to run unless SMTP points at this machine.

    SMTP_HOST=localhost SMTP_PORT=1025 uv run python scripts/preview_emails.py
"""

import asyncio
from typing import Any
from uuid import uuid4

from edurima.core.config import get_settings
from edurima.core.queue.registry import JobContext
from edurima.modules.notifications import handlers as h


def payload(locale: str) -> dict[str, Any]:
    """Sample data covering what every template needs."""
    ar = locale == "ar"
    titles = ("Why Kubernetes", "Kubernetes architecture", "Workloads and resources")
    web = get_settings().web_base_url
    return {
        "email": f"preview-{locale}@example.com",
        "locale": locale,
        "name": "سارة علي" if ar else "Sara Ali",
        "token": "preview",
        "expires_hours": 48,
        "expires_minutes": 30,
        "course_title": "Kubernetes from zero to production",
        "cohort_name": "Kubernetes، مجموعة يناير 2027" if ar else "Kubernetes, January 2027 group",
        "session_title": titles[0],
        "starts_at": "2027-01-24T18:00:00+00:00",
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
            {"title_en": t, "title_ar": t, "starts_at": f"2027-01-{24 + i:02d}T18:00:00+00:00"}
            for i, t in enumerate(titles)
        ],
    }


async def main() -> None:
    """Send the seven emails in Arabic, then in English."""
    if get_settings().smtp_host not in ("localhost", "127.0.0.1"):
        raise SystemExit("Refusing to send previews: SMTP_HOST is not local.")
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    for locale in ("ar", "en"):
        data = payload(locale)
        await h.send_verification_email(ctx, data)
        await h.send_password_reset_email(ctx, data)
        await h.send_instapay_instructions(ctx, data)
        await h.send_payment_receipt(ctx, data)
        await h.send_session_reminder(ctx, {**data, "kind": "24h"})
        await h.send_session_reminder(ctx, {**data, "kind": "1h"})
        await h.send_recording_available(ctx, data)
    print("Sent 14 emails. Open http://localhost:8025")


if __name__ == "__main__":
    asyncio.run(main())
