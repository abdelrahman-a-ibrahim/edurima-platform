/**
 * Launch-day load test (#124): many visitors browsing the catalog and a cohort
 * page at once, as after the pre-sale announcement.
 *
 * Scenarios (they run in parallel, each with its own arrival rate):
 *   - api_catalog: GET /catalog/cohorts (the catalog list, cached 30 s).
 *   - api_cohort:  GET /catalog/cohorts/{slug} (one cohort page).
 *   - web_pages:   the server-rendered pages /{lang}/courses and
 *                  /{lang}/courses/live/{slug} (only when WEB_URL is set).
 *
 * Pass criteria (thresholds): p95 under 300 ms and under 1% failed requests,
 * per scenario. k6 exits non-zero when a threshold fails.
 *
 * Checkout is not load-tested from one machine: its per-user (10/h) and
 * per-IP login (20/min) limits would measure the rate limiter, not checkout.
 * Seat reservation under concurrency is covered by the API tests.
 *
 * Run (see README.md): API_URL=... COHORT_SLUG=... [WEB_URL=...] k6 run launch-day.js
 */
import http from "k6/http";
import { check, sleep } from "k6";

// Targets come from the environment so one script serves local and staging.
const API_URL = (__ENV.API_URL || "http://localhost:8000").replace(/\/$/, "");
const WEB_URL = (__ENV.WEB_URL || "").replace(/\/$/, "");
const COHORT_SLUG = __ENV.COHORT_SLUG || "";
// Peak requests per second for the busiest scenario; others scale from it.
const PEAK_RPS = Number(__ENV.PEAK_RPS || 50);
// Length of the steady peak, e.g. "3m".
const HOLD = __ENV.HOLD || "3m";

if (!COHORT_SLUG) {
  throw new Error("Set COHORT_SLUG to a listed cohort (open, full or running).");
}

// Ramp up for a minute, hold the peak, then ramp down: a social-media spike.
function spike(peak) {
  return {
    executor: "ramping-arrival-rate",
    startRate: 1,
    timeUnit: "1s",
    preAllocatedVUs: Math.max(10, peak * 2),
    maxVUs: Math.max(50, peak * 6),
    stages: [
      { target: peak, duration: "1m" },
      { target: peak, duration: HOLD },
      { target: 0, duration: "30s" },
    ],
  };
}

// The catalog list is the busiest page; a cohort page gets about half of it.
const scenarios = {
  api_catalog: { ...spike(PEAK_RPS), exec: "catalog" },
  api_cohort: { ...spike(Math.ceil(PEAK_RPS / 2)), exec: "cohort" },
};
// Server-rendered pages cost more; test them only when a web URL is given.
if (WEB_URL) {
  scenarios.web_pages = { ...spike(Math.ceil(PEAK_RPS / 5)), exec: "pages" };
}

// One p95 and error-rate threshold per scenario, so a slow page can't hide
// behind a fast one.
const thresholds = {};
for (const name of Object.keys(scenarios)) {
  thresholds[`http_req_duration{scenario:${name}}`] = ["p(95)<300"];
  thresholds[`http_req_failed{scenario:${name}}`] = ["rate<0.01"];
}

export const options = {
  scenarios,
  thresholds,
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
};

// Visitors read in both languages; half the traffic each.
function lang() {
  return Math.random() < 0.5 ? "en" : "ar";
}

/** The catalog list, as the courses page asks for it. */
export function catalog() {
  const res = http.get(`${API_URL}/catalog/cohorts`, { tags: { name: "catalog" } });
  check(res, { "catalog 200": (r) => r.status === 200 });
  sleep(Math.random());
}

/** One cohort page's data. */
export function cohort() {
  const res = http.get(`${API_URL}/catalog/cohorts/${COHORT_SLUG}`, { tags: { name: "cohort" } });
  check(res, { "cohort 200": (r) => r.status === 200 });
  sleep(Math.random());
}

/** The two public pages a buyer opens before checkout. */
export function pages() {
  const l = lang();
  const list = http.get(`${WEB_URL}/${l}/courses`, { tags: { name: "web courses" } });
  check(list, { "courses page 200": (r) => r.status === 200 });
  const page = http.get(`${WEB_URL}/${l}/courses/live/${COHORT_SLUG}`, {
    tags: { name: "web cohort" },
  });
  check(page, { "cohort page 200": (r) => r.status === 200 });
  sleep(Math.random());
}
