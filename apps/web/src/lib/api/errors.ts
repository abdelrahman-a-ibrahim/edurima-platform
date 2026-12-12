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
  errors?: { field: string; message: string }[];
};

/** Localised message for a problem; falls back to a generic message. */
export function errorMessage(t: Pick<Dictionary, "errors">, problem: Problem | undefined): string {
  const code = problem?.code as keyof Dictionary["errors"] | undefined;
  return (code && t.errors[code]) || t.errors.generic;
}
