"""Nicknames made of a word and a number, the same in both languages (#377)."""

import secrets

# key: (English, Arabic)
WORDS: dict[str, tuple[str, str]] = {
    "star": ("Star", "نجم"),
    "falcon": ("Falcon", "صقر"),
    "lion": ("Lion", "أسد"),
    "dolphin": ("Dolphin", "دلفين"),
    "rocket": ("Rocket", "صاروخ"),
    "planet": ("Planet", "كوكب"),
    "river": ("River", "نهر"),
    "mountain": ("Mountain", "جبل"),
    "cloud": ("Cloud", "غيمة"),
    "lightning": ("Lightning", "برق"),
    "sunrise": ("Sunrise", "شروق"),
    "moon": ("Moon", "قمر"),
    "eagle": ("Eagle", "نسر"),
    "tiger": ("Tiger", "نمر"),
    "panda": ("Panda", "باندا"),
    "compass": ("Compass", "بوصلة"),
    "lantern": ("Lantern", "فانوس"),
    "pearl": ("Pearl", "لؤلؤة"),
    "diamond": ("Diamond", "ماسة"),
    "wave": ("Wave", "موجة"),
    "breeze": ("Breeze", "نسيم"),
    "forest": ("Forest", "غابة"),
    "island": ("Island", "جزيرة"),
    "horizon": ("Horizon", "أفق"),
}


def new_nickname() -> tuple[str, int]:
    """A random word and a number from 100 to 9999."""
    return secrets.choice(list(WORDS)), 100 + secrets.randbelow(9900)


def shown(word: str, number: int) -> tuple[str, str]:
    """The nickname in English and Arabic."""
    en, ar = WORDS.get(word, WORDS["star"])
    return f"{en} {number}", f"{ar} {number}"
