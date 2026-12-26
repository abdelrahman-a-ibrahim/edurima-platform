"""Email rendering and the notification handlers (#109, #110)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from edurima.core.queue.registry import JobContext
from edurima.modules.notifications import handlers
from edurima.modules.notifications.format import (
    day_word,
    format_money,
    format_when,
    time_left,
)
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.notifications.render import render

# Minimal context for every template (#110): each must render in both languages.
CONTEXTS: dict[str, dict[str, object]] = {
    "verify_email": {"name": "Ahmed", "link": "https://x/y", "expires_hours": 48},
    "reset_password": {"name": "Ahmed", "link": "https://x/y", "expires_minutes": 30},
    "team_inbox_set": {"link": "https://x/y"},
    "transfer_address_changed": {
        "name": "Ahmed",
        "changed_by": "Mona",
        "old_address": "",
        "address": "academy@instapay",
        "holder": "Edurima",
        "link": "https://x/y",
    },
    "password_changed": {"name": "Ahmed", "link": "https://x/y"},
    "new_browser": {
        "name": "Ahmed",
        "student": "",
        "browser": "Chrome",
        "system": "Windows",
        "when": "Sat 26 Dec 2026, 14:00 Cairo time (GMT+2)",
        "link": "https://x/y",
    },
    "second_step_on": {"name": "Ahmed", "link": "https://x/y"},
    "second_step_off": {"name": "Ahmed", "link": "https://x/y"},
    "lead_received": {
        "name": "Mona",
        "from_email": "mona@company.com",
        "company": "Company",
        "phone": None,
        "team_size": 12,
        "org_type": "company",
        "students": None,
        "grades": None,
        "message": "We need training.",
        "kind_label": "team training",
        "question": False,
        "language": "English",
        "link": "https://x/y",
    },
    "session_reminder_24h": {
        "name": "Ahmed",
        "session_title": "Pods",
        "course_title": "Kubernetes",
        "cohort_name": "24 January 2027 group",
        "cohort_starts": "Sun 24 Jan 2027",
        "starts_local": "Sun 24 Jan 2027, 20:00 Cairo time (GMT+2)",
        "time_left": "in 1 hour",
        "day": "tomorrow",
        "check_link": "https://x/check",
        "link": "https://x/y",
    },
    "payment_receipt": {
        "name": "Ahmed",
        "order_number": "4316162B",
        "course_title": "Kubernetes",
        "cohort_name": "24 January 2027 group",
        "cohort_starts": "Sun 24 Jan 2027",
        "amount": "EGP 4,500",
        "paid_on": "2026-12-15",
        "link": "https://x/y",
        "timezone": "Africa/Cairo",
        "schedule": [{"title": "Why Kubernetes", "when": "Sun 24 Jan 2027, 20:00"}],
    },
    "instapay_instructions": {
        "name": "Ahmed",
        "course_title": "Kubernetes",
        "cohort_name": "24 January 2027 group",
        "cohort_starts": "Sun 24 Jan 2027",
        "pay_to": "edurima@instapay",
        "holder": "Edurima",
        "amount": "EGP 4,500",
        "reference_code": "EDU-7K3M9Q",
        "order_number": "4316162B",
        "hold_until": "Thu 17 Dec 2026, 13:53",
        "link": "https://x/y",
    },
    "recording_available": {
        "name": "Ahmed",
        "student": "",
        "session_title": "Pods",
        "course_title": "Kubernetes",
        "cohort_name": "24 January 2027 group",
        "cohort_starts": "Sun 24 Jan 2027",
        "link": "https://x/y",
    },
}
CONTEXTS["waitlist_offer"] = {
    "name": "Ahmed",
    "course_title": "Kubernetes",
    "cohort_name": "24 January 2027 group",
    "cohort_starts": "Sun 24 Jan 2027",
    "hold_until": "Fri 18 Dec 2026, 13:53",
    "link": "https://x/y",
}
CONTEXTS["community_activity"] = {
    "name": "Ahmed",
    "headline": "New comment from Mona A. on your post",
    "post_title": "Why does my pod restart?",
    "link": "https://x/y",
    "settings_link": "https://x/settings",
}
CONTEXTS["weekly_report"] = {
    "name": "Ahmed",
    "who": "Omar, Laila",
    "children": [
        {
            "name": "Omar Ahmed",
            "attended": 1,
            "held": 2,
            "lessons": 0,
            "exercises": 3,
            "points": 45,
            "next": {"course_title": "Python", "title": "Loops", "when": "Sun 24 Jan 2027, 20:00"},
        },
        # Nothing but one lesson, and points are off.
        {
            "name": "Laila Ahmed",
            "attended": 0,
            "held": 0,
            "lessons": 1,
            "exercises": 0,
            "points": None,
            "next": None,
        },
    ],
    "link": "https://x/y",
    "settings_link": "https://x/settings",
}
# Only a guardian's order names a student (#374).
CONTEXTS["payment_receipt"]["student"] = CONTEXTS["instapay_instructions"]["student"] = ""
CONTEXTS["organisation_invitation"] = {
    "organisation": "Nile School",
    "invited_as": "to learn: Omar",
    "class_name": "7A",
    "student": True,
    "school": True,
    "email": "mona@example.com",
    "until": "Sun 24 Jan 2027",
    "link": "https://x/y",
}
CONTEXTS["instructor_invitation"] = {
    "email": "mona@example.com",
    "until": "Sun 24 Jan 2027",
    "link": "https://x/y",
}
CONTEXTS["instructor_approved"] = {"name": "Mona", **CONTEXTS["instructor_invitation"]}
CONTEXTS["instructor_refused"] = {
    "name": "Mona",
    "lines": ["We have enough teachers for this topic.", "Try again in spring."],
    "link": "https://x/y",
}
CONTEXTS["own_email"] = CONTEXTS["verify_email"]
CONTEXTS["new_email"] = CONTEXTS["verify_email"]
CONTEXTS["email_change_asked"] = {
    "name": "Mona",
    "new_email": "m•••@example.com",
    "link": "https://x/y",
}
CONTEXTS["email_changed"] = {
    "name": "Mona",
    "new_email": "m•••@example.com",
    "support": "help@example.com",
    "link": "https://x/y",
}
CONTEXTS["grown_up"] = {
    "name": "Mona",
    "student": "Omar",
    "username": "omar",
    "link": "https://x/y",
}
CONTEXTS["payment_reminder"] = {
    k: v
    for k, v in CONTEXTS["instapay_instructions"].items()
    if k not in ("pay_to", "reference_code")
}
CONTEXTS["refund_declined"] = {
    "name": "Ahmed",
    "order_number": "4316162B",
    "lines": ["The course ended in March.", "", "The policy covers its first two weeks."],
    "link": "https://x/y",
}
CONTEXTS["refund"] = {
    "name": "Mona",
    "order_number": "4316162B",
    "amount": "EGP 4,500",
    "reference": "IPN-1",
    "closed": [
        {"course_title": "Kubernetes", "cohort_name": "24 January 2027 group", "cohort_starts": ""}
    ],
    "student": "",
    "link": "https://x/y",
}
CONTEXTS["schedule_change"] = {
    "name": "Mona",
    "course_title": "Kubernetes",
    "cohort_name": "24 January 2027 group",
    "timezone": "Cairo",
    "changes": [
        {"kind": "moved", "title": "Pods", "before": "Sun 24 Jan", "after": "Mon 25 Jan"},
        {"kind": "cancelled", "title": "Nodes", "before": "Sun 31 Jan", "after": ""},
        {"kind": "added", "title": "Networking", "before": "", "after": "Sun 7 Feb"},
    ],
    "link": "https://x/y",
}
CONTEXTS["place_given"] = CONTEXTS["place_moved"] = CONTEXTS["payment_receipt"]
CONTEXTS["group_message"] = {
    **CONTEXTS["recording_available"],
    "student": "",
    "author": "Ahmed",
    "title": "Before Sunday",
    "lines": ["Install Docker <today>.", "", "See you there."],
}
CONTEXTS["certificate"] = {**CONTEXTS["recording_available"], "student": ""}
CONTEXTS["homework_new"] = {
    "name": "Ahmed",
    "student": "",
    "title": "Deploy a web app",
    "course_title": "Kubernetes",
    "cohort_name": "24 January 2027 group",
    "last_day": "Sun 31 Jan 2027",
    "link": "https://x/y",
}
CONTEXTS["homework_accepted"] = {
    **CONTEXTS["homework_new"],
    "lines": ["Clean work <3", "", "Next!"],
}
CONTEXTS["homework_again"] = {**CONTEXTS["homework_accepted"], "student": "Omar"}
CONTEXTS["homework_waiting"] = {
    "name": "Mona",
    "total": 3,
    "rows": [("24 January 2027 group", 2), ("February group", 1)],
    "link": "https://x/y",
}
CONTEXTS["group_cancelled"] = {
    "name": "Sara",
    "part": "paid",
    "student": "",
    "order_number": "",
    "course_title": "Kubernetes",
    "cohort_name": "24 January 2027 group",
    "lines": ["Too few students <3", "", "Sorry!"],
    "link": "https://x/y",
}
CONTEXTS["payment_waiting"] = {
    "order_number": "1A2B3C4D",
    "amount": "4,500 EGP",
    "course_title": "Kubernetes",
    "cohort_name": "24 January 2027 group",
    "contents": [],
    "link": "https://x/y",
}
CONTEXTS["team_digest"] = {
    "total": 3,
    "rows": [("Payments to confirm", 2, "https://x/1"), ("Reviews", 1, "https://x/2")],
    "link": "https://x/y",
}
CONTEXTS["guardian_request"] = {**CONTEXTS["waitlist_offer"], "student": "Omar"}
CONTEXTS["product_open"] = {
    "name": "Sara",
    "product": "Live courses",
    "link": "https://x/y",
}
CONTEXTS["group_open"] = CONTEXTS["recording_available"]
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
    # The logo block on the left: round mark, then the name and tagline as text (never translated).
    # The size includes the transparent margins that stop Gmail on Android inverting the mark.
    assert 'align="left"' in html
    assert '/brand/email-mark.png" width="90" height="88"' in html
    assert ">Edurima</a>" in html and "Understand. <span" in html


def test_email_dates_and_money_in_each_language() -> None:
    # 18:00 UTC is 20:00 in Cairo in January; the GMT offset is always shown.
    start = "2027-01-24T18:00:00+00:00"
    assert format_when(start, "Africa/Cairo", "en") == "Sun 24 Jan 2027, 20:00 Cairo time (GMT+2)"
    assert (
        format_when(start, "Africa/Cairo", "ar")
        == "الأحد 24 يناير 2027، 8:00 م بتوقيت القاهرة (GMT+2)"
    )
    assert format_when(start, "Asia/Riyadh", "en", with_city=False) == (
        "Sun 24 Jan 2027, 21:00 (GMT+3)"
    )
    # Cairo is GMT+3 in summer (daylight saving).
    assert format_when("2027-07-15T18:00:00+00:00", "Africa/Cairo", "en").endswith("(GMT+3)")
    assert format_money(450000, "EGP", "ar") == "4,500 ج.م."


def test_reminders_state_the_real_time_left() -> None:
    now = datetime(2027, 1, 24, 17, 0, tzinfo=UTC)
    left = lambda minutes, loc: time_left(now + timedelta(minutes=minutes), now, loc)  # noqa: E731
    assert left(60, "ar") == "بعد ساعة" and left(59, "en") == "in 1 hour"
    assert left(20, "ar") == "بعد 20 دقيقة" and left(20, "en") == "in 20 minutes"
    assert left(5, "ar") == "بعد 5 دقائق" and left(2, "ar") == "بعد دقيقتين"
    assert left(-1, "ar") == "الآن" and left(0, "en") == "now"
    # The 24-hour reminder says "today" when that's the truth (21:00 vs 19:00 in Cairo).
    assert day_word(now + timedelta(hours=2), now, "Africa/Cairo", "ar") == "اليوم"
    assert day_word(now + timedelta(hours=24), now, "Africa/Cairo", "en") == "tomorrow"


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


async def test_refund_email_with_and_without_money(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    payload = {
        "email": "a@x.com",
        "name": "Mona",
        "order_id": "o1",
        "order_number": "4316162B",
        "amount_minor": 450000,
        "currency": "EGP",
        "reference": "IPN-1",
        "closed": [{"course_title": "Kubernetes", "cohort_name": "January 2027"}],
        "student": "",
    }
    await handlers.send_refund(ctx, {**payload, "locale": "en"})
    await handlers.send_refund(ctx, {**payload, "locale": "ar", "amount_minor": 0, "closed": []})
    en, ar = mailer.sent
    assert "EGP 4,500" in en.text and "IPN-1" in en.text and "January 2027" in en.text
    assert "/en/orders/o1" in en.text and "4316162B" in en.subject
    # Courses closed without money: no word about money on its way.
    assert "حدّثنا طلبك" in ar.text and "أيام عمل" not in ar.text


async def test_receipt_of_a_recorded_course_has_no_group(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    payload = {
        "email": "a@x.com",
        "name": "Mona",
        "order_number": "4316162B",
        "item_type": "course",
        "course_title": "Kubernetes",
        "cohort_name": "",
        "cohort_starts_on": "",
        "amount_minor": 150000,
        "currency": "EGP",
        "paid_at": "2026-12-15T10:00:00+00:00",
        "schedule": [],
    }
    for locale in ("en", "ar"):
        await handlers.send_payment_receipt(ctx, {**payload, "locale": locale})
    en, ar = mailer.sent
    assert en.subject == "Your course is ready to watch: payment receipt"
    for words in ("seat", "Group", "schedule"):
        assert words not in en.text + en.html
    assert "المجموعة" not in ar.text + ar.html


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
        "course_title": "Kubernetes",
        "cohort_name": "24 January 2027 group",
        "cohort_starts_on": "2027-01-24",
        "starts_at": "2027-01-24T18:00:00+00:00",
        "timezone": "Africa/Cairo",
        "link": "https://x/y",
    }
    await handlers.send_session_reminder(ctx, {**base, "locale": "en"})
    await handlers.send_session_reminder(ctx, {**base, "locale": "ar"})

    en, ar = mailer.sent
    assert "Sun 24 Jan 2027, 20:00 Cairo time (GMT+2)" in en.text
    # Where to try the microphone first, in the reader's language (#467).
    assert "/en/device-check" in en.text and "/ar/device-check" in ar.html
    # The lecture, course and group (with its start date) are all named.
    assert "Why Kubernetes" in en.subject and "Course: Kubernetes" in en.text
    assert "بداية المجموعة: الأحد 24 يناير 2027" in ar.text
    # Arabic text around it, but the technical title stays in English (#224).
    assert "8:00 م بتوقيت القاهرة (GMT+2)" in ar.text and "Why Kubernetes" in ar.text
    # Desktop card width and the thin outline that draws the card; nothing is painted behind it.
    assert 'width="960"' in ar.html and "border:1px solid #cfd8e6" in ar.html
    assert '<body style="margin:0;padding:0;font-family' in ar.html
    # Phone layout: the hooks the media query needs are on the card, hero, logo and facts.
    for hook in ("card", "hero", "mark", "brand", "tagline", "fact-label", "fact-value"):
        assert f'class="{hook}"' in ar.html and f".{hook} {{" in ar.html
