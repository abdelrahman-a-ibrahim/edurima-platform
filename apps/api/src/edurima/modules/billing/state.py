"""Order state machine (#97).

    pending --> paid --> refunded
       |
       +-----> failed
       +-----> expired

Transitions are idempotent: asking for the state an order is already in is a
no-op (webhooks and admin clicks may arrive twice). Anything else raises.
"""

from edurima.core.errors import ConflictError

ALLOWED: dict[str, frozenset[str]] = {
    "pending": frozenset({"paid", "failed", "expired"}),
    "paid": frozenset({"refunded"}),
    "failed": frozenset(),
    "expired": frozenset({"paid"}),  # money can arrive after the hold expired (see service)
    "refunded": frozenset(),
}


class InvalidTransitionError(ConflictError):
    """The order can't move from its current state to the requested one."""

    code = "invalid_order_transition"
    title = "This order can't be changed that way"


def check_transition(current: str, target: str) -> bool:
    """Return True if the order must change, False if it is already in ``target``.

    Raises:
        InvalidTransitionError: ``target`` is not reachable from ``current``.
    """
    if current == target:
        return False
    if target not in ALLOWED.get(current, frozenset()):
        raise InvalidTransitionError(f"Order is {current}; it can't become {target}.")
    return True
