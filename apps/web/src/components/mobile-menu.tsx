"use client";
/**
 * Mobile menu (small screens only): a pill button that opens a panel with the
 * main links and the account actions ("Log in", or "My learning" + log out,
 * passed in as `account` because it depends on the session). Built on
 * <details> so it works before JavaScript loads; any link closes it.
 */
import Link from "next/link";
import { type ReactNode, useRef } from "react";

import { MenuIcon } from "@/components/icons";
import { buttonClass } from "@/components/ui/button";

type Item = { href: string; label: string };

export function MobileMenu({
  label,
  links,
  account,
}: {
  label: string;
  links: Item[];
  account: ReactNode;
}) {
  const ref = useRef<HTMLDetailsElement>(null);

  // Close the panel when any link inside it (including the account slot) is chosen.
  function closeOnLink(event: React.MouseEvent) {
    if ((event.target as HTMLElement).closest("a")) ref.current?.removeAttribute("open");
  }

  return (
    <details ref={ref} className="relative md:hidden">
      <summary
        aria-label={label}
        className={buttonClass(
          "pill",
          "size-10 cursor-pointer list-none p-0 [&::-webkit-details-marker]:hidden",
        )}
      >
        <MenuIcon />
      </summary>
      <nav
        aria-label={label}
        onClickCapture={closeOnLink}
        className="border-ink bg-surface absolute end-0 top-12 z-50 flex w-56 flex-col gap-1 rounded-2xl border-2 p-3 shadow-[var(--shadow-chunky)]"
      >
        {links.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            className="hover:bg-surface-2 rounded-lg px-3 py-2 font-semibold"
          >
            {l.label}
          </Link>
        ))}
        {account}
      </nav>
    </details>
  );
}
