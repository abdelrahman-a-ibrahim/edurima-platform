"""Public way for business modules to enqueue a job directly.

Prefer ``publish_event`` (outbox) when reacting to a data change. Use
``enqueue_job`` for scheduled or deduplicated work, e.g. "send the 1-hour
reminder for session S to user U" exactly once, thanks to ``dedupe_key``.
"""

from edurima.core.queue.postgres import count_done, drop_queued
from edurima.core.queue.postgres import enqueue as enqueue_job

__all__ = ["count_done", "drop_queued", "enqueue_job"]
