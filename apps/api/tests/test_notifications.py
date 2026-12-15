"""Email rendering and the notification handlers (#109, #110)."""

from uuid import uuid4

import pytest

from edurima.core.queue.registry import JobContext
from edurima.modules.notifications import handlers
from edurima.modules.notifications.format import format_money, format_when, zone_name
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.notifications.render import render

# Minimal context for every template (#110): each must render in both languages.
CONTEXTS: dict[str, dict[str, object]] = {
    "verify_email": {"name": "Ahmed", "link": "https://x/y", "expires_hours": 48},
    "reset_password": {"name": "Ahmed", "link": "https://x/y", "expires_minutes": 30},
    "session_reminder_24h": {
        "name": "Ahmed",
        "session_title": "Pods",
        "cohort_name": "Jan",
        "starts_local": "2027-01-24 20:00",
        "timezone": "Africa/Cairo",
        "link": "https://x/y",
    },
    "payment_receipt": {
        "name": "Ahmed",
        "order_number": "4316162B",
        "course_title": "Kubernetes",
        "cohort_name": "Jan",
        "amount": "EGP 4,500",
        "paid_on": "2026-12-15",
        "link": "https://x/y",
        "timezone": "Africa/Cairo",
        "schedule": [{"title": "Why Kubernetes", "when": "Sun 24 Jan 2027, 20:00"}],
    },
    "instapay_instructions": {
        "name": "Ahmed",
        "course_title": "Kubernetes",
        "cohort_name": "Jan",
        "pay_to": "edurima@instapay",
        "amount": "EGP 4,500",
        "reference_code": "EDU-7K3M9Q",
        "order_number": "4316162B",
        "hold_until": "Thu 17 Dec 2026, 13:53",
        "link": "https://x/y",
    },
    "recording_available": {
        "name": "Ahmed",
        "session_title": "Pods",
        "cohort_name": "Jan",
        "link": "https://x/y",
    },
}
CONTEXTS["session_reminder_1h"] = CONTEXTS["session_reminder_24h"]


@pytest.mark.parametrize("template", sorted(CONTEXTS))
@pytest.mark.parametrize("locale", ["en", "ar"])
def test_every_template_renders_in_both_languages(template: str, locale: str) -> None:
    subject, html, text = render(template, locale, CONTEXTS[template])
    # Subject, HTML and plain-text parts are all produced and contain the link.
    assert subject and "https://x/y" in html and "https://x/y" in text
    # Arabic emails are right-to-left; English left-to-right.
    assert f'dir="{"rtl" if locale == "ar" else "ltr"}"' in html
    # Outlook-safe ("bulletproof") button: the colour sits on a table cell.
    assert 'bgcolor="#0956ff"' in html
    # The full logo block image, on the left, with alt text for image-blocking clients.
    assert "/brand/email-lockup.png" in html and 'align="left"' in html and 'alt="Edurima' in html


def test_email_dates_and_money_in_each_language() -> None:
    # 18:00 UTC is 20:00 in Cairo in January.
    assert (
        format_when("2027-01-24T18:00:00+00:00", "Africa/Cairo", "en") == "Sun 24 Jan 2027, 20:00"
    )
    assert (
        format_when("2027-01-24T18:00:00+00:00", "Africa/Cairo", "ar")
        == "الأحد 24 يناير 2027، 8:00 م"
    )
    assert format_money(450000, "EGP", "ar") == "4,500 ج.م."
    assert (
        zone_name("Africa/Cairo", "ar") == "القاهرة" and zone_name("Asia/Riyadh", "en") == "Riyadh"
    )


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


async def test_reminder_shows_a_written_date_in_each_language(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    base = {
        "email": "a@x.com",
        "name": "Mona",
        "kind": "24h",
        "session_title": "Why Kubernetes",
        "cohort_name": "Jan",
        "starts_at": "2027-01-24T18:00:00+00:00",
        "timezone": "Africa/Cairo",
        "link": "https://x/y",
    }
    await handlers.send_session_reminder(ctx, {**base, "locale": "en"})
    await handlers.send_session_reminder(ctx, {**base, "locale": "ar"})

    en, ar = mailer.sent
    assert "Sun 24 Jan 2027, 20:00" in en.text and "Cairo" in en.text
    # Arabic text around it, but the technical title stays in English (#224).
    assert "الأحد 24 يناير 2027، 8:00 م" in ar.text and "Why Kubernetes" in ar.text
    # Desktop card width and a solid background colour for Outlook.
    assert 'width="720"' in ar.html and 'bgcolor="#0a2f8f"' in ar.html
