"""Email rendering and the notification handlers (#109, #110)."""

from uuid import uuid4

import pytest

from edurima.core.queue.registry import JobContext
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.notifications.render import render


@pytest.mark.parametrize("template", ["verify_email", "reset_password"])
@pytest.mark.parametrize("locale", ["en", "ar"])
def test_every_template_renders_in_both_languages(template: str, locale: str) -> None:
    ctx = {"name": "Ahmed", "link": "https://x/y", "expires_hours": 48, "expires_minutes": 30}
    subject, html, text = render(template, locale, ctx)
    # Subject, HTML and plain-text parts are all produced and contain the link.
    assert subject and "https://x/y" in html and "https://x/y" in text
    # Arabic emails are right-to-left; English left-to-right.
    assert f'dir="{"rtl" if locale == "ar" else "ltr"}"' in html


def test_user_values_are_html_escaped() -> None:
    _, html, _ = render(
        "verify_email", "en", {"name": "<script>x</script>", "link": "l", "expires_hours": 1}
    )
    assert "<script>" not in html


def test_unknown_locale_falls_back_to_arabic() -> None:
    subject, _, _ = render("verify_email", "fr", {"name": "A", "link": "l", "expires_hours": 1})
    assert subject == "أكّد بريدك الإلكتروني على إديوريما"


async def test_verification_handler_sends_localised_link(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    payload = {
        "email": "a@x.com",
        "name": "Ahmed",
        "locale": "ar",
        "token": "tok123",
        "expires_hours": 48,
    }
    await handlers.send_verification_email(ctx, payload)

    # One email, to the right address, with a link to the Arabic verify page.
    assert len(mailer.sent) == 1
    assert mailer.sent[0].to == "a@x.com"
    assert "/ar/verify-email?token=tok123" in mailer.sent[0].text


async def test_payment_receipt_in_both_languages(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    base = {
        "email": "a@x.com",
        "name": "Mona",
        "order_number": "4316162B",
        "course_title": "Kubernetes",
        "cohort_name": "January 2027",
        "amount_minor": 450000,
        "currency": "EGP",
        "paid_at": "2026-12-15T10:00:00+00:00",
    }
    await handlers.send_payment_receipt(ctx, {**base, "locale": "en"})
    await handlers.send_payment_receipt(ctx, {**base, "locale": "ar"})

    en, ar = mailer.sent
    # Order number, amount and the localised dashboard link are in the receipt.
    assert "4316162B" in en.text and "EGP 4,500" in en.text and "/en/dashboard" in en.text
    assert "4,500 ج.م." in ar.text and "/ar/dashboard" in ar.text
