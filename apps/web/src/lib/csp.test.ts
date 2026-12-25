/** The Content-Security-Policy and static security headers (#120). */
import { describe, expect, it } from "vitest";

import { buildCsp, permissionsPolicy, staticSecurityHeaders } from "./csp";

const base = {
  nonce: "abc123",
  apiOrigin: "https://api.edurima.com/v1",
  jitsiDomain: "meet.edurima.com",
  storageOrigin: "https://acct.r2.cloudflarestorage.com/",
  isDev: false,
};

/** Parse "a b; c d" into { a: "b", c: "d" }. */
function directives(csp: string): Record<string, string> {
  return Object.fromEntries(
    csp.split("; ").map((d) => {
      const [name, ...rest] = d.split(" ");
      return [name, rest.join(" ")];
    }),
  );
}

describe("buildCsp", () => {
  it("allows only nonce-stamped scripts in production", () => {
    const d = directives(buildCsp(base));
    expect(d["script-src"]).toBe("'self' 'nonce-abc123' 'strict-dynamic'");
    expect(d["script-src"]).not.toContain("unsafe-inline");
    expect(d["script-src"]).not.toContain("unsafe-eval");
  });

  it("blocks framing, plugins and base/form hijacking", () => {
    const d = directives(buildCsp(base));
    expect(d["frame-ancestors"]).toBe("'none'");
    expect(d["object-src"]).toBe("'none'");
    expect(d["base-uri"]).toBe("'self'");
    expect(d["form-action"]).toBe("'self'");
    expect(d).toHaveProperty("upgrade-insecure-requests");
  });

  it("lets the browser reach only the API origin, Jitsi and storage", () => {
    const d = directives(buildCsp(base));
    // The path is dropped: CSP sources are origins.
    expect(d["connect-src"]).toBe(
      "'self' https://api.edurima.com https://meet.edurima.com wss://meet.edurima.com https://acct.r2.cloudflarestorage.com",
    );
    // Recordings stream from storage, nowhere else.
    expect(d["media-src"]).toBe("'self' blob: https://acct.r2.cloudflarestorage.com");
    expect(d["img-src"]).toBe("'self' data: blob: https://acct.r2.cloudflarestorage.com");
    expect(d["frame-src"]).toBe("https://meet.edurima.com https://api.edurima.com");
  });

  it("relaxes only what development needs", () => {
    const d = directives(buildCsp({ ...base, isDev: true }));
    expect(d["script-src"]).toContain("'unsafe-eval'");
    expect(d["connect-src"]).toContain("ws:");
    expect(d).not.toHaveProperty("upgrade-insecure-requests");
  });
});

describe("staticSecurityHeaders", () => {
  it("sends HSTS only in production", () => {
    const names = (prod: boolean) => staticSecurityHeaders(prod).map((h) => h.key);
    expect(names(true)).toContain("Strict-Transport-Security");
    expect(names(false)).not.toContain("Strict-Transport-Security");
    expect(names(true)).not.toContain("Permissions-Policy");
    expect(names(false)).toEqual(
      expect.arrayContaining(["X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"]),
    );
  });

  it("delegates camera and microphone only to the Jitsi room", () => {
    const policy = permissionsPolicy("meet.edurima.com");
    expect(policy).toContain('camera=(self "https://meet.edurima.com")');
    expect(policy).toContain("geolocation=()");
  });
});
