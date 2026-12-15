"use client";
/**
 * Admin side navigation (#112, #219): one link per section with its icon;
 * the current one is highlighted with a soft accent background (like the
 * account menu). Horizontal and scrollable on phones.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { activeHref } from "@/components/nav-links";
import { cn } from "@/lib/cn";

import { SectionIcon } from "./section-icon";
import type { AdminSection } from "./sections";

export type AdminNavItem = {
  href: string;
  label: string;
  section: Pick<AdminSection, "icon" | "tone">;
};

export function AdminNav({ items }: { items: AdminNavItem[] }) {
  const active = activeHref(items, usePathname() ?? "");
  return (
    <>
      {items.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          aria-current={item.href === active ? "page" : undefined}
          className={cn(
            "flex shrink-0 items-center gap-2.5 rounded-xl px-2.5 py-2 text-sm font-semibold transition",
            item.href === active ? "bg-accent/10 text-accent" : "hover:bg-surface-2",
          )}
        >
          <SectionIcon section={item.section} size="sm" />
          {item.label}
        </Link>
      ))}
    </>
  );
}
