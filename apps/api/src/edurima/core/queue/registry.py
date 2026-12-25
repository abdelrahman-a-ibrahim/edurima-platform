"""Registries for job handlers and event subscriptions.

Modules declare at import time:

    @job_handler("notifications.send_email")
    async def send_email(ctx: JobContext, payload: dict) -> None: ...

    subscribe("user.registered", "notifications.send_verification_email")

The relay uses ``subscribers(topic)`` to fan an event out into jobs, and the
worker uses ``handler(kind)`` to run them. Handlers MUST be idempotent: a job
can run more than once (retries, crashes after the side effect).
"""

from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class JobContext:
    """What a handler receives besides its payload."""

    job_id: UUID
    tenant_id: UUID | None
    attempt: int
    # Session in the job's own transaction: committed if the handler succeeds.
    session: AsyncSession


class Later(Exception):  # noqa: N818 (an answer of the handler, not an error)
    """Raised by a handler to run the same job again at ``run_at``.

    Nothing failed, so it uses up no attempt. What the handler wrote is rolled back.
    """

    def __init__(self, run_at: datetime) -> None:
        """Remember when to run."""
        super().__init__(f"again at {run_at.isoformat()}")
        self.run_at = run_at


Handler = Callable[[JobContext, dict[str, Any]], Awaitable[None]]

_handlers: dict[str, Handler] = {}
_subscriptions: dict[str, list[str]] = defaultdict(list)


def job_handler(kind: str) -> Callable[[Handler], Handler]:
    """Register the decorated coroutine as the handler for jobs of ``kind``."""

    def decorator(func: Handler) -> Handler:
        # Two handlers for one kind would make behaviour depend on import order.
        if kind in _handlers and _handlers[kind] is not func:
            raise ValueError(f"duplicate job handler for {kind!r}")
        _handlers[kind] = func
        return func

    return decorator


def subscribe(topic: str, job_kind: str) -> None:
    """Make every event on ``topic`` create a job of ``job_kind``."""
    if job_kind not in _subscriptions[topic]:
        _subscriptions[topic].append(job_kind)


def handler(kind: str) -> Handler | None:
    """Return the handler registered for ``kind`` (None if unknown)."""
    return _handlers.get(kind)


def subscribers(topic: str) -> list[str]:
    """Return the job kinds subscribed to ``topic``."""
    return list(_subscriptions.get(topic, []))


# --- Periodic tasks ---------------------------------------------------------------
PeriodicFunc = Callable[[AsyncSession], Awaitable[int]]


@dataclass
class PeriodicTask:
    """A function the worker runs every ``every_seconds`` (one worker at a time)."""

    name: str
    every_seconds: int
    func: PeriodicFunc
    per_tenant: bool = True


_periodic: dict[str, PeriodicTask] = {}


def periodic_task(
    name: str, every_seconds: int, *, per_tenant: bool = True
) -> Callable[[PeriodicFunc], PeriodicFunc]:
    """Register the decorated coroutine ``func(session) -> processed_count`` as periodic.

    It runs once for each tenant, inside that tenant. ``per_tenant=False`` runs it
    once and shows it every tenant's rows (metrics, the queue's own cleaning).
    """

    def decorator(func: PeriodicFunc) -> PeriodicFunc:
        _periodic[name] = PeriodicTask(name, every_seconds, func, per_tenant)
        return func

    return decorator


def periodic_tasks() -> list[PeriodicTask]:
    """Return all registered periodic tasks."""
    return list(_periodic.values())
