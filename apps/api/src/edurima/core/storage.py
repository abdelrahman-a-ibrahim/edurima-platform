"""Object storage port: private files behind short-lived signed URLs.

Application code depends only on :class:`ObjectStorage`. The S3 implementation
(Cloudflare R2 in production, MinIO locally, AWS S3 later) lives in
``edurima.adapters.s3``. Moving providers is a configuration change
(``docs/architecture/scalability.md``).

Files are never served by the API: clients upload and download straight to and
from storage with presigned URLs that expire within minutes.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Protocol
from urllib.parse import quote

from fastapi import Depends, Request

from edurima.core.config import Settings


@dataclass(frozen=True)
class ObjectInfo:
    """What storage reports about a stored object."""

    size: int
    content_type: str
    # Changes whenever the contents change (a hash or version from the provider).
    etag: str = ""


@dataclass(frozen=True)
class StoredFile:
    """The contents of a small object, with the ETag of exactly that version."""

    data: bytes
    etag: str


class ObjectStorage(Protocol):
    """A private bucket. Every method takes the full object key."""

    def presign_put(
        self, key: str, *, content_type: str, expires_in: int, size: int | None = None
    ) -> str:
        """URL that accepts a ``PUT`` of this key with exactly this type (and size, if given)."""
        ...

    def presign_get(self, key: str, *, expires_in: int, filename: str | None = None) -> str:
        """URL that reads this key until it expires; ``filename`` makes it a download."""
        ...

    async def head(self, key: str) -> ObjectInfo | None:
        """Size and type of the object, or ``None`` when it does not exist."""
        ...

    async def read(self, key: str, *, max_bytes: int) -> StoredFile | None:
        """Contents of a small object; ``None`` when missing or over ``max_bytes``."""
        ...

    async def write(self, key: str, data: bytes, *, content_type: str) -> None:
        """Store a small object made by the platform itself."""
        ...

    async def delete(self, key: str) -> None:
        """Delete the object (deleting a missing key is not an error)."""
        ...

    async def delete_prefix(self, prefix: str) -> int:
        """Delete every object whose key starts with ``prefix``; return how many."""
        ...

    # --- Large uploads in parts (#13) -------------------------------------------
    async def create_multipart(self, key: str, *, content_type: str) -> str:
        """Open an upload in parts and return its id."""
        ...

    def presign_part(self, key: str, upload_id: str, number: int, *, expires_in: int) -> str:
        """URL that accepts a ``PUT`` of one part (numbers start at 1)."""
        ...

    async def complete_multipart(self, key: str, upload_id: str) -> bool:
        """Join the stored parts into the object; ``False`` when nothing was uploaded."""
        ...

    async def abort_multipart(self, key: str, upload_id: str) -> None:
        """Drop an unfinished upload and its parts (an unknown id is not an error)."""
        ...

    # --- Files on this machine (the transcoder, #13) ------------------------------
    async def download_file(self, key: str, path: Path) -> None:
        """Copy the object to ``path`` without loading it into memory."""
        ...

    async def upload_file(self, path: Path, key: str, *, content_type: str) -> None:
        """Store the file at ``path``."""
        ...


class MemoryStorage:
    """In-process storage for tests and runs without S3.

    Presigned URLs are fake (``memory://``): they encode the key and expiry so
    tests can assert on them, but nothing can download from them.
    """

    def __init__(self) -> None:
        """Start with an empty bucket."""
        self.objects: dict[str, ObjectInfo] = {}
        self.contents: dict[str, bytes] = {}
        # Open uploads in parts: upload id -> part number -> data.
        self.parts: dict[str, dict[int, bytes]] = {}

    def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store a file, as a browser would with a signed URL (tests only)."""
        etag = hashlib.sha256(data).hexdigest()
        self.objects[key] = ObjectInfo(size=len(data), content_type=content_type, etag=etag)
        self.contents[key] = data

    def presign_put(
        self, key: str, *, content_type: str, expires_in: int, size: int | None = None
    ) -> str:
        """Fake upload URL."""
        return f"memory://put/{quote(key)}?expires_in={expires_in}"

    def presign_get(self, key: str, *, expires_in: int, filename: str | None = None) -> str:
        """Fake download URL."""
        name = f"&filename={quote(filename)}" if filename else ""
        return f"memory://get/{quote(key)}?expires_in={expires_in}{name}"

    async def head(self, key: str) -> ObjectInfo | None:
        """Info of a stored object (tests put objects into ``objects`` directly)."""
        return self.objects.get(key)

    async def read(self, key: str, *, max_bytes: int) -> StoredFile | None:
        """Contents stored with ``put``."""
        data = self.contents.get(key)
        if data is None or len(data) > max_bytes:
            return None
        return StoredFile(data=data, etag=self.objects[key].etag)

    async def write(self, key: str, data: bytes, *, content_type: str) -> None:
        """Same as ``put``."""
        self.put(key, data, content_type)

    async def delete(self, key: str) -> None:
        """Forget the object."""
        self.objects.pop(key, None)
        self.contents.pop(key, None)

    async def delete_prefix(self, prefix: str) -> int:
        """Forget every object under the prefix."""
        keys = [key for key in self.objects if key.startswith(prefix)]
        for key in keys:
            await self.delete(key)
        return len(keys)

    async def create_multipart(self, key: str, *, content_type: str) -> str:
        """Open an upload; the id carries the type for ``complete_multipart``."""
        upload_id = f"{len(self.parts) + 1}:{content_type}"
        self.parts[upload_id] = {}
        return upload_id

    def presign_part(self, key: str, upload_id: str, number: int, *, expires_in: int) -> str:
        """Fake part URL."""
        return f"memory://part/{quote(key)}?number={number}&expires_in={expires_in}"

    async def complete_multipart(self, key: str, upload_id: str) -> bool:
        """Join the parts that tests put into ``parts``."""
        parts = self.parts.pop(upload_id, {})
        if not parts:
            return False
        data = b"".join(parts[number] for number in sorted(parts))
        self.put(key, data, upload_id.split(":", 1)[1])
        return True

    async def abort_multipart(self, key: str, upload_id: str) -> None:
        """Forget the parts."""
        self.parts.pop(upload_id, None)

    async def download_file(self, key: str, path: Path) -> None:
        """Write the stored contents to a file."""
        path.write_bytes(self.contents[key])  # noqa: ASYNC240 (tests only)

    async def upload_file(self, path: Path, key: str, *, content_type: str) -> None:
        """Store a file's contents."""
        self.put(key, path.read_bytes(), content_type)  # noqa: ASYNC240 (tests only)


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
