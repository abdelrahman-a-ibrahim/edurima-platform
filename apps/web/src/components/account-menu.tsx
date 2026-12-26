"use client";
/**
 * Logged-in account area of the header (#219), the way large learning sites
 * do it: "My learning" ("My groups" for instructors, #482) as a plain link
 * (highlighted on its pages) and a round initial that opens a small menu with the
 * pages this person can use, and Log out. The current page is highlighted in the menu too.
 *
 * Built on <details> (works before JavaScript loads); a click on any link or
 * outside the menu closes it.
 */
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

import {
  BookIcon,
  ChatIcon,
  ChevronDownIcon,
  ClipboardIcon,
  LogoutIcon,
  ReceiptIcon,
  SettingsIcon,
  ShieldIcon,
  TeachIcon,
} from "@/components/icons";
import { LogoutButton } from "@/components/logout-button";
import { activeHref } from "@/components/nav-links";
import { cn } from "@/lib/cn";

type Props = {
  name: string;
  /** Email, or a child's username (#373). */
  login: string;
  isAdmin: boolean;
  locale: string;
  labels: {
    dashboard: string;
    /** Null while the community is switched off. */
    community: string | null;
    /** Null for people who don't teach (#405). */
    teaching: { groups: string; profile: string } | null;
    admin: string;
    /** Null for accounts that never pay (#444). */
    payments: string | null;
    settings: string;
    logout: string;
    loggingOut: string;
    account: string;
  };
};

export function AccountMenu({ name, login, isAdmin, locale, labels }: Props) {
  const ref = useRef<HTMLDetailsElement>(null);
  const pathname = usePathname() ?? "";
  const dashboard = `/${locale}/dashboard`;
  const admin = `/${locale}/admin`;
  const teaching = `/${locale}/teaching`;
  const items = [
    ...(labels.teaching
      ? [
          { href: teaching, label: labels.teaching.groups, icon: <TeachIcon /> },
          { href: `${teaching}/profile`, label: labels.teaching.profile, icon: <ClipboardIcon /> },
        ]
      : []),
    { href: dashboard, label: labels.dashboard, icon: <BookIcon /> },
    ...(labels.community
      ? [{ href: `/${locale}/community`, label: labels.community, icon: <ChatIcon /> }]
      : []),
    ...(isAdmin ? [{ href: admin, label: labels.admin, icon: <ShieldIcon /> }] : []),
    ...(labels.payments
      ? [{ href: `/${locale}/orders`, label: labels.payments, icon: <ReceiptIcon /> }]
      : []),
    { href: `/${locale}/settings`, label: labels.settings, icon: <SettingsIcon /> },
  ];
  const active = activeHref(items, pathname);
  // Where this person's work is.
  const main = labels.teaching
    ? { href: teaching, label: labels.teaching.groups }
    : { href: dashboard, label: labels.dashboard };
  const initial = (name.trim()[0] ?? "?").toUpperCase();

  // Close when clicking outside the open menu.
  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (ref.current?.open && !ref.current.contains(e.target as Node)) ref.current.open = false;
    }
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);

  return (
    <div className="ms-2 hidden items-center gap-2 lg:flex">
      {/* The main page, highlighted while you're on it. */}
      <Link
        href={main.href}
        aria-current={active === main.href ? "page" : undefined}
        className={cn(
          "rounded-full border-2 px-3.5 py-1.5 text-sm font-semibold whitespace-nowrap transition",
          active === main.href
            ? "border-ink bg-surface text-accent -translate-y-0.5 shadow-[var(--shadow-chunky-sm)]"
            : "hover:bg-surface-2 hover:text-accent border-transparent",
        )}
      >
        {main.label}
      </Link>

      <details ref={ref} className="relative">
        <summary
          aria-label={labels.account}
          className={cn(
            "flex cursor-pointer list-none items-center gap-1 rounded-full border-2 p-0.5 pe-2 transition [&::-webkit-details-marker]:hidden",
            active === admin
              ? "border-ink shadow-[var(--shadow-chunky-sm)]"
              : "border-stroke hover:border-ink",
          )}
        >
          {/* The student's initial, in the brand blue. */}
          <span className="bg-accent text-accent-ink font-display grid size-8 place-items-center rounded-full text-sm font-bold">
            {initial}
          </span>
          <ChevronDownIcon width={16} height={16} />
        </summary>

        <div
          className="border-ink bg-surface absolute end-0 top-12 z-50 w-64 rounded-2xl border-2 p-2 shadow-[var(--shadow-chunky)]"
          onClickCapture={(e) => {
            if ((e.target as HTMLElement).closest("a") && ref.current) ref.current.open = false;
          }}
        >
          {/* Who is logged in. */}
          <div className="border-stroke mb-1 border-b px-3 pt-2 pb-3">
            <p className="truncate font-semibold">{name}</p>
            <p className="text-ink-muted truncate text-xs">
              <bdi dir="ltr">{login}</bdi>
            </p>
          </div>
          {items.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              aria-current={item.href === active ? "page" : undefined}
              className={cn(
                "flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-semibold",
                item.href === active ? "bg-accent/10 text-accent" : "hover:bg-surface-2",
              )}
            >
              {item.icon}
              {item.label}
            </Link>
          ))}
          <LogoutButton
            label={labels.logout}
            busyLabel={labels.loggingOut}
            home={`/${locale}`}
            className="text-danger hover:bg-danger/5 flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-semibold"
          >
            <LogoutIcon />
          </LogoutButton>
        </div>
      </details>
    </div>
  );
}
