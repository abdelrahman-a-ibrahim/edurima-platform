# `media` module

> Status: private lecture recordings are done (#163). Transcoding and secure playback for recorded courses come in phase 2 (#13, #14).

## Purpose
Files and video: private uploads, short-lived signed URLs, and later the transcoding pipeline and secure playback.

## Features
- Recording upload (#163): an admin asks for a presigned PUT URL and the browser uploads the MP4 straight to the private bucket, so large files never pass through the API. Each upload gets a fresh key under `tenants/{tenant_id}/recordings/{session_id}/`.
- Verification: before a key is attached the service checks that it sits under the lecture's prefix (no `..`), that the file exists, that its type is `video/mp4` and that it is at most `RECORDING_MAX_BYTES`. A file that fails the type or size check is deleted.
- Playback: a signed GET URL valid for `MEDIA_URL_TTL_SECONDS` (5 minutes by default) plus `renew_after` (60% of the lifetime). The web player fetches a fresh URL silently before the old one expires and after a playback error, keeping the position, so the URL lifetime is never tied to the video length.
- Payment screenshots (#152): the same signed upload for images, under `tenants/{tenant_id}/payment-proofs/`, with the exact size signed as well. `image_type()` reads the real type from the first bytes. `billing` owns the scan and the deletion.
- Deletion when a recording is replaced or removed, or its lecture is deleted.
- The bucket stays private: there are no public URLs, and the signed URL is the only way to read a file.

## Public interface
`service.py` (other modules may import only this):
- `create_recording_upload(storage, settings, *, tenant_id, session_id) -> UploadTicket` (`key`, `url`, `headers`, `expires_at`).
- `verify_recording_upload(storage, settings, *, tenant_id, session_id, key)`: raises `BadRequestError` (400) when the key belongs to another lecture or tenant, the file is missing, or it is not an MP4 within the size limit.
- `playback_ticket(storage, settings, key) -> PlaybackTicket` (`url`, `expires_at`, `renew_after`).
- `delete_recording(storage, key)`.

The module has no router of its own: `cohorts` owns the recording endpoints and checks enrollment before it asks for a URL.

## Connections
- Depends on: `edurima.core.storage` (the `ObjectStorage` port), `edurima.core.config`, `edurima.core.errors`.
- Used by: `cohorts.admin_router` (upload, attach, remove) and `cohorts.student_router` (playback).
- Storage provider: `edurima.adapters.s3` (MinIO locally, Cloudflare R2 in production, AWS S3 later).

## Data
No tables yet. The object key of a lecture's recording is stored in `cohort_sessions.recording_key`. Objects live under `tenants/{tenant_id}/...`, so every key is tenant-scoped.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `MEDIA_URL_TTL_SECONDS` | `300` | Lifetime of a playback URL (30 to 3600) |
| `RECORDING_UPLOAD_TTL_SECONDS` | `10800` | Lifetime of an upload URL (3 hours for large files on slow links) |
| `RECORDING_MAX_BYTES` | `10737418240` | Largest recording accepted (10 GiB) |

Bucket settings (`STORAGE_BACKEND`, `S3_*`) are described in `core/README.md`. The bucket needs a CORS rule that allows `PUT` and `GET` from the web origin; the web CSP allows the storage origin through `STORAGE_ORIGIN`.

## How to test
`uv run pytest tests/modules/test_recordings.py`. The tests use `MemoryStorage`, plus an offline check of the S3 signatures. Set `S3_TEST_ENDPOINT=http://localhost:9000` with MinIO running (`docker compose up minio minio-init`) to also run the real upload and download round trip.
