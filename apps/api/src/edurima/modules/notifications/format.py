"""Formatting for emails, in the recipient's language (#110).

Emails can't run the browser's Intl APIs, so dates and money are formatted
here. Arabic uses Arabic day and month names with Western digits (as Egyptian
banks and services do in email).
"""

from datetime import date, datetime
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


def format_date(value: str | date, locale: str) -> str:
    """A calendar day: "Sun 24 Jan 2027" / "الأحد 24 يناير 2027" (empty stays empty)."""
    if not value:
        return ""
    day = date.fromisoformat(value) if isinstance(value, str) else value
    if locale == "ar":
        return f"{AR_DAYS[day.weekday()]} {day.day} {AR_MONTHS[day.month - 1]} {day.year}"
    return day.strftime("%a %-d %b %Y")


def gmt_offset(moment: datetime, timezone: str) -> str:
    """Offset from GMT at that moment, e.g. "GMT+2" (Cairo in winter) or "GMT+5:30"."""
    offset = moment.astimezone(ZoneInfo(timezone)).utcoffset()
    minutes = int(offset.total_seconds() // 60) if offset else 0
    if minutes == 0:
        return "GMT"
    hours, rest = divmod(abs(minutes), 60)
    return f"GMT{'+' if minutes > 0 else '-'}{hours}" + (f":{rest:02d}" if rest else "")


def format_when(
    value: str | datetime, timezone: str, locale: str, *, with_city: bool = True
) -> str:
    """A moment in a time zone, always with its GMT offset.

    Students live in several countries, so a time never appears without GMT:
    "Sun 24 Jan 2027, 20:00 Cairo time (GMT+2)" /
    "الأحد 24 يناير 2027، 8:00 م بتوقيت القاهرة (GMT+2)". Lists that already
    name the city in their heading pass ``with_city=False``.
    """
    moment = datetime.fromisoformat(value) if isinstance(value, str) else value
    local = moment.astimezone(ZoneInfo(timezone))
    city = zone_name(timezone, locale)
    if locale == "ar":
        hour = local.hour % 12 or 12
        period = "ص" if local.hour < 12 else "م"
        text = f"{format_date(local.date(), 'ar')}، {hour}:{local.minute:02d} {period}"
        text += f" بتوقيت {city}" if with_city else ""
    else:
        text = f"{format_date(local.date(), 'en')}, {local.strftime('%H:%M')}"
        text += f" {city} time" if with_city else ""
    return f"{text} ({gmt_offset(moment, timezone)})"


def time_left(starts_at: datetime, now: datetime, locale: str) -> str:
    """How soon a lecture starts: "in 1 hour", or the real minutes when it's less.

    The 1-hour reminder normally leaves within a minute of one hour before. A
    student enrolled later than that (their transfer was confirmed late) must
    not read "1 hour" when 20 minutes are left.
    """
    minutes = round((starts_at - now).total_seconds() / 60)
    if minutes >= 55:
        return "بعد ساعة" if locale == "ar" else "in 1 hour"
    if minutes < 1:
        return "الآن" if locale == "ar" else "now"
    if locale != "ar":
        return f"in {minutes} minute{'s' if minutes > 1 else ''}"
    # Arabic counts: one, two, 3-10 (plural), 11+ (singular).
    if minutes <= 2:
        return "بعد دقيقة" if minutes == 1 else "بعد دقيقتين"
    return f"بعد {minutes} {'دقائق' if minutes <= 10 else 'دقيقة'}"


def day_word(starts_at: datetime, now: datetime, timezone: str, locale: str) -> str:
    """Return "today" or "tomorrow" on the cohort's calendar (for the 24-hour reminder)."""
    zone = ZoneInfo(timezone)
    today = starts_at.astimezone(zone).date() == now.astimezone(zone).date()
    if locale == "ar":
        return "اليوم" if today else "غدًا"
    return "today" if today else "tomorrow"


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
