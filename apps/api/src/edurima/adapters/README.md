# `adapters`: provider SDKs

## Purpose
The only place where a vendor SDK may be imported. Each adapter implements a port defined in `edurima.core` or a module, so a provider can be replaced (for example Cloudflare R2 by AWS S3) without touching business code. See `docs/architecture/scalability.md`.

## Features
| File | Port | Provider |
| --- | --- | --- |
| `clamav.py` | `core.antivirus.VirusScanner` | ClamAV over TCP (`INSTREAM`), no SDK needed (#152) |
| `google.py` | `core.identity.IdentityProvider` | Google sign-in over plain HTTP; verifies the ID token with PyJWT (#82) |
| `paymob.py` | `modules.billing.ports.PaymentProvider` | Paymob Intention API over plain HTTP, no SDK (#101); webhook signature and translation (#102), inquiry (#103) |
| `s3.py` | `core.storage.ObjectStorage` | Any S3-compatible store through boto3: MinIO locally, Cloudflare R2 in production, AWS S3 later (#163) |

`S3Storage` signs URLs with SigV4 and path-style addressing. It uses two clients: one for the API's own calls (`S3_ENDPOINT_URL`) and one that signs browser URLs against `S3_PUBLIC_ENDPOINT_URL` when set. Timeouts are short (3 s connect, 10 s read) with adaptive retries (3 attempts). Blocking calls (`head`, `delete`) run in a worker thread so they never block the event loop. Presigning is local and makes no network call.

## Public interface
Nothing imports adapters directly except `core.storage.create_storage()`, which loads `S3Storage` lazily when `STORAGE_BACKEND=s3`.

## Connections
- Depends on: `boto3`, `edurima.core.config`.
- Used by: `edurima.core.storage`.

## Data
None. The adapter stores no state.

## Configuration
The `S3_*` variables in `core/README.md`.

## How to test
`uv run pytest tests/modules/test_recordings.py -k s3`: offline signature checks always run; the MinIO round trip runs when `S3_TEST_ENDPOINT` is set.
