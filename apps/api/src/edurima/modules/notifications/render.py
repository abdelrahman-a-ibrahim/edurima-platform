"""Render bilingual email templates.

Templates live in ``templates/<locale>/<name>.html`` and ``.txt``. Each HTML
template extends ``templates/<locale>/base.html``, which sets the language and
text direction (Arabic is right-to-left). Autoescaping is on, so user-supplied
values (names) can never inject HTML.
"""

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from edurima.core.config import get_settings

TEMPLATES_DIR = Path(__file__).parent / "templates"
LOCALES = ("en", "ar")

# StrictUndefined: a missing variable is an error, not a silently empty string.
_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)

# Subject lines per template and locale; {name} placeholders come from the context.
SUBJECTS: dict[str, dict[str, str]] = {
    "verify_email": {
        "en": "Confirm your Edurima email",
        "ar": "أكّد بريدك الإلكتروني على إديوريما",
    },
    "session_reminder_24h": {
        "en": "Your Edurima lecture is {day}: {session_title}",
        "ar": "محاضرتك {day} على إديوريما: {session_title}",
    },
    "session_reminder_1h": {
        "en": "Your Edurima lecture starts {time_left}: {session_title}",
        "ar": "محاضرتك تبدأ {time_left}: {session_title}",
    },
    "schedule_change": {
        "en": "Your schedule changed: {course_title}",
        "ar": "تغيّرت مواعيد محاضراتك: {course_title}",
    },
    "payment_receipt": {
        "en": "You're in! Payment receipt and your lecture schedule",
        "ar": "أهلًا بك في المجموعة! إيصال الدفع ومواعيد محاضراتك",
    },
    "instapay_instructions": {
        "en": "Your seat is held: pay with InstaPay to confirm",
        "ar": "مكانك محجوز: ادفع عبر إنستاباي لتأكيده",
    },
    "payment_receipt_recorded": {
        "en": "Your course is ready to watch: payment receipt",
        "ar": "دورتك جاهزة للمشاهدة: إيصال الدفع",
    },
    "instapay_instructions_recorded": {
        "en": "One step left: pay with InstaPay to open your course",
        "ar": "باقي خطوة واحدة: ادفع عبر إنستاباي لفتح دورتك",
    },
    "payment_receipt_series": {
        "en": "You're in! Payment receipt and what your series includes",
        "ar": "أهلًا بك! إيصال الدفع ومحتوى السلسلة",
    },
    "instapay_instructions_series": {
        "en": "One step left: pay with InstaPay to confirm your series",
        "ar": "باقي خطوة واحدة: ادفع عبر إنستاباي لتأكيد السلسلة",
    },
    "payment_reminder": {
        "en": "Your order expires soon: {course_title}",
        "ar": "طلبك ينتهي قريبًا: {course_title}",
    },
    "waitlist_offer": {
        "en": "A seat opened up for you in {course_title}",
        "ar": "أصبح لك مكان في {course_title}",
    },
    "guardian_request": {
        "en": "{student} would like to join {course_title}",
        "ar": "طلب من {student}: الانضمام إلى {course_title}",
    },
    "organisation_invitation": {
        "en": "{organisation} invited you to Edurima",
        "ar": "دعوة من {organisation} إلى إديوريما",
    },
    "weekly_report": {
        "en": "{who}: the week on Edurima",
        "ar": "أسبوع {who} على إديوريما",
    },
    "group_open": {
        "en": "Booking is open: {course_title}",
        "ar": "فُتح الحجز في {course_title}",
    },
    "product_open": {
        "en": "Now open on Edurima: {product}",
        "ar": "متاح الآن على إديوريما: {product}",
    },
    "recording_available": {
        "en": "Recording ready: {session_title}",
        "ar": "تسجيل المحاضرة جاهز: {session_title}",
    },
    "reset_password": {
        "en": "Reset your Edurima password",
        "ar": "إعادة تعيين كلمة مرور إديوريما",
    },
    "lead_received": {
        "en": "New request from {name}: {kind_label}",
        "ar": "طلب جديد من {name}: {kind_label}",
    },
    "community_activity": {"en": "{headline}", "ar": "{headline}"},
    "own_email": {
        "en": "Confirm your email to make your Edurima account your own",
        "ar": "أكّد بريدك ليصبح حسابك على إديوريما باسمك",
    },
    "new_email": {
        "en": "Confirm the new email of your Edurima account",
        "ar": "أكّد البريد الجديد لحسابك على إديوريما",
    },
    "email_change_asked": {
        "en": "Somebody asked to change the email of your Edurima account",
        "ar": "طلب لتغيير بريد حسابك على إديوريما",
    },
    "email_changed": {
        "en": "The email of your Edurima account was changed",
        "ar": "تم تغيير بريد حسابك على إديوريما",
    },
    "grown_up": {
        "en": "{student} is 18: the Edurima account is theirs now",
        "ar": "أتم {student} 18 عامًا: حساب إديوريما أصبح له",
    },
    "place_given": {
        "en": "You have a place in {course_title}",
        "ar": "أصبح لك مكان في دورة {course_title}",
    },
    "place_moved": {
        "en": "Your new group: {course_title}",
        "ar": "مجموعتك الجديدة: {course_title}",
    },
    "group_message": {
        "en": "{course_title}: {title}",
        "ar": "{course_title}: {title}",
    },
    "homework_new": {
        "en": "New homework: {title}",
        "ar": "واجب جديد: {title}",
    },
    "homework_accepted": {
        "en": "Your homework was accepted: {title}",
        "ar": "قُبل واجبك: {title}",
    },
    "homework_accepted_child": {
        "en": "{student}'s homework was accepted: {title}",
        "ar": "قُبل واجب {student}: {title}",
    },
    "homework_again": {
        "en": "Your homework needs another try: {title}",
        "ar": "واجبك يحتاج إلى محاولة أخرى: {title}",
    },
    "homework_again_child": {
        "en": "{student}'s homework needs another try: {title}",
        "ar": "واجب {student} يحتاج إلى محاولة أخرى: {title}",
    },
    "homework_waiting": {
        "en": "Homework waiting for your answer: {total}",
        "ar": "واجبات في انتظار ردّك: {total}",
    },
    "group_cancelled": {
        "en": "Group cancelled: {course_title}",
        "ar": "أُلغيت المجموعة: {course_title}",
    },
    "payment_waiting": {
        "en": "Payment to confirm: {amount}, order {order_number}",
        "ar": "دفع ينتظر التأكيد: {amount}، طلب {order_number}",
    },
    "team_digest": {
        "en": "Waiting for you today: {total}",
        "ar": "في انتظارك اليوم: {total}",
    },
    "certificate": {
        "en": "Your certificate is ready: {course_title}",
        "ar": "شهادتك جاهزة: {course_title}",
    },
    "certificate_child": {
        "en": "{student}'s certificate is ready: {course_title}",
        "ar": "شهادة {student} جاهزة: {course_title}",
    },
    "refund": {
        "en": "Your order {order_number} was refunded or changed",
        "ar": "طلبك {order_number}: استرداد أو تغيير",
    },
    "refund_declined": {
        "en": "Your refund request for order {order_number}",
        "ar": "طلب استرداد مبلغ الطلب {order_number}",
    },
    "instructor_invitation": {
        "en": "An invitation to teach at Edurima",
        "ar": "دعوة للتدريس في إديوريما",
    },
    "instructor_approved": {
        "en": "Congratulations! You're joining Edurima as an instructor",
        "ar": "تهانينا! قبلنا طلبك للتدريس في إديوريما",
    },
    "instructor_refused": {
        "en": "Your application to teach at Edurima",
        "ar": "طلبك للتدريس في إديوريما",
    },
    "team_inbox_set": {
        "en": "This address now gets Edurima's team emails",
        "ar": "هذا العنوان يستقبل الآن رسائل فريق إديوريما",
    },
    "transfer_address_changed": {
        "en": "Students now pay to another InstaPay address",
        "ar": "تغيّر عنوان إنستاباي الذي يدفع إليه الطلاب",
    },
    "password_changed": {
        "en": "Your Edurima password was changed",
        "ar": "تم تغيير كلمة مرور حسابك على إديوريما",
    },
    "new_browser": {
        "en": "New sign-in to your Edurima account",
        "ar": "تسجيل دخول جديد إلى حسابك على إديوريما",
    },
    "new_browser_child": {
        "en": "New sign-in to {student}'s Edurima account",
        "ar": "تسجيل دخول جديد إلى حساب {student} على إديوريما",
    },
    "second_step_on": {
        "en": "Two-step sign-in is on for your Edurima account",
        "ar": "فُعّل التحقق بخطوتين لحسابك على إديوريما",
    },
    "second_step_off": {
        "en": "Two-step sign-in is off for your Edurima account",
        "ar": "أُوقف التحقق بخطوتين لحسابك على إديوريما",
    },
}


def render(template: str, locale: str, context: dict[str, Any]) -> tuple[str, str, str]:
    """Render ``template`` in ``locale``.

    Args:
        template: Template name, e.g. "verify_email".
        locale: "en" or "ar" (anything else falls back to Arabic, Edurima's default).
        context: Variables used by the template.

    Returns:
        ``(subject, html, text)``.
    """
    locale = locale if locale in LOCALES else "ar"
    # Orders of a recorded course (#30) and of a series (#326) have their own subjects.
    kind = "recorded" if context.get("recorded") else "series" if context.get("contents") else ""
    # So has a certificate that a child got: the guardian reads it (#432).
    kind = kind or ("child" if context.get("student") else "")
    key = f"{template}_{kind}" if f"{template}_{kind}" in SUBJECTS else template
    subject = SUBJECTS[key][locale].format_map(context)
    # Images (the logo block) are served by the web app; emails need absolute URLs.
    defaults = {
        "asset_base": get_settings().web_base_url,
        "recorded": False,
        "contents": [],
        "credit": "",
    }
    context = {**defaults, **context}
    html = _env.get_template(f"{locale}/{template}.html").render(subject=subject, **context)
    text = _env.get_template(f"{locale}/{template}.txt").render(subject=subject, **context)
    return subject, html, text
