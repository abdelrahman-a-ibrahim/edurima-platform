/**
 * "What Edurima offers" grid for the home page: every product, with its status.
 * Live courses get the large card (available now); the others show "coming soon"
 * and link to their under-construction pages.
 */
import Link from "next/link";

import { StatusBadge } from "@/components/catalog/status-badge";
import { ArrowForwardIcon } from "@/components/icons";
import { featurePaths, features, type ProductKey } from "@/config/features";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";

// Order and accent colour of each card.
const ORDER: { key: ProductKey; tone: string }[] = [
  { key: "liveCourses", tone: "bg-accent" },
  { key: "recordedCourses", tone: "bg-slogan-1" },
  { key: "workshops", tone: "bg-coral" },
  { key: "labs", tone: "bg-teal" },
  { key: "consulting", tone: "bg-sun" },
  { key: "nextgen", tone: "bg-slogan-3" },
];

export function ProductsGrid({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <div className="grid gap-5 md:grid-cols-4">
      {ORDER.map(({ key, tone }, i) => {
        const status = features[key];
        const item = t.products[key];
        return (
          <Link
            key={key}
            href={`/${locale}${featurePaths[key]}`}
            className={cn(
              "group border-ink bg-surface flex flex-col gap-3 rounded-2xl border-2 p-6 transition",
              "shadow-[var(--shadow-chunky-sm)] hover:-translate-y-1 hover:shadow-[var(--shadow-chunky)]",
              // The first (available) product spans two columns and two rows.
              i === 0 && "md:col-span-2 md:row-span-2 md:p-8",
              // Another audience: its own row under the grid.
              key === "nextgen" && "md:col-span-4",
            )}
          >
            {/* A coloured block as the product's icon. */}
            <span
              className={cn(
                "border-ink size-10 rounded-lg border-2",
                tone,
                i === 0 && "md:size-14",
              )}
              aria-hidden="true"
            />
            <StatusBadge
              status={status}
              label={status === "available" ? t.products.available : t.products.soon}
            />
            <h3 className={cn("font-display text-lg font-bold", i === 0 && "md:text-3xl")}>
              {item.name}
            </h3>
            <p className={cn("text-ink-muted text-sm", i === 0 && "md:text-base")}>{item.body}</p>
            <span className="text-accent mt-auto inline-flex items-center gap-1 text-sm font-semibold">
              {status === "available" ? t.products.explore : t.products.preview}
              <ArrowForwardIcon className="transition group-hover:translate-x-0.5 rtl:group-hover:-translate-x-0.5" />
            </span>
          </Link>
        );
      })}
    </div>
  );
}
