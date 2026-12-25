/**
 * Structured data for search engines, as a script element that is only read,
 * never run: the Content-Security-Policy doesn't apply to it (#443).
 */
import { type Schema, toScriptJson } from "@/lib/structured-data";

export function JsonLd({ data }: { data: Schema }) {
  return (
    <script
      type="application/ld+json"
      // `toScriptJson` escapes everything that could close the element.
      dangerouslySetInnerHTML={{ __html: toScriptJson(data) }}
    />
  );
}
