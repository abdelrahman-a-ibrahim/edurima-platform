"""How people appear in the community (#356): never with an email or a full surname."""

from edurima.modules.auth.service import UserContact


def display_name(person: UserContact | None) -> str:
    """Students as "Mona A.", staff in full, nothing for a deleted account."""
    if person is None or not person.full_name:
        return ""
    if person.role != "student":
        return person.full_name
    first, *rest = person.full_name.split()
    return f"{first} {rest[-1][0]}." if rest else first
