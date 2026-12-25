/**
 * What the students said about one lecture, for its instructor (#437): the average
 * and the comments, never a name, and nothing before three answers.
 */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";
import { formatNumber, interpolate } from "@/lib/format";

export function LectureFeedback({
  feedback,
  locale,
  f,
}: {
  feedback: components["schemas"]["LectureFeedbackOut"];
  locale: Locale;
  f: Dictionary["feedback"];
}) {
  const n = (value: number) => formatNumber(value, locale);
  if (feedback.average === null) {
    return (
      <p className="text-ink-muted mt-3 text-sm">
        {interpolate(f.tooFew, { n: n(feedback.answers), needed: n(feedback.needed) })}
      </p>
    );
  }
  return (
    <div className="mt-3 text-sm">
      <p>
        <span className="font-semibold">{interpolate(f.average, { n: n(feedback.average) })}</span>{" "}
        <span className="text-ink-muted">
          · {interpolate(f.answers, { n: n(feedback.answers) })}
        </span>
      </p>
      {feedback.comments.length > 0 && (
        <details className="mt-2">
          <summary className="text-accent cursor-pointer font-semibold">
            {interpolate(f.comments, { n: n(feedback.comments.length) })}
          </summary>
          <ul className="mt-2 flex flex-col gap-2">
            {feedback.comments.map((text, i) => (
              <li
                key={i}
                dir="auto"
                className="bg-surface-2 rounded-xl px-3 py-2 [overflow-wrap:anywhere] whitespace-pre-line"
              >
                {text}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
