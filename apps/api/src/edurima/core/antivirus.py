"""Antivirus port: is this uploaded file malware? (#152).

Business code depends only on :class:`VirusScanner`. The ClamAV implementation
lives in ``edurima.adapters.clamav``; ``ANTIVIRUS_BACKEND`` chooses.
"""

from typing import Protocol

from edurima.core.config import Settings

# The harmless industry test string that every antivirus product reports
# (https://www.eicar.org). Split so scanners do not flag this source file.
EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


class ScannerUnavailableError(Exception):
    """The scanner gave no verdict. Callers must treat the file as not yet scanned."""


class VirusScanner(Protocol):
    """Scans file contents."""

    async def scan(self, data: bytes) -> str | None:
        """Name of the malware found, or ``None`` when the file is clean.

        Raises:
            ScannerUnavailableError: No verdict could be reached.
        """
        ...


class TestStringScanner:
    """Development scanner: knows only the EICAR test string. Refused in production."""

    # Keeps pytest from collecting this class because of its name.
    __test__ = False

    async def scan(self, data: bytes) -> str | None:
        """Report the EICAR string, pass everything else."""
        return "Eicar-Test-Signature" if EICAR in data else None


def create_scanner(settings: Settings) -> VirusScanner:
    """Build the scanner chosen by ``ANTIVIRUS_BACKEND``."""
    if settings.antivirus_backend == "test-string":
        return TestStringScanner()
    from edurima.adapters.clamav import ClamdScanner

    return ClamdScanner(settings.clamd_host, settings.clamd_port)
