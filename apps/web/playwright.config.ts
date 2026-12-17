/**
 * Playwright configuration for the browser end-to-end tests (#123).
 *
 * The tests drive a running stack: the web app (E2E_BASE_URL), the API, the
 * worker (it sends the emails) and Mailpit (E2E_MAILPIT_URL), with the data
 * from `apps/api/scripts/e2e_seed.py`. CI starts all of these; see e2e/README.md
 * for running them locally.
 */
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  // One money path, in order: steps depend on each other.
  fullyParallel: false,
  workers: 1,
  // Retry once in CI to tell a flaky step from a real regression (the trace shows both).
  retries: process.env.CI ? 1 : 0,
  timeout: 120_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // Locally, E2E_CHANNEL=chrome uses the installed Chrome instead of a downloaded browser.
    channel: process.env.E2E_CHANNEL || undefined,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
