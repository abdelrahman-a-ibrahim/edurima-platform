"""Job handlers: react to other modules' events by sending emails.

Subscriptions (event topic -> job kind) are declared at the bottom. Payload
shapes are documented in ``docs/architecture/events.md``. Handlers are
idempotent at the queue level (one job per event and subscriber); sending the
same email twice after a crash is acceptable for these messages.
"""

import random
from datetime import UTC, datetime, timedelta
from typing import Any

from edurima.core.config import get_settings
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import count_done
from edurima.core.queue.registry import JobContext, Later, job_handler, subscribe
from edurima.modules.notifications.format import (
    day_word,
    format_date,
    format_money,
    format_when,
    time_left,
    zone_name,
)
from edurima.modules.notifications.mailer import Message, get_mailer
from edurima.modules.notifications.render import render
from edurima.modules.notifications.team import get_inbox

log = get_logger(__name__)


async def _send(
    template: str, payload: dict[str, Any], context: dict[str, Any], *, reply_to: str | None = None
) -> None:
    """Render ``template`` in the recipient's language and send it.

    A student with a school's account has no address (#382): nothing is sent.
    """
    if not payload["email"]:
        log.info("email_skipped", template=template, reason="no address")
        return
    subject, html, text = render(template, payload.get("locale", "ar"), context)
    await get_mailer().send(
        Message(to=payload["email"], subject=subject, html=html, text=text, reply_to=reply_to)
    )


# Where people write to us; the same address as on the legal pages.
SUPPORT_EMAIL = "support@edurima.com"

# Emails that lose nothing by arriving a day or more later (#414). Never add one that
# somebody waits for (a password link, a receipt) or that has a time (a reminder).
CAN_WAIT = (
    "notifications.send_organisation_invitation",
    "notifications.send_weekly_report",
    "notifications.send_certificate",
    "notifications.send_product_open",
)

# Products by name, as the website calls them (#454).
PRODUCTS = {
    "live": {"en": "Live courses", "ar": "دورات مباشرة"},
    "workshop": {"en": "Live workshops", "ar": "ورش عمل مباشرة"},
    "recorded": {"en": "Recorded courses", "ar": "دورات مسجّلة"},
    "labs": {"en": "Hands-on labs", "ar": "التطبيق العملي"},
}


async def _wait_for_room(ctx: JobContext) -> None:
    """Leave the email for tomorrow when today's number of such emails went out.

    Workers that count at the same moment can send a few more than the number, so
    it is set well below the relay's own limit.

    Raises:
        Later: Early tomorrow, spread over an hour. Today's emails that wait then
            go out before the ones that are added during that day.
    """
    limit = get_settings().mail_waiting_per_day
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    if limit and await count_done(ctx.session, CAN_WAIT, since=today) >= limit:
        spread = random.uniform(0, 3600)  # noqa: S311 (not crypto)
        raise Later(today + timedelta(days=1, seconds=spread))


def _group(payload: dict[str, Any], locale: str) -> dict[str, Any]:
    """Which course and group an email is about: full names plus the group's start date."""
    return {
        "course_title": payload["course_title"],
        "cohort_name": payload["cohort_name"],
        "cohort_starts": format_date(payload.get("cohort_starts_on", ""), locale),
        # The child it is for, when a guardian buys (#374).
        "student": payload.get("student", ""),
        # Recorded courses have no group, seat or schedule (#30).
        "recorded": payload.get("item_type") == "course",
        # A series lists its courses, each with its group (#326).
        "contents": [
            {
                "course_title": x["course_title"],
                "cohort_name": x["cohort_name"],
                "cohort_starts": format_date(x["cohort_starts_on"], locale),
            }
            for x in payload.get("contents", [])
        ],
    }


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


@job_handler("notifications.send_own_email")
async def send_own_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the link that gives an account to its grown-up student (#412)."""
    locale = payload.get("locale", "ar")
    link = f"{get_settings().web_base_url}/{locale}/own-account?token={payload['token']}"
    await _send(
        "own_email",
        payload,
        {"name": payload["name"], "link": link, "expires_hours": payload["expires_hours"]},
    )


@job_handler("notifications.send_new_email")
async def send_new_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the link that gives an account another address (#435)."""
    locale = payload.get("locale", "ar")
    link = f"{get_settings().web_base_url}/{locale}/new-email?token={payload['token']}"
    await _send(
        "new_email",
        payload,
        {"name": payload["name"], "link": link, "expires_hours": payload["expires_hours"]},
    )


@job_handler("notifications.send_email_change")
async def send_email_change(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the old address that a change was asked for or done, with a way out (#435)."""
    locale = payload.get("locale", "ar")
    context = {"name": payload["name"], "new_email": payload["new_email"]}
    if payload["done"]:
        # The password link would go to the new address now: only we can help.
        await _send(
            "email_changed",
            payload,
            {**context, "support": SUPPORT_EMAIL, "link": f"mailto:{SUPPORT_EMAIL}"},
        )
    else:
        link = f"{get_settings().web_base_url}/{locale}/forgot-password"
        await _send("email_change_asked", payload, {**context, "link": link})


@job_handler("notifications.send_grown_up")
async def send_grown_up(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell a guardian that their child is 18 now (enqueued by family, #412)."""
    keys = ("name", "student", "username", "link")
    await _send("grown_up", payload, {k: payload[k] for k in keys})


@job_handler("notifications.send_password_changed_email")
async def send_password_changed_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the owner their password changed, with a way out if it wasn't them (#251)."""
    locale = payload.get("locale", "ar")
    link = f"{get_settings().web_base_url}/{locale}/forgot-password"
    await _send("password_changed", payload, {"name": payload["name"], "link": link})


@job_handler("notifications.send_new_browser_email")
async def send_new_browser_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the owner that a new browser signed in, with the place to end it (#468)."""
    locale = payload.get("locale", "ar")
    # A guardian gives the child a new password; everybody else sees the list of sign-ins.
    path = "family" if payload["student"] else "settings#sign-ins"
    await _send(
        "new_browser",
        payload,
        {
            **{k: payload[k] for k in ("name", "student", "browser", "system")},
            "when": format_when(payload["at"], "Africa/Cairo", locale),
            "link": f"{get_settings().web_base_url}/{locale}/{path}",
        },
    )


@job_handler("notifications.send_second_step_email")
async def send_second_step_email(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the owner the second step was turned on or off, with a way out (#402)."""
    locale = payload.get("locale", "ar")
    link = f"{get_settings().web_base_url}/{locale}/forgot-password"
    template = "second_step_on" if payload["on"] else "second_step_off"
    await _send(template, payload, {"name": payload["name"], "link": link})


@job_handler("notifications.send_session_reminder")
async def send_session_reminder(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Remind an enrolled student that a live session starts soon (enqueued by cohorts)."""
    locale = payload.get("locale", "ar")
    starts_at = datetime.fromisoformat(payload["starts_at"])
    now = datetime.now(UTC)
    context = {
        "name": payload["name"],
        "session_title": payload["session_title"],
        "link": payload["link"],
        # Sound, microphone, camera and connection, before the first minutes are lost (#467).
        "check_link": f"{get_settings().web_base_url}/{locale}/device-check",
        **_group(payload, locale),
        "starts_local": format_when(starts_at, payload["timezone"], locale),
        # Real distance to the start at sending time ("in 1 hour", "tomorrow").
        "time_left": time_left(starts_at, now, locale),
        "day": day_word(starts_at, now, payload["timezone"], locale),
    }
    await _send(f"session_reminder_{payload['kind']}", payload, context)


@job_handler("notifications.send_schedule_change")
async def send_schedule_change(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell a student or instructor which lectures moved, were cancelled or added (#423)."""
    locale, timezone = payload.get("locale", "ar"), payload["timezone"]

    def when(value: str | None) -> str:
        """A lecture's time in the group's time zone; the list's heading names the city."""
        return format_when(value, timezone, locale, with_city=False) if value else ""

    await _send(
        "schedule_change",
        payload,
        {
            "name": payload["name"],
            **_group(payload, locale),
            "timezone": zone_name(timezone, locale),
            "changes": [
                {
                    "kind": x["kind"],
                    "title": x["title_ar"] if locale == "ar" else x["title_en"],
                    "before": when(x["before"]),
                    "after": when(x["after"]),
                }
                for x in payload["changes"]
            ],
            "link": payload["link"],
        },
    )


@job_handler("notifications.send_place")
async def send_place(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email a place that an admin gave or moved, with its times (enqueued by admin, #434)."""
    locale, timezone = payload.get("locale", "ar"), payload["timezone"]
    await _send(
        "place_given" if payload["kind"] == "given" else "place_moved",
        payload,
        {
            "name": payload["name"],
            **_group(payload, locale),
            "timezone": zone_name(timezone, locale),
            "schedule": [
                {
                    "title": row["title_ar"] if locale == "ar" else row["title_en"],
                    "when": format_when(row["starts_at"], timezone, locale, with_city=False),
                }
                for row in payload["schedule"]
            ],
            "link": payload["link"],
        },
    )


@job_handler("notifications.send_group_message")
async def send_group_message(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email what an instructor wrote to their group (enqueued by cohorts, #433)."""
    keys = ("name", "student", "author", "title", "link")
    await _send(
        "group_message",
        payload,
        {
            **{k: payload[k] for k in keys},
            **_group(payload, payload.get("locale", "ar")),
            # Written in the template line by line: Outlook ignores line breaks in the text.
            "lines": payload["body"].split("\n"),
        },
    )


def _homework(payload: dict[str, Any]) -> dict[str, Any]:
    """What every homework email says about the homework and its student (#456)."""
    keys = ("name", "student", "title", "course_title", "cohort_name", "link")
    return {k: payload[k] for k in keys}


@job_handler("notifications.send_homework_new")
async def send_homework_new(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell a student (or a child's guardian) about new homework."""
    last_day = format_date(payload["last_day"], payload.get("locale", "ar"))
    await _send("homework_new", payload, {**_homework(payload), "last_day": last_day})


@job_handler("notifications.send_homework_answered")
async def send_homework_answered(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Send the instructor's answer to a student (or a child's guardian)."""
    template = "homework_accepted" if payload["accepted"] else "homework_again"
    comment = payload["comment"]
    await _send(
        template,
        payload,
        # Line by line, as in ``send_group_message``.
        {**_homework(payload), "lines": comment.split("\n") if comment else []},
    )


@job_handler("notifications.send_homework_waiting")
async def send_homework_waiting(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell an instructor how much homework waits in each group (once a day)."""
    groups = payload["groups"]
    await _send(
        "homework_waiting",
        payload,
        {
            "name": payload["name"],
            "total": sum(g["count"] for g in groups),
            "rows": [(g["name"], g["count"]) for g in groups],
            "link": payload["link"],
        },
    )


@job_handler("notifications.send_payment_receipt")
async def send_payment_receipt(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the receipt when a payment is confirmed (enqueued by billing, #114)."""
    locale = payload.get("locale", "ar")
    timezone = payload.get("timezone", "Africa/Cairo")
    credit = payload.get("credit_minor", 0)
    await _send(
        "payment_receipt",
        payload,
        {
            "name": payload["name"],
            "order_number": payload["order_number"],
            **_group(payload, locale),
            "amount": format_money(payload["amount_minor"], payload["currency"], locale),
            "credit": format_money(credit, payload["currency"], locale) if credit else "",
            "paid_on": format_when(payload["paid_at"], timezone, locale),
            "link": f"{get_settings().web_base_url}/{locale}/dashboard",
            # Welcome part: the lecture schedule in the cohort's time zone.
            "timezone": zone_name(timezone, locale),
            "schedule": [
                {
                    "title": row["title_ar"] if locale == "ar" else row["title_en"],
                    "when": format_when(row["starts_at"], timezone, locale, with_city=False),
                }
                for row in payload.get("schedule", [])
            ],
        },
    )


@job_handler("notifications.send_refund")
async def send_refund(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email the payer what was given back and which courses closed (billing, #421)."""
    locale = payload.get("locale", "ar")
    amount = payload["amount_minor"]
    await _send(
        "refund",
        payload,
        {
            "name": payload["name"],
            "order_number": payload["order_number"],
            # Empty when courses closed without money going back.
            "amount": format_money(amount, payload["currency"], locale) if amount else "",
            "reference": payload["reference"],
            # A closed group has no start date to show.
            "closed": [{**x, "cohort_starts": ""} for x in payload["closed"]],
            "link": f"{get_settings().web_base_url}/{locale}/orders/{payload['order_id']}",
            "student": payload["student"],
        },
    )


@job_handler("notifications.send_refund_declined")
async def send_refund_declined(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the student why their refund request was declined (billing, #487)."""
    locale = payload.get("locale", "ar")
    await _send(
        "refund_declined",
        payload,
        {
            "name": payload["name"],
            "order_number": payload["order_number"],
            "lines": payload["answer"].splitlines(),
            "link": f"{get_settings().web_base_url}/{locale}/orders/{payload['order_id']}",
        },
    )


@job_handler("notifications.send_certificate")
async def send_certificate(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that a certificate is ready to print (enqueued by certificates, #432)."""
    # A whole group gets theirs at once, and none of them is in a hurry.
    await _wait_for_room(ctx)
    keys = ("name", "student", "course_title", "link")
    await _send("certificate", payload, {k: payload[k] for k in keys})


@job_handler("notifications.send_instapay_instructions")
async def send_instapay_instructions(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email how to pay a new InstaPay order (enqueued by billing at checkout, #110)."""
    locale = payload.get("locale", "ar")
    await _send(
        "instapay_instructions",
        payload,
        {
            "name": payload["name"],
            **_group(payload, locale),
            "pay_to": payload["pay_to"],
            # Missing in emails queued before #484.
            "holder": payload.get("holder", ""),
            "amount": format_money(payload["amount_minor"], payload["currency"], locale),
            "reference_code": payload["reference_code"],
            "order_number": payload["order_number"],
            "hold_until": format_when(
                payload["expires_at"], payload.get("timezone", "Africa/Cairo"), locale
            ),
            "link": f"{get_settings().web_base_url}/{locale}/orders/{payload['order_id']}",
        },
    )


@job_handler("notifications.send_payment_reminder")
async def send_payment_reminder(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that an unpaid order is about to expire (enqueued by billing, #445)."""
    locale = payload.get("locale", "ar")
    await _send(
        "payment_reminder",
        payload,
        {
            "name": payload["name"],
            **_group(payload, locale),
            "amount": format_money(payload["amount_minor"], payload["currency"], locale),
            "order_number": payload["order_number"],
            "hold_until": format_when(
                payload["expires_at"], payload.get("timezone", "Africa/Cairo"), locale
            ),
            "link": f"{get_settings().web_base_url}/{locale}/orders/{payload['order_id']}",
        },
    )


@job_handler("notifications.send_recording_available")
async def send_recording_available(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that a lecture's recording is ready (enqueued by cohorts, #455)."""
    await _send(
        "recording_available",
        payload,
        {
            # "student" is the child's name when a guardian reads it, else empty.
            **{k: payload[k] for k in ("name", "session_title", "link", "student")},
            **_group(payload, payload.get("locale", "ar")),
        },
    )


@job_handler("notifications.send_waitlist_offer")
async def send_waitlist_offer(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that a seat is held for a waitlisted student (enqueued by cohorts, #127)."""
    locale = payload.get("locale", "ar")
    await _send(
        "waitlist_offer",
        payload,
        {
            "name": payload["name"],
            **_group(payload, locale),
            "hold_until": format_when(
                payload["offer_expires_at"], payload.get("timezone", "Africa/Cairo"), locale
            ),
            "link": payload["link"],
        },
    )


@job_handler("notifications.send_guardian_request")
async def send_guardian_request(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email a guardian that their child asks for a course (enqueued by billing, #374)."""
    await _send(
        "guardian_request",
        payload,
        {
            "name": payload["name"],
            **_group(payload, payload.get("locale", "ar")),
            "link": payload["link"],
        },
    )


@job_handler("notifications.send_weekly_report")
async def send_weekly_report(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email a guardian about their children's last week (enqueued by reports, #378)."""
    await _wait_for_room(ctx)
    locale = "en" if payload.get("locale") == "en" else "ar"
    children = [
        {
            **{k: child[k] for k in ("name", "attended", "held", "lessons", "exercises", "points")},
            "next": child["next"]
            and {
                "course_title": child["next"]["course_title"][locale],
                "title": child["next"]["title"][locale],
                "when": format_when(child["next"]["starts_at"], child["next"]["timezone"], locale),
            },
        }
        for child in payload["children"]
    ]
    names = [child["name"].split()[0] for child in children]
    who = "، ".join(names) if locale == "ar" else ", ".join(names)
    await _send(
        "weekly_report",
        payload,
        {"who": who, "children": children}
        | {k: payload[k] for k in ("name", "link", "settings_link")},
    )


# What an invitation is for, by role (#382). "{student}" is the name the school wrote.
INVITED_AS = {
    "manager": {
        "en": "to manage its classes and people",
        "ar": "لإدارة الفصول والأشخاص",
    },
    "teacher": {"en": "as a teacher", "ar": "للتدريس"},
    "student": {"en": "to learn: {student}", "ar": "للدراسة: {student}"},
}


@job_handler("notifications.send_organisation_invitation")
async def send_organisation_invitation(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email an invitation of a school, university or company (enqueued by organisations, #382)."""
    # It may have waited for days: nothing is sent once the invitation is over.
    expires_at = datetime.fromisoformat(payload["expires_at"])
    if expires_at <= datetime.now(UTC):
        log.info("email_skipped", template="organisation_invitation", reason="expired")
        return
    await _wait_for_room(ctx)
    locale = "en" if payload.get("locale") == "en" else "ar"
    await _send(
        "organisation_invitation",
        payload,
        {
            # A guardian can get a student's invitation, so the greeting has no name.
            "invited_as": INVITED_AS[payload["role"]][locale].format(student=payload["name"]),
            "student": payload["role"] == "student",
            "school": payload["org_type"] == "school",
            "until": format_date(expires_at.date().isoformat(), locale),
            **{k: payload[k] for k in ("organisation", "class_name", "email", "link")},
        },
    )


async def _send_instructor_link(template: str, payload: dict[str, Any]) -> None:
    """An email with the personal link that opens an instructor's account."""
    expires_at = datetime.fromisoformat(payload["expires_at"])
    until = format_date(expires_at.date().isoformat(), payload["locale"])
    keys = ("name", "email", "link")
    await _send(template, payload, {"until": until, **{k: payload[k] for k in keys}})


@job_handler("notifications.send_instructor_invitation")
async def send_instructor_invitation(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email an admin's invitation to teach (enqueued by instructors, #476)."""
    await _send_instructor_link("instructor_invitation", payload)


@job_handler("notifications.send_instructor_approved")
async def send_instructor_approved(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Congratulate somebody whose application was approved (enqueued by instructors, #482)."""
    await _send_instructor_link("instructor_approved", payload)


@job_handler("notifications.send_instructor_refused")
async def send_instructor_refused(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email why an application to teach was refused (enqueued by instructors, #476)."""
    # Plain text, line by line as the admin wrote it.
    lines = payload["reason"].splitlines()
    link = f"{get_settings().web_base_url}/{payload['locale']}/teach-with-us"
    context = {"name": payload["name"], "lines": lines, "link": link}
    await _send("instructor_refused", payload, context)


@job_handler("notifications.send_group_open")
async def send_group_open(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that a course has a group open for booking (enqueued by cohorts, #371)."""
    await _send(
        "group_open",
        payload,
        {
            "name": payload["name"],
            **_group(payload, payload.get("locale", "ar")),
            "link": payload["link"],
        },
    )


@job_handler("notifications.send_product_open")
async def send_product_open(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that a product opened (enqueued by cohorts, #454)."""
    await _wait_for_room(ctx)
    locale = payload.get("locale", "ar")
    await _send(
        "product_open",
        payload,
        {
            "name": payload["name"],
            "product": PRODUCTS[payload["product"]][locale],
            "link": payload["link"],
        },
    )


# The first line of a community email, also its subject. "{actor}" is a short name.
COMMUNITY_HEADLINES = {
    "comment": {
        "en": "New comment from {actor} on your post",
        "ar": "تعليق جديد من {actor} على منشورك",
    },
    "reply": {
        "en": "New reply from {actor} to your comment",
        "ar": "رد جديد من {actor} على تعليقك",
    },
    "answer": {"en": "Your answer was accepted", "ar": "اعتُمدت إجابتك"},
}


@job_handler("notifications.send_community_activity")
async def send_community_activity(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email a comment, reply or accepted answer (enqueued by community, #359).

    The text of the comment stays in the platform: an email can't be taken down.
    """
    locale = "en" if payload.get("locale") == "en" else "ar"
    headline = COMMUNITY_HEADLINES[payload["kind"]][locale].format(actor=payload["actor"])
    await _send(
        "community_activity",
        payload,
        {
            "headline": headline,
            **{k: payload[k] for k in ("name", "post_title", "link", "settings_link")},
        },
    )


# How each kind of request is named in the email to the team.
LEAD_KINDS = {
    "consultation": {"en": "consultation", "ar": "استشارة"},
    "infra_review": {"en": "infrastructure review", "ar": "مراجعة بنية تحتية"},
    "team_training": {"en": "team training", "ar": "تدريب فريق"},
    "platform_access": {"en": "platform access", "ar": "استخدام المنصة"},
    "curriculum": {"en": "curriculum development", "ar": "تطوير منهج"},
    "teacher_training": {"en": "teacher training", "ar": "تدريب معلّمين"},
    "question": {"en": "question", "ar": "سؤال"},
}
ORG_TYPES = {
    "school": {"en": "school", "ar": "مدرسة"},
    "university": {"en": "university", "ar": "جامعة"},
    "company": {"en": "company", "ar": "شركة"},
}


@job_handler("notifications.send_lead_received")
async def send_lead_received(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the team about a request from an organisation (#32, #380) or a question (#446).

    Goes to the team's inbox; "Reply" answers the person who asked. Without an
    address the request is still in the admin panel.
    """
    inbox = await get_inbox(ctx.session)
    if inbox is None:
        log.warning("lead_email_skipped", reason="no team inbox")
        return
    locale, base = inbox.locale, get_settings().web_base_url
    await _send(
        "lead_received",
        {"email": inbox.email, "locale": locale},
        {
            **{k: payload[k] for k in ("name", "company", "phone", "team_size", "message")},
            # Missing in requests queued before #380.
            **{k: payload.get(k) for k in ("students", "grades")},
            "org_type": ORG_TYPES[payload["org_type"]][locale] if payload.get("org_type") else "",
            "from_email": payload["email"],
            "kind_label": LEAD_KINDS[payload["kind"]][locale],
            # From the help page (#446), not from an organisation.
            "question": payload["kind"] == "question",
            "language": {"ar": "العربية", "en": "English"}[payload["lead_locale"]],
            "link": f"{base}/{locale}/admin/requests",
        },
        reply_to=payload["email"],
    )


@job_handler("notifications.send_team_inbox_set")
async def send_team_inbox_set(ctx: JobContext, payload: dict[str, Any]) -> None:
    """First email to the address an admin typed: it works, and what will come (#474)."""
    link = f"{get_settings().web_base_url}/{payload['locale']}/admin/settings"
    await _send("team_inbox_set", payload, {"link": link})


@job_handler("notifications.send_transfer_address_changed")
async def send_transfer_address_changed(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell an admin that students now send their money elsewhere (enqueued by billing, #484)."""
    keys = ("name", "changed_by", "old_address", "address", "holder")
    link = f"{get_settings().web_base_url}/{payload['locale']}/admin/settings"
    await _send(
        "transfer_address_changed", payload, {**{k: payload[k] for k in keys}, "link": link}
    )


@job_handler("notifications.send_group_cancelled")
async def send_group_cancelled(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Email that a group was called off (enqueued by billing, #465).

    ``part`` is what the reader had to do with it: a "paid" or "free" place, an
    "unpaid" order, a place in the "waitlist", or they are its "instructor".
    """
    locale = payload.get("locale", "ar")
    page = {"instructor": "teaching", "paid": "dashboard", "free": "dashboard"}
    # A guardian reads about their child on the family page.
    path = "family" if payload["student"] else page.get(payload["part"], "courses")
    await _send(
        "group_cancelled",
        payload,
        {
            **{k: payload[k] for k in ("name", "part", "order_number")},
            **_group(payload, locale),
            # Kept apart line by line, so the admin's paragraphs survive in HTML.
            "lines": payload["reason"].splitlines(),
            "link": f"{get_settings().web_base_url}/{locale}/{path}",
        },
        reply_to=SUPPORT_EMAIL,
    )


@job_handler("notifications.send_payment_waiting")
async def send_payment_waiting(ctx: JobContext, payload: dict[str, Any]) -> None:
    """Tell the team that a payment waits for confirmation (enqueued by billing, #464).

    Without an inbox the order is still in the admin panel.
    """
    inbox = await get_inbox(ctx.session)
    if inbox is None:
        log.warning("payment_waiting_email_skipped", reason="no team inbox")
        return
    locale, base = inbox.locale, get_settings().web_base_url
    await _send(
        "payment_waiting",
        {"email": inbox.email, "locale": locale},
        {
            **_group(payload, locale),
            "amount": format_money(payload["amount_minor"], payload["currency"], locale),
            "order_number": payload["order_number"],
            "link": f"{base}/{locale}/admin/orders",
        },
    )


# What waits for the team, in the order of the email, and the page that shows it.
WAITING = {
    "payments": ("admin/orders", {"en": "Payments to confirm", "ar": "مدفوعات تنتظر التأكيد"}),
    "late_payments": (
        "admin/orders?status=expired",
        {
            "en": "Expired orders with a transfer sent (last 7 days)",
            "ar": "طلبات انتهت مهلتها بعد إرسال التحويل (آخر 7 أيام)",
        },
    ),
    "refund_requests": (
        "admin/orders?status=refund_requests",
        {"en": "Refund requests to answer", "ar": "طلبات استرداد تنتظر الرد"},
    ),
    "refunds": (
        "admin/cohorts",
        {
            "en": "Paid places in cancelled groups, to refund or move",
            "ar": "أماكن مدفوعة في مجموعات أُلغيت، للاسترداد أو النقل",
        },
    ),
    "requests": ("admin/requests", {"en": "Requests and questions", "ar": "طلبات وأسئلة"}),
    "applications": (
        "admin/instructors",
        {"en": "People who want to teach", "ar": "طلبات للانضمام إلى المدرّبين"},
    ),
    "profiles": (
        "admin/instructors",
        {"en": "Instructor profiles to read", "ar": "ملفات مدرّبين للقراءة"},
    ),
    "reviews": ("admin/reviews", {"en": "Course reviews to read", "ar": "آراء عن الدورات للقراءة"}),
    "reports": (
        "admin/community",
        {"en": "Reported community content", "ar": "محتوى مُبلَّغ عنه في المجتمع"},
    ),
    "failed_emails": (
        "admin/emails",
        {"en": "Emails that failed since yesterday", "ar": "رسائل بريد لم تصل منذ أمس"},
    ),
}


@job_handler("notifications.send_team_digest")
async def send_team_digest(ctx: JobContext, payload: dict[str, Any]) -> None:
    """The team's morning email with everything that waits (enqueued by reports, #464)."""
    inbox = await get_inbox(ctx.session)
    if inbox is None:
        log.warning("team_digest_skipped", reason="no team inbox")
        return
    locale, base = inbox.locale, get_settings().web_base_url
    counts = payload["counts"]
    await _send(
        "team_digest",
        {"email": inbox.email, "locale": locale},
        {
            "total": sum(counts.values()),
            "link": f"{base}/{locale}/admin",
            "rows": [
                (label[locale], counts[kind], f"{base}/{locale}/{path}")
                for kind, (path, label) in WAITING.items()
                if counts.get(kind)
            ],
        },
    )


# Event subscriptions: which events trigger which emails.
subscribe("auth.verification_requested", "notifications.send_verification_email")
subscribe("auth.password_reset_requested", "notifications.send_password_reset_email")
subscribe("auth.own_email_requested", "notifications.send_own_email")
subscribe("auth.new_email_requested", "notifications.send_new_email")
subscribe("auth.email_change_announced", "notifications.send_email_change")
subscribe("auth.new_browser", "notifications.send_new_browser_email")
subscribe("auth.password_changed", "notifications.send_password_changed_email")
subscribe("auth.second_step_changed", "notifications.send_second_step_email")
subscribe("leads.received", "notifications.send_lead_received")
