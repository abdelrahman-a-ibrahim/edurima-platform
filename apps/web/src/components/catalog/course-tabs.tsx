/**
 * Tabs for the three course types (live, recorded, workshops). Each tab is a
 * real link (/courses, /courses/recorded, /courses/workshops), so pages are
 * static, shareable and work without JavaScript. Unlaunched types show a
 * "coming soon" badge but stay clickable (they open the under-construction view).
 */
import Link from "next/link";

import { features } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

export type CourseTab = "liveCourses" | "recordedCourses" | "workshops";

const TABS: { key: CourseTab; path: string }[] = [
  { key: "liveCourses", path: "/courses" },
  { key: "recordedCourses", path: "/courses/recorded" },
  { key: "workshops", path: "/courses/workshops" },
];

export function CourseTabs({
  locale,
  t,
  active,
}: {
  locale: Locale;
  t: Dictionary;
  active: CourseTab;
}) {
  return (
    <nav aria-label={t.courses.tabsLabel} className="flex flex-wrap gap-2">
      {TABS.map(({ key, path }) => {
        const selected = key === active;
        return (
          <Link
            key={key}
            href={`/${locale}${path}`}
            aria-current={selected ? "page" : undefined}
            className={cn(
              "inline-flex items-center gap-2 rounded-xl border-2 px-4 py-2 text-sm font-semibold transition",
              selected
                ? "border-ink bg-ink text-page shadow-[var(--shadow-chunky-sm)]"
                : "border-stroke bg-surface hover:border-ink",
            )}
          >
            {t.products[key].name}
            {features[key] === "soon" && (
              <span className="bg-sun rounded-full px-1.5 text-[10px] font-bold text-[#00132f]">
                {t.products.soon}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
