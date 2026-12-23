"""ClamAV implementation of the antivirus port, over clamd's TCP protocol.

Uses the ``INSTREAM`` command: the file travels in length-prefixed chunks and
clamd answers one line. The protocol is small and stable, so no client library
is needed. Nothing is written to disk on either side by us.
"""

import asyncio
import struct

from edurima.core.antivirus import ScannerUnavailableError

_CHUNK = 64 * 1024


class ClamdScanner:
    """Talks to one clamd service."""

    def __init__(self, host: str, port: int, *, timeout: float = 60) -> None:
        """Remember where clamd listens; ``timeout`` covers the whole scan."""
        self._host = host
        self._port = port
        self._timeout = timeout

    async def scan(self, data: bytes) -> str | None:
        """Scan ``data``; see :class:`edurima.core.antivirus.VirusScanner`."""
        try:
            async with asyncio.timeout(self._timeout):
                reply = await self._instream(data)
        except (OSError, TimeoutError, asyncio.IncompleteReadError) as exc:
            raise ScannerUnavailableError(f"clamd: {type(exc).__name__}: {exc}") from exc
        # "stream: OK", "stream: <name> FOUND", or an error such as a size limit.
        if reply == "stream: OK":
            return None
        if reply.startswith("stream: ") and reply.endswith(" FOUND"):
            return reply.removeprefix("stream: ").removesuffix(" FOUND")
        raise ScannerUnavailableError(f"clamd: {reply[:200]}")

    async def _instream(self, data: bytes) -> str:
        """Send ``data`` and return clamd's reply line."""
        reader, writer = await asyncio.open_connection(self._host, self._port)
        try:
            # "z" commands end with a NUL byte, and so does the reply.
            writer.write(b"zINSTREAM\0")
            for start in range(0, len(data), _CHUNK):
                chunk = data[start : start + _CHUNK]
                writer.write(struct.pack("!I", len(chunk)) + chunk)
                await writer.drain()
            # A zero-length chunk ends the stream.
            writer.write(struct.pack("!I", 0))
            await writer.drain()
            return (await reader.readuntil(b"\0"))[:-1].decode(errors="replace").strip()
        finally:
            writer.close()
