"""Antivirus port and the clamd adapter (#152), against a small fake clamd."""

import asyncio
import os
import struct

import pytest

from edurima.adapters.clamav import ClamdScanner
from edurima.core.antivirus import EICAR, ScannerUnavailableError, TestStringScanner


async def _scan_with(reply: bytes, data: bytes) -> tuple[str | None, bytes]:
    """Scan ``data`` with a fake clamd that answers ``reply``; return verdict and received data."""
    received = b""

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal received
        assert await reader.readuntil(b"\0") == b"zINSTREAM\0"
        # Length-prefixed chunks until an empty one.
        while size := struct.unpack("!I", await reader.readexactly(4))[0]:
            received += await reader.readexactly(size)
        writer.write(reply)
        writer.close()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        return await ClamdScanner("127.0.0.1", port, timeout=5).scan(data), received


async def test_clamd_verdicts() -> None:
    # Bigger than one chunk, so the framing is exercised too.
    data = os.urandom(200_000)
    assert await _scan_with(b"stream: OK\0", data) == (None, data)
    verdict, _ = await _scan_with(b"stream: Eicar-Test-Signature FOUND\0", b"x")
    assert verdict == "Eicar-Test-Signature"


@pytest.mark.parametrize("reply", [b"INSTREAM size limit exceeded. ERROR\0", b""])
async def test_no_verdict_is_never_clean(reply: bytes) -> None:
    with pytest.raises(ScannerUnavailableError):
        await _scan_with(reply, b"x")


async def test_unreachable_clamd_is_never_clean() -> None:
    with pytest.raises(ScannerUnavailableError):
        await ClamdScanner("127.0.0.1", 1, timeout=2).scan(b"x")


async def test_development_scanner_flags_the_eicar_file() -> None:
    assert await TestStringScanner().scan(b"prefix" + EICAR) is not None
    assert await TestStringScanner().scan(b"a normal file") is None


@pytest.mark.skipif("CLAMD_TEST_PORT" not in os.environ, reason="needs a real clamd")
async def test_real_clamd_flags_the_eicar_file() -> None:
    """Run by hand or in CI with a ClamAV container: CLAMD_TEST_PORT=3310."""
    scanner = ClamdScanner("127.0.0.1", int(os.environ["CLAMD_TEST_PORT"]))
    assert "Eicar" in (await scanner.scan(EICAR) or "")
    assert await scanner.scan(b"\x89PNG\r\n\x1a\n" + os.urandom(100_000)) is None
