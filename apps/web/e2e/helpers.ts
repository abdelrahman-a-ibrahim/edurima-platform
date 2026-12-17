/**
 * Helpers for the end-to-end tests: settings from the environment, reading
 * emails from Mailpit and computing authenticator codes (TOTP).
 */
import { createHmac } from "node:crypto";

import { expect, type APIRequestContext } from "@playwright/test";

/** Settings shared by the specs, with local defaults. */
export const env = {
  mailpit: process.env.E2E_MAILPIT_URL ?? "http://localhost:8025",
  adminEmail: process.env.E2E_ADMIN_EMAIL ?? "e2e-admin@example.com",
  adminPassword: process.env.E2E_ADMIN_PASSWORD ?? "",
  courseTitle: "E2E live course",
};

/** A password strong enough for sign-up rules and unique to this run. */
export function strongPassword(): string {
  return `E2e-Run-${Date.now()}-Pass!`;
}

/**
 * Wait for the newest email to `to` and return the first link in it that
 * contains `pathPart` (for example "/verify-email").
 */
export async function linkFromEmail(
  request: APIRequestContext,
  to: string,
  pathPart: string,
): Promise<string> {
  let link: string | undefined;
  // The worker sends emails in the background, so poll Mailpit for a while.
  await expect
    .poll(
      async () => {
        const search = await request.get(`${env.mailpit}/api/v1/search`, {
          params: { query: `to:"${to}"`, limit: "1" },
        });
        const { messages } = (await search.json()) as { messages: { ID: string }[] };
        if (!messages.length) return undefined;
        const message = await request.get(`${env.mailpit}/api/v1/message/${messages[0].ID}`);
        const { HTML, Text } = (await message.json()) as { HTML: string; Text: string };
        // Links are in the HTML (href) and the plain text; take the first that matches.
        const urls = `${HTML} ${Text}`.match(/https?:\/\/[^\s"'<>]+/g) ?? [];
        link = urls.find((u) => u.includes(pathPart))?.replaceAll("&amp;", "&");
        return link;
      },
      { timeout: 60_000, intervals: [1_000] },
    )
    .toBeTruthy();
  return link!;
}

/** Decode an RFC 4648 base32 string (the authenticator secret) to bytes. */
function base32(secret: string): Buffer {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const char of secret.replace(/=+$/, "").toUpperCase()) {
    bits += alphabet.indexOf(char).toString(2).padStart(5, "0");
  }
  const bytes = bits.match(/.{8}/g) ?? [];
  return Buffer.from(bytes.map((b) => parseInt(b, 2)));
}

/**
 * The 6-digit code an authenticator app shows for `secret` (RFC 6238: SHA-1,
 * 30-second steps), `offsetSeconds` from now.
 */
export function totp(secret: string, offsetSeconds = 0): string {
  // Counter: number of 30-second steps since 1970, as an 8-byte big-endian integer.
  const step = Math.floor((Date.now() / 1000 + offsetSeconds) / 30);
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  // HOTP dynamic truncation (RFC 4226 section 5.3).
  const hmac = createHmac("sha1", base32(secret)).update(counter).digest();
  const offset = hmac[hmac.length - 1] & 0xf;
  const value = (hmac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  return value.toString().padStart(6, "0");
}
