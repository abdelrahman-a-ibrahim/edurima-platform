/** The links a student types with their homework (#456): one on each line. */

/** What the API accepts at most. */
export const MAX_LINKS = 5;

/**
 * Split the text into links; `https://` is added where people leave it out.
 * Null when one of them can't be an address, or there are too many.
 */
export function readLinks(text: string): string[] | null {
  const links = text
    .split(/\s+/)
    .filter(Boolean)
    .map((x) => (/^[a-z][a-z0-9+.-]*:/i.test(x) ? x : `https://${x}`));
  const fine = links.every((x) => {
    if (!/^https?:\/\//.test(x) || !URL.canParse(x)) return false;
    return new URL(x).hostname.includes(".");
  });
  return fine && links.length <= MAX_LINKS ? links : null;
}
