"""S3 implementation of the object storage port (Cloudflare R2, MinIO, AWS S3).

Presigning is a local computation (no network). ``head`` and ``delete`` call
the provider. boto3 is synchronous, so those calls run in a worker thread to
keep the event loop free. They use short timeouts and adaptive retries
(``docs/architecture/scalability.md``: timeouts and retries on every external
call).
"""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import quote

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from edurima.core.config import Settings
from edurima.core.storage import ObjectInfo, StoredFile

# Type stubs are a development dependency; they are not in the production image.
if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_s3.type_defs import CompletedPartTypeDef, ObjectIdentifierTypeDef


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

    def presign_get(self, key: str, *, expires_in: int, filename: str | None = None) -> str:
        """Download URL, valid for ``expires_in`` seconds."""
        params = {"Bucket": self._bucket, "Key": key}
        if filename is not None:
            # RFC 6266: the encoded form carries Arabic names and can't break the header.
            params["ResponseContentDisposition"] = (
                f"attachment; filename*=UTF-8''{quote(filename, safe='')}"
            )
        return self._signer.generate_presigned_url(
            "get_object", Params=params, ExpiresIn=expires_in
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

    async def write(self, key: str, data: bytes, *, content_type: str) -> None:
        """Store ``data`` in one request."""
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    async def delete(self, key: str) -> None:
        """Delete the object (S3 answers success for missing keys too)."""
        await asyncio.to_thread(self._client.delete_object, Bucket=self._bucket, Key=key)

    async def delete_prefix(self, prefix: str) -> int:
        """List and delete in batches of 1000, the most S3 accepts at once."""

        def purge() -> int:
            """Blocking loop over the pages of the listing."""
            deleted = 0
            pages = self._client.get_paginator("list_objects_v2").paginate(
                Bucket=self._bucket, Prefix=prefix
            )
            for page in pages:
                keys: list[ObjectIdentifierTypeDef] = [
                    {"Key": item["Key"]} for item in page.get("Contents", [])
                ]
                if not keys:
                    continue
                answer = self._client.delete_objects(
                    Bucket=self._bucket, Delete={"Objects": keys, "Quiet": True}
                )
                # S3 answers 200 even when some keys failed: raise so the caller retries.
                if errors := answer.get("Errors"):
                    raise RuntimeError(f"{len(errors)} objects were not deleted")
                deleted += len(keys)
            return deleted

        return await asyncio.to_thread(purge)

    # --- Large uploads in parts (#13) -----------------------------------------------
    async def create_multipart(self, key: str, *, content_type: str) -> str:
        """Open the upload; the content type is fixed here, not by the browser."""
        answer = await asyncio.to_thread(
            self._client.create_multipart_upload,
            Bucket=self._bucket,
            Key=key,
            ContentType=content_type,
        )
        return answer["UploadId"]

    def presign_part(self, key: str, upload_id: str, number: int, *, expires_in: int) -> str:
        """Upload URL of one part."""
        return self._signer.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": number,
            },
            ExpiresIn=expires_in,
        )

    async def complete_multipart(self, key: str, upload_id: str) -> bool:
        """Join the parts storage has. The browser never needs to read an ETag."""

        def complete() -> bool:
            """List what arrived, then join it."""
            pages = self._client.get_paginator("list_parts").paginate(
                Bucket=self._bucket, Key=key, UploadId=upload_id
            )
            parts: list[CompletedPartTypeDef] = [
                {"PartNumber": part["PartNumber"], "ETag": part["ETag"]}
                for page in pages
                for part in page.get("Parts", [])
            ]
            if not parts:
                return False
            self._client.complete_multipart_upload(
                Bucket=self._bucket,
                Key=key,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )
            return True

        try:
            return await asyncio.to_thread(complete)
        except ClientError as error:
            # Already completed or aborted: the caller checks the object itself.
            if error.response.get("Error", {}).get("Code") == "NoSuchUpload":
                return False
            raise

    async def abort_multipart(self, key: str, upload_id: str) -> None:
        """Drop the parts, which cost storage until then."""
        try:
            await asyncio.to_thread(
                self._client.abort_multipart_upload,
                Bucket=self._bucket,
                Key=key,
                UploadId=upload_id,
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") != "NoSuchUpload":
                raise

    async def download_file(self, key: str, path: Path) -> None:
        """Streamed download with boto3's parallel ranges and retries."""
        await asyncio.to_thread(self._client.download_file, self._bucket, key, str(path))

    async def upload_file(self, path: Path, key: str, *, content_type: str) -> None:
        """Streamed upload."""
        await asyncio.to_thread(
            self._client.upload_file,
            str(path),
            self._bucket,
            key,
            ExtraArgs={"ContentType": content_type},
        )
