"""Wait for the first database connection of a short-lived process (#309).

Kubernetes may refuse a new pod's connections for its first moments, until its
NetworkPolicy rules are in place. A long-running service recovers by itself; a
one-shot job such as the migration must wait instead of failing the deploy.
"""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

logger = logging.getLogger(__name__)


async def connect_with_retry(
    engine: AsyncEngine, *, timeout_seconds: float = 60.0, delay_seconds: float = 1.0
) -> AsyncConnection:
    """Open a connection, retrying network errors until ``timeout_seconds`` pass.

    Only the network is retried (``OSError``: refused, unreachable, name not
    found). Wrong credentials or a missing database fail at once. The caller
    closes the returned connection.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout_seconds
    while True:
        try:
            return await engine.connect()
        except OSError as error:
            # The next attempt would start after the deadline: report the cause.
            if loop.time() + delay_seconds > deadline:
                raise
            logger.warning("database not reachable yet (%s), retrying", type(error).__name__)
            await asyncio.sleep(delay_seconds)
