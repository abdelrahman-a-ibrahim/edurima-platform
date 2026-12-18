# Load tests (#124)

## Purpose
Show that the platform survives the launch-day spike: many visitors opening the catalog and a cohort page at once after the pre-sale announcement.

## Features
`launch-day.js` (k6) runs these scenarios in parallel. Each one ramps up for 1 minute, holds its peak for `HOLD`, then ramps down for 30 seconds.

| Scenario | Requests | Peak rate |
| --- | --- | --- |
| `api_catalog` | `GET /catalog/cohorts` | `PEAK_RPS` |
| `api_cohort` | `GET /catalog/cohorts/{slug}` | `PEAK_RPS / 2` |
| `web_pages` (only with `WEB_URL`) | `/{en,ar}/courses` and `/{en,ar}/courses/live/{slug}` (server-rendered) | `PEAK_RPS / 5` |

**Pass criteria:** each scenario must have p95 below 300 ms and fewer than 1% failed requests. k6 exits non-zero when a threshold fails.

**Checkout is not in the test.** From one machine, its limits (10 checkouts per user per hour, 20 logins per IP per minute) would measure the rate limiter, not checkout. Seat reservation under concurrent buyers is covered by the API tests (`tests/modules/test_catalog_and_seats.py`, `test_waitlist.py`).

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `API_URL` | `http://localhost:8000` | API base URL |
| `COHORT_SLUG` | required | A listed cohort (open, full or running) |
| `WEB_URL` | unset | Web base URL; set it to also test the pages |
| `PEAK_RPS` | `50` | Peak arrivals per second for the catalog scenario |
| `HOLD` | `3m` | How long the peak lasts |

## How to run
With Docker. The image is pinned by digest.
```sh
docker run --rm -v "$PWD/tests/load:/load" \
  -e API_URL=https://staging-api.edurima.com -e WEB_URL=https://staging.edurima.com \
  -e COHORT_SLUG=<listed cohort slug> \
  grafana/k6@sha256:3d8e5c7f1d53ec59408c2ffbd9943602a0985ffcbd4a2430ec00f3ffca89796e \
  run /load/launch-day.js
```
To run it against a local API, use `API_URL=http://host.docker.internal:8000` and a cohort created by `apps/api/scripts/e2e_seed.py`.

Tell the team before you load-test staging, and run the test from outside the cluster so it goes through Cloudflare and Traefik like real users. Cloudflare may challenge a single source sending hundreds of requests per second; add a WAF skip rule for the load generator's IP during the test, then remove it.

## Results
| Date | Target | Load | Result |
| --- | --- | --- | --- |
| 2026-12-18 | Local API (2 uvicorn workers, MacBook, Postgres in Docker, memory cache), API only | 50 RPS catalog + 25 RPS cohort, held for 2 min (59 req/s on average, 12,433 requests) | **Pass.** p95 4.9 ms (catalog) and 5.2 ms (cohort); 0 failures |
| 2026-12-18 | Same | 300 + 150 RPS, held for 1 min (273 req/s on average, 47,308 requests) | **Pass.** p95 3.0 ms; 0.2% failures, all on the client side (the API logged only `200`). Docker Desktop's host networking dropped connections |

**Findings**
- Catalog and cohort responses are cached for 30 seconds in the shared store, so almost every request skips the database. The API is far from the limit at the expected launch load (tens of requests per second).
- The local runs don't include TLS, Cloudflare, Traefik or the server-rendered pages. Before launch, run the test against staging with `WEB_URL` set and add the result here (part of the cutover checklist, #126). The web pages are expected to be the slowest part.
- When the cache expires, the requests that arrive before it is rebuilt each run the database query once. At this size that is harmless; add a lock or early refresh if traffic grows by orders of magnitude.
