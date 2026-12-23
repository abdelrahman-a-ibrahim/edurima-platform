"""S3 implementation of the object storage port (Cloudflare R2, MinIO, AWS S3).

Presigning is a local computation (no network). ``head`` and ``delete`` call
the provider. boto3 is synchronous, so those calls run in a worker thread to
keep the event loop free. They use short timeouts and adaptive retries
(``docs/architecture/scalability.md``: timeouts and retries on every external
call).
"""

import asyncio
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from edurima.core.config import Settings
from edurima.core.storage import ObjectInfo, StoredFile

# Type stubs are a development dependency; they are not in the production image.
if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


def _client(settings: Settings, endpoint_url: str | None) -> "S3Client":
    """An S3 client for one endpoint."""
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
        config=Config(
            # SigV4 is required by R2 and MinIO. Path-style URLs work on
            # every S3-compatible provider without wildcard DNS.
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=3,
            read_timeout=10,
            retries={"max_attempts": 3, "mode": "adaptive"},
        ),
    )


class S3Storage:
    """One private bucket accessed through the S3 API."""

    def __init__(self, settings: Settings) -> None:
        """Build the clients from settings (no network call yet)."""
        self._bucket = settings.s3_bucket
        self._client = _client(settings, settings.s3_endpoint_url)
        # A signature covers the host, so URLs for the browser are signed with
        # the public endpoint when it differs from the internal one.
        public = settings.s3_public_endpoint_url
        self._signer = _client(settings, public) if public else self._client

    def presign_put(
        self, key: str, *, content_type: str, expires_in: int, size: int | None = None
    ) -> str:
        """Upload URL. Type and size are signed: storage refuses an upload that differs."""
        params: dict[str, object] = {
            "Bucket": self._bucket,
            "Key": key,
            "ContentType": content_type,
        }
        if size is not None:
            params["ContentLength"] = size
        return self._signer.generate_presigned_url(
            "put_object", Params=params, ExpiresIn=expires_in
        )

    def presign_get(self, key: str, *, expires_in: int) -> str:
        """Download URL, valid for ``expires_in`` seconds."""
        return self._signer.generate_presigned_url(
            "get_object", Params={"Bucket": self._bucket, "Key": key}, ExpiresIn=expires_in
        )

    async def head(self, key: str) -> ObjectInfo | None:
        """Size and content type of the object; ``None`` if it does not exist."""
        try:
            meta = await asyncio.to_thread(self._client.head_object, Bucket=self._bucket, Key=key)
        except ClientError as error:
            # A missing object answers 404 (or NoSuchKey on some providers).
            if error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise
        return ObjectInfo(
            size=meta["ContentLength"], content_type=meta.get("ContentType", ""), etag=meta["ETag"]
        )

    async def read(self, key: str, *, max_bytes: int) -> StoredFile | None:
        """Download a small object; ``None`` if it is missing or over ``max_bytes``."""

        def download() -> StoredFile | None:
            """One blocking request: the ETag belongs to exactly the bytes returned."""
            try:
                found = self._client.get_object(Bucket=self._bucket, Key=key)
            except ClientError as error:
                if error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                    return None
                raise
            with found["Body"] as body:
                # Never read more than the limit, whatever size is announced.
                data = body.read(max_bytes + 1)
            return None if len(data) > max_bytes else StoredFile(data=data, etag=found["ETag"])

        return await asyncio.to_thread(download)

    async def delete(self, key: str) -> None:
        """Delete the object (S3 answers success for missing keys too)."""
        await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)
