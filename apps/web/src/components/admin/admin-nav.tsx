"use client";
/**
 * Admin side navigation (#112): one link per section, the current one
 * highlighted; sections not built yet are shown with a "Soon" tag and
 * aren't clickable. Horizontal and scrollable on phones.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { activeHref } from "@/components/nav-links";
import { cn } from "@/lib/cn";

export type AdminNavItem = { href: string; label: string; ready: boolean };

export function AdminNav({ items, soon }: { items: AdminNavItem[]; soon: string }) {
  const active = activeHref(items, usePathname() ?? "");
  return (
    <>
      {items.map((item) =>
        item.ready ? (
          <Link
            key={item.href}
            href={item.href}
            aria-current={item.href === active ? "page" : undefined}
            className={cn(
              "shrink-0 rounded-xl border-2 px-3 py-2 text-sm font-semibold transition",
              item.href === active
                ? "border-ink bg-surface text-accent shadow-[var(--shadow-chunky-sm)]"
                : "hover:bg-surface-2 border-transparent",
            )}
          >
            {item.label}
          </Link>
        ) : (
          <span
            key={item.href}
            className="text-ink-muted flex shrink-0 items-center justify-between gap-2 rounded-xl border-2 border-transparent px-3 py-2 text-sm"
          >
            {item.label}
            <span className="bg-sun/40 text-ink rounded-full px-2 text-[10px] font-bold">
              {soon}
            </span>
          </span>
        ),
      )}
    </>
  );
}
