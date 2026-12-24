/** Links and errors of "Continue with Google" (#82). */

/** Reasons the API may put in `?google=`; each has a text in `errors`. */
const PROBLEMS = [
  "google_cancelled",
  "google_expired",
  "google_failed",
  "google_email",
  "google_link",
  "google_staff",
  "account_disabled",
  "device_limit",
] as const;

export type GoogleProblem = (typeof PROBLEMS)[number];

/** The known reason in the URL; anything unknown is a general failure. */
export function googleProblem(value: string | string[] | undefined): GoogleProblem | null {
  if (typeof value !== "string" || !value) return null;
  return PROBLEMS.find((p) => p === value) ?? "google_failed";
}

/** API address that sends the browser to Google. */
export function googleStartUrl(
  apiUrl: string,
  { locale, next, signOutOldest }: { locale: string; next: string; signOutOldest: boolean },
): string {
  const query = new URLSearchParams({ locale });
  if (next) query.set("next", next);
  if (signOutOldest) query.set("sign_out_oldest", "true");
  return `${apiUrl}/auth/google/start?${query}`;
}
