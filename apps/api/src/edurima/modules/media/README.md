# `media` module

> Status: lecture recordings (#163), payment screenshots (#152) and the video pipeline with protected playback (#13, #14) are done.

## Purpose
Files and video: private uploads, short-lived signed URLs, and the pipeline that turns course videos into encrypted streams.

## Features
- Recording upload (#163): an admin asks for a presigned PUT URL and the browser uploads the MP4 straight to the private bucket, so large files never pass through the API. Each upload gets a fresh key under `tenants/{tenant_id}/recordings/{session_id}/`.
- Verification: before a key is attached the service checks that it sits under the lecture's prefix (no `..`), that the file exists, that its type is `video/mp4` and that it is at most `RECORDING_MAX_BYTES`. A file that fails the type or size check is deleted.
- Playback: a signed GET URL valid for `MEDIA_URL_TTL_SECONDS` (5 minutes by default) plus `renew_after` (60% of the lifetime). The web player fetches a fresh URL silently before the old one expires and after a playback error, keeping the position, so the URL lifetime is never tied to the video length.
- Payment screenshots (#152): the same signed upload for images, under `tenants/{tenant_id}/payment-proofs/`, with the exact size signed as well. `image_type()` reads the real type from the first bytes. `billing` owns the scan and the deletion.
- Community images (#357): the same signed upload, under `tenants/{tenant_id}/community/{user_id}/`. `community` owns the scan, the clean copy and the deletion.
- Course videos (#13): see "Video pipeline" below.
- Deletion when a recording is replaced or removed, or its lecture is deleted.
- The bucket stays private: there are no public URLs, and the signed URL is the only way to read a file.

## Public interface
`images.py`: `clean_image` makes a safe WebP copy of a stranger's image: scaled down, no GPS or camera data (#357). It uses libvips (`pyvips`) with every reader blocked except JPEG, PNG and WebP. The `pyvips-binary` package carries libvips and its decoders inside, and `pip-audit` may not know advisories published for those, so also check the [libvips advisories](https://github.com/libvips/libvips/security/advisories) when updating.

`service.py` (with `images.py`, all that other modules may import):
- `create_recording_upload(storage, settings, *, tenant_id, session_id) -> UploadTicket` (`key`, `url`, `headers`, `expires_at`).
- `verify_recording_upload(storage, settings, *, tenant_id, session_id, key)`: raises `BadRequestError` (400) when the key belongs to another lecture or tenant, the file is missing, or it is not an MP4 within the size limit.
- `playback_ticket(storage, settings, key) -> PlaybackTicket` (`url`, `expires_at`, `renew_after`).
- `delete_recording(storage, key)`.
- `create_attachment_upload`, `verify_attachment_upload` and `attachment_url`: files that come with a lesson (`lesson_prefix`, #15), a live lecture (`lecture_prefix`, #424) or a project (`project_prefix`, #385).

Recordings have no router here: `cohorts` owns their endpoints and checks enrollment before it asks for a URL.

`router.py` (admin only, creation and deletion audited):
| Endpoint | What |
| --- | --- |
| `POST /admin/videos` | Start an upload: returns the video, the part size and the number of parts |
| `POST /admin/videos/{id}/parts` | Signed upload URLs for up to 20 parts |
| `POST /admin/videos/{id}/complete` | Join the parts, check the size, queue the video |
| `GET /admin/videos` | The library, newest first |
| `POST /admin/videos/{id}/retry` | Process a failed video again |
| `DELETE /admin/videos/{id}` | Delete the video and its files |

## Connections
- Depends on: `edurima.core.storage` (the `ObjectStorage` port), `edurima.core.config`, `edurima.core.errors`.
- Used by: `cohorts.admin_router` (upload, attach, remove) and `cohorts.student_router` (playback).
- Storage provider: `edurima.adapters.s3` (MinIO locally, Cloudflare R2 in production, AWS S3 later).

## Data
`videos`: title, status, source file, the transcoder's claim, and the result (length, qualities, folder, key). A video made from a lecture's recording (#30) reads the lecture's file and never deletes it. The object key of a lecture's recording is stored in `cohort_sessions.recording_key`. Objects live under `tenants/{tenant_id}/...`, so every key is tenant-scoped.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `MEDIA_URL_TTL_SECONDS` | `300` | Lifetime of a playback URL (30 to 3600) |
| `RECORDING_UPLOAD_TTL_SECONDS` | `10800` | Lifetime of an upload URL (3 hours for large files on slow links) |
| `RECORDING_MAX_BYTES` | `10737418240` | Largest recording accepted (10 GiB) |
| `VIDEO_MAX_BYTES` | `21474836480` | Largest course video accepted (20 GiB) |
| `VIDEO_UPLOAD_EXPIRY_HOURS` | `48` | An upload nobody finished is dropped after this |
| `TRANSCODE_DIR` | system temp folder | Where the transcoder keeps the source and its output (up to twice the size of the source) |
| `TRANSCODE_THREADS` | `0` | CPU threads for ffmpeg; 0 lets it decide |
| `WATERMARK_ENABLED` | `false` | Two versions of every segment (#165): twice the time and storage |

Bucket settings (`STORAGE_BACKEND`, `S3_*`) are described in `core/README.md`. The bucket needs a CORS rule that allows `PUT` and `GET` from the web origin; the web CSP allows the storage origin through `STORAGE_ORIGIN`.

## Video pipeline (#13)
1. **Upload.** The admin page cuts the MP4 into 64 MiB parts and sends three at a time straight to storage. A part that fails is sent again with a new URL, so a lost connection costs one part, not the file.
2. **Claim.** `python -m edurima.transcoder` takes the oldest waiting video for five minutes and keeps renewing. If it dies, the next run starts over; after three dead runs the video is marked failed. A run that lost its claim can't save anything.
3. **Transcode** (`transcoding.py`). One ffmpeg run makes 360p, 720p and 1080p (never larger than the source), in six-second segments that line up, so the player can change quality at any segment. A poster image is taken from a tenth of the way in.
4. **Encrypt.** Segments use AES-128 with a new random key per run. The segments are in the bucket and the key is in the database, so a leak of one of them shows nothing. Playlists hold the placeholder `edurima:key`, never an address.
5. **Publish.** Files go to `tenants/{tenant}/videos/{id}/hls/{run}/`; the row points there only when everything is uploaded.

ffmpeg reads the upload only as an MP4 from a local file: a crafted file can't make it open other files or addresses.

The process is not a job of the queue: jobs hold a database transaction and a five-minute lease, and a video can take an hour. In Kubernetes a CronJob starts it every five minutes and it exits when nothing waits (`infra/k8s/values/*/transcoder.yaml`). It has its own image, because ffmpeg adds about 550 MB that the API doesn't need.

Locally: `docker compose --profile video up -d transcoder`, or `uv run python -m edurima.transcoder --watch` with ffmpeg installed.

## Invisible watermark (#165)
Off until `WATERMARK_ENABLED` is on; then it applies to videos processed from that moment.

1. **Two versions.** Every segment is encoded twice. Version A adds a very faint, blurred pattern of lighter and darker areas, version B takes it away. The change is one brightness level of 255, the smallest a video can hold, and it fades in and out inside the segment.
2. **A personal mix.** `streams.personal` picks A or B per segment from the viewer's account id and the video's secret `mark_key` (`watermark.variants`). Nothing is stored per viewer.
3. **Tracing.** `python -m edurima.trace` compares a leaked copy with the original upload, reads the sequence and scores every account. The steps are in the [runbook](../../../../../../docs/runbooks/leaked-recording.md).

The sequences are long and random, so many segments may be unreadable and the right account still stands out. The tool names an account only when chance alone would do so less than once in 10,000.

Cost: about twice the encoding time and storage of the stream. Limits: it needs the original upload, a few minutes of copy, and a video that went through this pipeline. Recordings of live lectures (#163) are single MP4 files and carry no mark until they become lessons (#30). Two people who mix their copies weaken the mark, but each of them still scores.

## Playback (#14)
`streams.py` serves a finished video to callers that already checked access (`learning` for students, `router.py` for the admin preview):

| File | Content |
| --- | --- |
| `master.m3u8` | The qualities |
| `720p.m3u8` | The stored playlist with every segment address signed for `MEDIA_URL_TTL_SECONDS`, the key's path, and `#EXT-X-EDURIMA-RENEW:<seconds>`, which tells our player when to ask again |
| `key` | The 16-byte AES key |

All answers are `private, no-store`. The web player (`apps/web/src/components/learning/stream-player.tsx`) takes each segment's address from a playlist that is still fresh, so a video paused overnight continues.

## How to test
`uv run pytest tests/modules/test_watermark.py`.

`uv run pytest tests/modules/test_videos.py` (the transcoding tests need ffmpeg and are skipped without it).

`uv run pytest tests/modules/test_recordings.py`. The tests use `MemoryStorage`, plus an offline check of the S3 signatures. Set `S3_TEST_ENDPOINT=http://localhost:9000` with MinIO running (`docker compose up minio minio-init`) to also run the real upload and download round trip.
