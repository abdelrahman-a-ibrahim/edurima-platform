"""Object storage port: private files behind short-lived signed URLs.

Application code depends only on :class:`ObjectStorage`. The S3 implementation
(Cloudflare R2 in production, MinIO locally, AWS S3 later) lives in
``edurima.adapters.s3``. Moving providers is a configuration change
(``docs/architecture/scalability.md``).

Files are never served by the API: clients upload and download straight to and
from storage with presigned URLs that expire within minutes.
"""

from dataclasses import dataclass
from typing import Annotated, Protocol
from urllib.parse import quote

from fastapi import Depends, Request

from edurima.core.config import Settings


@dataclass(frozen=True)
class ObjectInfo:
    """What storage reports about a stored object."""

    size: int
    content_type: str


class ObjectStorage(Protocol):
    """A private bucket. Every method takes the full object key."""

    def presign_put(self, key: str, *, content_type: str, expires_in: int) -> str:
        """URL that accepts one ``PUT`` of this key with exactly this content type."""
        ...

    def presign_get(self, key: str, *, expires_in: int) -> str:
        """URL that reads this key until it expires."""
        ...

    async def head(self, key: str) -> ObjectInfo | None:
        """Size and type of the object, or ``None`` when it does not exist."""
        ...

    async def delete(self, key: str) -> None:
        """Delete the object (deleting a missing key is not an error)."""
        ...


class MemoryStorage:
    """In-process storage for tests and runs without S3.

    Presigned URLs are fake (``memory://``): they encode the key and expiry so
    tests can assert on them, but nothing can download from them.
    """

    def __init__(self) -> None:
        """Start with an empty bucket."""
        self.objects: dict[str, ObjectInfo] = {}

    def presign_put(self, key: str, *, content_type: str, expires_in: int) -> str:
        """Fake upload URL."""
        return f"memory://put/{quote(key)}?expires_in={expires_in}"

    def presign_get(self, key: str, *, expires_in: int) -> str:
        """Fake download URL."""
        return f"memory://get/{quote(key)}?expires_in={expires_in}"

    async def head(self, key: str) -> ObjectInfo | None:
        """Info of a stored object (tests put objects into ``objects`` directly)."""
        return self.objects.get(key)

    async def delete(self, key: str) -> None:
        """Forget the object."""
        self.objects.pop(key, None)


def create_storage(settings: Settings) -> ObjectStorage:
    """Build the storage backend chosen by ``STORAGE_BACKEND``."""
    if settings.storage_backend == "memory":
        return MemoryStorage()
    # Imported here so the S3 SDK loads only when it is used.
    from edurima.adapters.s3 import S3Storage

    return S3Storage(settings)


def get_storage(request: Request) -> ObjectStorage:
    """FastAPI dependency: the storage this app instance was built with."""
    storage: ObjectStorage = request.app.state.storage
    return storage


Storage = Annotated[ObjectStorage, Depends(get_storage)]
