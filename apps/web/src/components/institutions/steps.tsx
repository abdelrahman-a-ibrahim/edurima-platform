/** From the first message to the lessons, the same for every organisation (#380); also the way to teach (#476). */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatNumber } from "@/lib/format";

export function Steps({
  locale,
  t,
}: {
  locale: Locale;
  t: Pick<Dictionary["institutions"], "stepsTitle" | "steps">;
}) {
  return (
    <section className="border-stroke bg-surface-2/60 border-y">
      <div className="mx-auto w-full max-w-6xl px-4 py-14">
        <h2 className="font-display text-3xl font-extrabold">{t.stepsTitle}</h2>
        <ol className="mt-6 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {t.steps.map((step, i) => (
            <li key={step.title} className="border-ink border-t-4 pt-4">
              <span className="text-accent font-display text-3xl font-extrabold" aria-hidden="true">
                {formatNumber(i + 1, locale)}
              </span>
              <h3 className="font-display mt-1 text-lg font-bold">{step.title}</h3>
              <p className="text-ink-muted mt-1">{step.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
