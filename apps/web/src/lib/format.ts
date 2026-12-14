/** Replace `{name}` placeholders in a translated string, e.g. "Sent to {email}". */
export function interpolate(template: string, values: Record<string, string>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => values[key] ?? match);
}

/**
 * Return `next` if it is a safe in-app path for this locale, else `fallback`.
 * Prevents open redirects like ?next=https://evil.example.
 */
export function safeNext(
  next: string | null | undefined,
  locale: string,
  fallback: string,
): string {
  return next && next.startsWith(`/${locale}/`) && !next.startsWith("//") ? next : fallback;
}
