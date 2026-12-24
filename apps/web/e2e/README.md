# End-to-end tests (`apps/web/e2e`)

## Purpose

Prove in a real browser that the money path works from start to finish (#123), so a change in any app can't silently break buying a seat.

## What is tested

`money-path.spec.ts`, one test in steps:

1. A new student signs up (English).
2. The confirmation email arrives in Mailpit; the test opens its link.
3. The student logs in, opens the seeded course from the catalogue and books a seat paying by **InstaPay**, then sends a transfer reference and a screenshot, which passes the scan (#152).
4. An admin logs in, is made to set up two-step sign-in (#149: the test reads the key from the page and computes the code), finds the order by its number, opens the screenshot and confirms the payment.
5. The student's dashboard shows the lecture with an enabled **Join now** button.

Not yet covered: Paymob card payments (sandbox account pending, #18), reminders and the live room itself (Jitsi).

## Files

| File                            | Contents                                                                                                                     |
| ------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `money-path.spec.ts`            | The test above                                                                                                               |
| `helpers.ts`                    | Settings from the environment, reading links from Mailpit, TOTP codes (RFC 6238)                                             |
| `../playwright.config.ts`       | One worker, 2-minute timeout, traces and screenshots kept on failure, one retry in CI                                        |
| `../../api/scripts/e2e_seed.py` | Data the test needs: admin (with MFA off), published course `e2e-live-course`, a fresh open cohort with a lecture in 2 hours |

## Configuration

| Variable             | Default                 | Meaning                                                              |
| -------------------- | ----------------------- | -------------------------------------------------------------------- |
| `E2E_BASE_URL`       | `http://localhost:3000` | Web app under test                                                   |
| `E2E_MAILPIT_URL`    | `http://localhost:8025` | Mailpit API                                                          |
| `E2E_ADMIN_EMAIL`    | `e2e-admin@example.com` | Seeded admin (same value for the seed)                               |
| `E2E_ADMIN_PASSWORD` | none (required)         | Its password (`SEED_ADMIN_PASSWORD` for the seed)                    |
| `E2E_CHANNEL`        | unset                   | `chrome` to use the installed Chrome instead of a downloaded browser |

The API must run with `JOIN_OPENS_MINUTES_BEFORE=180` so joining is open two hours before the seeded lecture; booking itself closes one hour before.

## How to run locally

With PostgreSQL, Mailpit and MinIO up (`make dev` or docker compose), from `apps/api`:

```sh
export E2E_ADMIN_EMAIL=e2e-admin@example.com SEED_ADMIN_PASSWORD='<any strong password>'
uv run python scripts/e2e_seed.py                       # run again before every test run
JOIN_OPENS_MINUTES_BEFORE=180 uv run uvicorn edurima.main:app --port 8000
uv run python -m edurima.worker                         # sends the emails
```

Then the web app on port 3000 (`pnpm dev`), and from `apps/web`:

```sh
E2E_CHANNEL=chrome E2E_ADMIN_PASSWORD="$SEED_ADMIN_PASSWORD" pnpm test:e2e
```

The login rate limit (5 a minute per email) can block quick reruns: wait a minute.

## In CI

`.github/workflows/e2e.yml` starts PostgreSQL and Mailpit as services and MinIO as a container, migrates and seeds, starts the API, the worker and the production web build, then runs the test. On failure the Playwright report (with traces) and the server logs are uploaded as the `e2e-report` artifact. Staging runs can reuse the spec by pointing `E2E_BASE_URL` and `E2E_MAILPIT_URL` at staging once it exists.
