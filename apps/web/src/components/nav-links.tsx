"use client";
/**
 * Main navigation links with the current section highlighted (#209).
 *
 * The active link is the one whose path is the longest prefix of the current
 * URL, so /courses/workshops highlights "Workshops" (not "Courses") and
 * /courses/live/kubernetes highlights "Courses". usePathname() is request
 * data on dynamic routes, so the header renders <NavLinks> inside <Suspense>
 * with <NavLinksView> (nothing highlighted) as the fallback.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/cn";

export type NavItem = { href: string; label: string };
type Variant = "desktop" | "mobile";

/** The href of the item matching `pathname` best (longest prefix), or null. */
export function activeHref(items: NavItem[], pathname: string): string | null {
  let best: string | null = null;
  for (const { href } of items) {
    const matches = pathname === href || pathname.startsWith(`${href}/`);
    if (matches && (!best || href.length > best.length)) best = href;
  }
  return best;
}

/** The links, with `active` highlighted (no hooks: also used as the fallback). */
export function NavLinksView({
  items,
  active = null,
  variant,
}: {
  items: NavItem[];
  active?: string | null;
  variant: Variant;
}) {
  return (
    <>
      {items.map((l) => {
        const on = l.href === active;
        return (
          <Link
            key={l.href}
            href={l.href}
            aria-current={on ? "page" : undefined}
            className={cn(
              "rounded-full border-2 font-semibold transition",
              variant === "desktop" ? "px-3.5 py-1.5" : "rounded-lg px-3 py-2",
              // Current section: a raised white pill with an ink outline and accent text.
              on
                ? "border-ink bg-surface text-accent -translate-y-0.5 shadow-[var(--shadow-chunky-sm)]"
                : "hover:text-accent hover:bg-surface-2 border-transparent",
            )}
          >
            {l.label}
          </Link>
        );
      })}
    </>
  );
}

/** The links with the current section highlighted. */
export function NavLinks({ items, variant }: { items: NavItem[]; variant: Variant }) {
  const pathname = usePathname() ?? "";
  return <NavLinksView items={items} active={activeHref(items, pathname)} variant={variant} />;
}
