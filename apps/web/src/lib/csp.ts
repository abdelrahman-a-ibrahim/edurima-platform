/**
 * Content-Security-Policy and other security headers for the web app (#120).
 *
 * The CSP is built per request by the proxy with a fresh nonce: Next.js reads
 * the nonce from the request's CSP header and stamps it on its own scripts, so
 * only scripts we ship can run ('strict-dynamic' lets those scripts load more,
 * for example Jitsi's external_api.js). Nothing here touches the network.
 */

/** Inputs that differ between environments. */
export type CspOptions = {
  /** Per-request random nonce (base64). */
  nonce: string;
  /** Browser-facing API origin, e.g. https://api.edurima.com. */
  apiOrigin: string;
  /** Jitsi meeting host, e.g. meet.edurima.com (live sessions run in its iframe). */
  jitsiDomain: string;
  /** Private storage origin: recordings and images come from it, uploads go to it (#163, #360). */
  storageOrigin: string;
  /** Development mode: React needs eval for debugging, HMR needs websockets. */
  isDev: boolean;
};

/** Origin (scheme://host:port) of a URL, or the input unchanged if it isn't one. */
function originOf(url: string): string {
  try {
    return new URL(url).origin;
  } catch {
    return url;
  }
}

/** Build the Content-Security-Policy header value. */
export function buildCsp({
  nonce,
  apiOrigin,
  jitsiDomain,
  storageOrigin,
  isDev,
}: CspOptions): string {
  const api = originOf(apiOrigin);
  const jitsi = `https://${jitsiDomain}`;
  const storage = originOf(storageOrigin);

  // One directive per entry; joined with "; " at the end.
  const directives: string[] = [
    "default-src 'self'",
    // Only our nonce-stamped scripts, plus what they load themselves.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    // React style={...} attributes need inline styles; styles can't run code.
    "style-src 'self' 'unsafe-inline'",
    // Images of community posts come from private storage with signed URLs (#360).
    `img-src 'self' data: blob: ${storage}`,
    "font-src 'self'",
    // Browser calls go to the API; Jitsi talks to its own host; people upload
    // recordings and images to storage; dev adds HMR sockets.
    `connect-src 'self' ${api} ${jitsi} wss://${jitsiDomain} ${storage}${isDev ? " ws: http://localhost:*" : ""}`,
    // The live room is a Jitsi iframe, and games come from the API, which isolates
    // them (#406); nothing else may be framed, so a game can't lead anywhere else.
    `frame-src ${jitsi} ${api}`,
    // Recordings stream straight from private storage with signed URLs.
    `media-src 'self' blob: ${storage}`,
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    // Nobody may frame the site (clickjacking).
    "frame-ancestors 'none'",
  ];
  // Production only: upgrade any stray http:// subresource to https://.
  if (!isDev) directives.push("upgrade-insecure-requests");
  return directives.join("; ");
}

/**
 * Permissions-Policy of a page, by the section after the language in its path.
 *
 * Camera and microphone are for the lecture ("live"), where they also go to the
 * Jitsi frame, and for the device check (#467); every other page has neither. The
 * browser keeps the policy of the document it loaded, so links to these two pages
 * must be plain `<a>` links: a client-side navigation would stay without them.
 *
 * Set by the proxy, not in next.config: next.config headers are fixed at build
 * time, and the Jitsi host differs per environment (#58). It only matters for
 * documents, so assets don't need it.
 */
export function permissionsPolicy(jitsiDomain: string, section: string): string {
  const jitsi = `"https://${jitsiDomain}"`;
  const lecture = `(self ${jitsi})`;
  const devices = section === "live" ? lecture : section === "device-check" ? "(self)" : "()";
  return [
    `camera=${devices}`,
    `microphone=${devices}`,
    `display-capture=${section === "live" ? lecture : "()"}`,
    `fullscreen=${lecture}`,
    "geolocation=()",
    "payment=()",
    "usb=()",
    "browsing-topics=()",
  ].join(", ");
}

/**
 * Static security headers for every response (pages and assets). Nothing
 * here may depend on the environment: next.config bakes them in at build.
 *
 * HSTS is sent only in production: browsers ignore it over plain http, and
 * sending it from localhost would pin developers' machines to https.
 */
export function staticSecurityHeaders(isProd: boolean): { key: string; value: string }[] {
  const headers = [
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  ];
  if (isProd) {
    headers.push({
      key: "Strict-Transport-Security",
      value: "max-age=63072000; includeSubDomains; preload",
    });
  }
  return headers;
}
