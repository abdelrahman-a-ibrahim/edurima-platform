"""How a person is named to other students: never with a full surname."""


def short_name(full_name: str) -> str:
    """Shorten "Mona Adel" to "Mona A."; a single name stays as it is."""
    first, *rest = full_name.split() or [""]
    return f"{first} {rest[-1][0]}." if rest else first
