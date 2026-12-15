"""Formatting for emails, in the recipient's language (#110).

Emails can't run the browser's Intl APIs, so dates and money are formatted
here. Arabic uses Arabic day and month names with Western digits (as Egyptian
banks and services do in email).
"""

from datetime import datetime
from zoneinfo import ZoneInfo

AR_DAYS = ("الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد")
AR_MONTHS = (
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
)  # fmt: skip


def format_money(minor: int, currency: str, locale: str) -> str:
    """Amount from minor units: "EGP 4,500" / "4,500 ج.م."."""
    amount = minor / 100
    number = f"{amount:,.0f}" if minor % 100 == 0 else f"{amount:,.2f}"
    if locale == "ar":
        return f"{number} {'ج.م.' if currency == 'EGP' else '$'}"
    return f"{currency} {number}"


def format_when(value: str | datetime, timezone: str, locale: str) -> str:
    """A moment in a time zone: "Sun 24 Jan 2027, 20:00" / "الأحد 24 يناير 2027، 8:00 م"."""
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    local = moment.astimezone(ZoneInfo(timezone))
    if locale == "ar":
        hour = local.hour % 12 or 12
        period = "ص" if local.hour < 12 else "م"
        return (
            f"{AR_DAYS[local.weekday()]} {local.day} {AR_MONTHS[local.month - 1]} {local.year}، "
            f"{hour}:{local.minute:02d} {period}"
        )
    return local.strftime("%a %-d %b %Y, %H:%M")


# Friendly names for the time zones cohorts use (English, Arabic).
ZONE_NAMES: dict[str, tuple[str, str]] = {
    "Africa/Cairo": ("Cairo", "القاهرة"),
    "Asia/Riyadh": ("Riyadh", "الرياض"),
    "Asia/Dubai": ("Dubai", "دبي"),
    "Asia/Kuwait": ("Kuwait", "الكويت"),
    "Asia/Qatar": ("Doha", "الدوحة"),
    "Europe/London": ("London", "لندن"),
    "UTC": ("UTC", "UTC"),
}


def zone_name(timezone: str, locale: str) -> str:
    """City name for a time zone, e.g. Africa/Cairo -> Cairo / القاهرة (else unchanged)."""
    names = ZONE_NAMES.get(timezone)
    return (names[1] if locale == "ar" else names[0]) if names else timezone
