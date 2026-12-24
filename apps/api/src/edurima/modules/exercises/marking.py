"""Marking one answer. Pure functions: no database, no clock (#376)."""

import re
import unicodedata

from edurima.modules.exercises.models import ExerciseQuestion

# Arabic and Persian digits, and the Arabic decimal comma, as people type them.
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")


def clean(text: str) -> str:
    """How two written answers are compared: digits, case and extra spaces don't matter."""
    text = unicodedata.normalize("NFKC", text).translate(_DIGITS)
    return re.sub(r"\s+", " ", text).strip().casefold()


def to_number(text: str) -> float | None:
    """The number a student typed, or None when it isn't one."""
    if not re.fullmatch(r"[+-]?(\d{1,15}(\.\d{1,10})?|\.\d{1,10})", value := clean(text)):
        return None
    return float(value)


def is_right(question: ExerciseQuestion, answer: list[str]) -> bool:
    """Whether ``answer`` is right; an empty answer never is."""
    if not answer or not question.accepted:
        return False
    if question.kind == "order":
        return answer == question.accepted
    if question.kind in ("one", "many"):
        # Sets, but a repeated id is not a way to send a longer answer.
        return len(answer) == len(set(answer)) and set(answer) == set(question.accepted)
    if len(answer) != 1:
        return False
    if question.kind == "number":
        given, right = to_number(answer[0]), to_number(question.accepted[0])
        if given is None or right is None:
            return False
        # The tiny extra covers floating point: 0.1 + 0.2.
        return abs(given - right) <= question.tolerance + 1e-9
    return clean(answer[0]) in {clean(accepted) for accepted in question.accepted}
