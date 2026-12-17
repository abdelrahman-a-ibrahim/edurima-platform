import type { NextConfig } from "next";

import { staticSecurityHeaders } from "./src/lib/csp";

/**
 * Next.js configuration for the Edurima web app.
 * `output: "standalone"` produces a minimal server bundle for the Docker image.
 * Static security headers go on every response here; the per-request CSP with
 * its nonce is set in `src/proxy.ts` (#120).
 */
const nextConfig: NextConfig = {
  output: "standalone",
  // No Cache Components / partial prerendering: a strict nonce-based CSP needs
  // every page rendered per request, and prerendered shells can't carry a
  // nonce (#120). API data was never cached by Next anyway.
  // No "X-Powered-By: Next.js": don't advertise the stack.
  poweredByHeader: false,
  // Security headers on every route, pages and static files alike.
  async headers() {
    return [
      {
        source: "/:path*",
        headers: staticSecurityHeaders(
          process.env.JITSI_DOMAIN ?? "meet.edurima.com",
          process.env.NODE_ENV === "production",
        ),
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
