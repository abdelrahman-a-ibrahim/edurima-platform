"use client";
/**
 * Mobile menu (small screens only): a pill button that opens a panel with the
 * main links and the login button. Built on <details> so it works before
 * JavaScript loads; links close it after navigation.
 */
import Link from "next/link";
import { useRef } from "react";

import { MenuIcon } from "@/components/icons";
import { buttonClass } from "@/components/ui/button";

type Item = { href: string; label: string };

export function MobileMenu({ label, links, login }: { label: string; links: Item[]; login: Item }) {
  const ref = useRef<HTMLDetailsElement>(null);
  // Close the panel once a link is chosen.
  const close = () => ref.current?.removeAttribute("open");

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
        className="border-ink bg-surface absolute end-0 top-12 z-50 flex w-56 flex-col gap-1 rounded-2xl border-2 p-3 shadow-[var(--shadow-chunky)]"
      >
        {links.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            onClick={close}
            className="hover:bg-surface-2 rounded-lg px-3 py-2 font-semibold"
          >
            {l.label}
          </Link>
        ))}
        <Link href={login.href} onClick={close} className={buttonClass("primary", "mt-2")}>
          {login.label}
        </Link>
      </nav>
    </details>
  );
}
