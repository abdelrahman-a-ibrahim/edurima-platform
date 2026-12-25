/** Switch between the age pages, the secondary school track (#371) and the games (#406). */
import Link from "next/link";

import { AGE_GROUPS, SECONDARY } from "@/config/nextgen";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

import { agesText } from "./ages";

export function GroupTabs({
  active,
  locale,
  t,
}: {
  active: string;
  locale: Locale;
  t: Pick<Dictionary, "nextgen" | "games">;
}) {
  const tabs = [
    ...AGE_GROUPS.map((g) => ({
      slug: g.slug as string,
      label: agesText(g.min, g.max, locale, t),
    })),
    { slug: SECONDARY as string, label: t.nextgen.secondaryName },
    { slug: "games", label: t.games.title },
  ];
  return (
    <nav aria-label={t.nextgen.chooseTitle} className="flex flex-wrap gap-2">
      {tabs.map((tab) => (
        <Link
          key={tab.slug}
          href={`/${locale}/nextgen/${tab.slug}`}
          aria-current={tab.slug === active ? "page" : undefined}
          className={cn(
            "rounded-full border-2 px-4 py-1.5 text-sm font-semibold transition",
            tab.slug === active
              ? "border-ink bg-ink text-page"
              : "border-stroke bg-surface hover:border-ink",
          )}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
