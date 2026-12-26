/** "Your instructor" on the page of a group (#466). Nobody published: no section. */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { InstructorCard } from "@/lib/instructors";

import { Portrait } from "./portrait";

export function GroupInstructors({
  instructors,
  locale,
  t,
}: {
  instructors: InstructorCard[];
  locale: Locale;
  t: Dictionary["instructors"];
}) {
  if (instructors.length === 0) return null;
  const ar = locale === "ar";
  return (
    <section>
      <h2 className="font-display text-2xl font-bold">
        {instructors.length === 1 ? t.yours : t.yoursMany}
      </h2>
      <ul className="mt-5 flex flex-col gap-3">
        {instructors.map((x) => {
          const name = ar ? x.name_ar : x.name_en;
          return (
            <li key={x.slug}>
              <Link
                href={`/${locale}/instructors/${x.slug}`}
                className="border-stroke bg-surface hover:border-ink flex items-center gap-4 rounded-2xl border-2 p-4"
              >
                <Portrait url={x.photo_url} name={name} className="size-20 text-3xl" />
                <span className="flex min-w-0 flex-col gap-1">
                  <span className="font-display text-lg font-bold">{name}</span>
                  <span className="text-ink-muted">{ar ? x.headline_ar : x.headline_en}</span>
                  <span className="text-accent text-sm font-semibold">{t.more}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
