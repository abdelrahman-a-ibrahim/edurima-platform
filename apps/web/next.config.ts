import type { NextConfig } from "next";

/**
 * Next.js configuration for the Edurima web app.
 * `output: "standalone"` produces a minimal server bundle for the Docker image.
 */
const nextConfig: NextConfig = {
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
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
