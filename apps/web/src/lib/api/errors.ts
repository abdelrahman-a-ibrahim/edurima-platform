/**
 * Turn API problem+json errors into user-facing messages in the current language.
 * The API sends a stable `code` (e.g. "sold_out"); the dictionary translates it.
 */
import type { Dictionary } from "@/i18n/get-dictionary";

/** Shape of the API's RFC 7807 error responses (fields we use). */
export type Problem = {
  code?: string;
  detail?: string;
  reason?: string;
  request_id?: string;
  /** The other order, with `unpaid_order`. */
  order_id?: string;
  errors?: { field: string; message: string }[];
};

/**
 * Localised message for a problem; falls back to a generic message.
 * A more precise `<code>_<reason>` entry wins when the dictionary has one
 * (e.g. "weak_password_breached"), so the server's English `detail` is never shown.
 */
export function errorMessage(t: Pick<Dictionary, "errors">, problem: Problem | undefined): string {
  const errors = t.errors as Record<string, string>;
  const code = problem?.code;
  if (!code) return t.errors.generic;
  const precise = problem.reason ? errors[`${code}_${problem.reason}`] : undefined;
  return precise || errors[code] || t.errors.generic;
}
