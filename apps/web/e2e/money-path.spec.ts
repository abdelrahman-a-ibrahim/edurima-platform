/**
 * The money path, end to end in a real browser (#123):
 * sign up, confirm the email, order a seat and cancel it, book it again paying by
 * InstaPay with a screenshot (#152), have an admin open it and confirm the
 * transfer, then see the lecture with an enabled Join button.
 *
 * The admin side also covers the forced two-step sign-in setup (#149).
 * Paymob is not tested yet: its sandbox account is still being set up (#18).
 */
import { expect, test, type Browser, type Page } from "@playwright/test";

import { env, linkFromEmail, strongPassword, totp } from "./helpers";

// One student per run, so reruns never collide.
const student = {
  name: "E2E Student",
  email: `e2e-student-${Date.now()}@example.com`,
  password: strongPassword(),
};

// A real 1x1 PNG: the API checks the file's first bytes, not only its name.
const screenshot = {
  name: "transfer.png",
  mimeType: "image/png",
  buffer: Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
    "base64",
  ),
};

/** Fill and send the login form (English). */
async function logIn(page: Page, email: string, password: string) {
  await page.goto("/en/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
}

/** Open the seeded course from the catalogue. */
async function openCourse(page: Page) {
  // Like a visitor: the seeded course has one open group.
  await page.goto("/en/courses");
  await page
    .getByRole("link", { name: new RegExp(env.courseTitle) })
    .first()
    .click();
  await page.waitForURL(/\/en\/courses\/live\//);
}

/** From the course page to a new InstaPay order. */
async function order(page: Page) {
  await page.getByRole("link", { name: "Book your seat" }).click();
  await page.getByLabel("InstaPay").check();
  // The consent checkbox's label contains links, so find it by its role.
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Continue to payment" }).click();
}

/** Log the admin in through the two-step setup and confirm the order by its number. */
async function confirmAsAdmin(browser: Browser, orderNumber: string) {
  // A separate browser context: the admin's cookies never mix with the student's.
  const context = await browser.newContext();
  const page = await context.newPage();
  await logIn(page, env.adminEmail, env.adminPassword);

  // The seed turned two-step sign-in off, so the admin must set it up now.
  await expect(page.getByRole("heading", { name: /two-step sign-in/i })).toBeVisible();
  const secret = (await page.locator("code").innerText()).trim();
  await page.getByLabel("Code").fill(totp(secret));
  await page.getByRole("button", { name: "Turn on two-step sign-in" }).click();
  await expect(page.getByRole("heading", { name: "Save your recovery codes" })).toBeVisible();
  await expect(page.locator("ul li")).toHaveCount(10);
  await page.getByRole("button", { name: "I saved them, continue" }).click();
  // An admin starts on the admin page (#482).
  await page.waitForURL(/\/en\/admin/);

  // Find the order in the InstaPay queue and mark it paid.
  await page.goto(`/en/admin/orders?order_number=${orderNumber}`);
  await expect(page.getByText(`#${orderNumber}`)).toBeVisible();

  // The scanned screenshot opens in a new tab, straight from private storage.
  const popup = page.waitForEvent("popup");
  await page.getByRole("button", { name: "Open screenshot" }).click();
  const image = await popup;
  await image.waitForURL(/payment-proofs/);
  await expect(image.locator("img")).toBeVisible();
  await image.close();

  await page.getByRole("button", { name: "Confirm payment" }).click();
  await page.getByRole("button", { name: "Yes, mark as paid" }).click();
  await expect(page.getByText(/Confirmed\. The student is enrolled/)).toBeVisible();
  await context.close();
}

test("a new student books a seat with InstaPay and can join the lecture", async ({
  page,
  browser,
  request,
}) => {
  expect(env.adminPassword, "set E2E_ADMIN_PASSWORD").not.toBe("");

  await test.step("sign up", async () => {
    await page.goto("/en/signup");
    await page.getByLabel("Full name").fill(student.name);
    await page.getByLabel("Email").fill(student.email);
    await page.getByLabel("Password").fill(student.password);
    await page.getByLabel("English").check();
    await page.getByLabel(/or older/).check();
    await page.getByLabel(/I agree to the/).check();
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByText("Check your email")).toBeVisible();
  });

  await test.step("confirm the email from the link in the inbox", async () => {
    const link = await linkFromEmail(request, student.email, "/verify-email");
    // The link points at WEB_BASE_URL; open the same path on the tested site.
    const url = new URL(link);
    await page.goto(url.pathname + url.search);
    await expect(page.getByText("Email confirmed")).toBeVisible();
  });

  await test.step("log in", async () => {
    await logIn(page, student.email, student.password);
    await page.waitForURL(/\/en\/dashboard/);
  });

  let orderNumber = "";
  await test.step("change your mind: cancel the unpaid order", async () => {
    await openCourse(page);
    await order(page);
    await page.waitForURL(/\/en\/orders\//);
    page.once("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: "Cancel this order" }).click();
    // Back on the course page; the only seat is on sale again once the short
    // catalog cache has passed.
    await page.waitForURL(/\/en\/courses\/live\//);
    await expect(async () => {
      await page.reload();
      await expect(page.getByRole("link", { name: "Book your seat" })).toBeVisible({
        timeout: 2_000,
      });
    }).toPass({ timeout: 60_000 });
  });

  await test.step("book a seat and pay by InstaPay", async () => {
    await order(page);

    // The order page shows the transfer instructions and asks for the reference.
    await page.waitForURL(/\/en\/orders\//);
    const orderId = page.url().split("/orders/")[1].split(/[?#]/)[0];
    orderNumber = orderId.replaceAll("-", "").slice(-8).toUpperCase();
    await page.getByLabel("Transaction reference").fill(`E2E-${Date.now()}`);
    await page.getByRole("button", { name: "Send reference" }).click();
    await expect(page.getByText("Got it, we're checking your transfer")).toBeVisible();
  });

  await test.step("send a screenshot of the transfer; it passes the scan", async () => {
    await page.getByLabel("Choose a screenshot").setInputFiles(screenshot);
    // Wait for the upload itself: a reload now would cancel it.
    await expect(page.getByText(/We're checking the file|Screenshot received/)).toBeVisible();
    // The worker scans in the background: reload until the result shows.
    await expect(async () => {
      await page.reload();
      await expect(page.getByText("Screenshot received")).toBeVisible({ timeout: 2_000 });
    }).toPass({ timeout: 45_000 });
  });

  await test.step("an admin confirms the transfer", async () => {
    await confirmAsAdmin(browser, orderNumber);
  });

  await test.step("the student sees the lecture with an enabled Join button", async () => {
    await page.goto("/en/dashboard");
    await expect(page.getByRole("link", { name: "Join now" }).first()).toBeVisible();
  });
});
