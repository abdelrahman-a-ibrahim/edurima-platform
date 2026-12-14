/**
 * Site footer: brand line, social channels (moved here from the landing page
 * header), legal links and copyright.
 */
import Link from "next/link";
import type { ReactNode } from "react";

import { ArrowOutIcon, FacebookIcon, LinkedInIcon, YouTubeIcon } from "@/components/icons";
import { buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

// Edurima's official channels (same links as edurima.com).
const SOCIALS: { name: string; href: string; icon: ReactNode }[] = [
  {
    name: "YouTube",
    href: "https://www.youtube.com/channel/UCI-slprv1DopbKpB7j9IPAQ",
    icon: <YouTubeIcon />,
  },
  { name: "LinkedIn", href: "https://www.linkedin.com/company/edurima/", icon: <LinkedInIcon /> },
  { name: "Facebook", href: "https://www.facebook.com/edurimaofficial", icon: <FacebookIcon /> },
];

export function SiteFooter({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <footer className="border-stroke bg-surface mt-auto border-t">
      <div className="mx-auto grid max-w-6xl items-center gap-8 px-4 py-10 md:grid-cols-2">
        {/* Brand line and slogan. */}
        <div className="flex flex-col gap-2">
          <p className="font-display text-xl font-bold">Edurima</p>
          <p className="text-ink-muted max-w-sm text-sm">{t.footer.tagline}</p>
        </div>

        {/* Social channels: label and buttons on one line (open in a new tab, announced to screen readers). */}
        <div className="flex flex-wrap items-center gap-3 md:justify-end">
          <p className="text-ink-muted text-sm font-semibold">{t.footer.follow}</p>
          <nav className="flex flex-wrap gap-2" aria-label={t.footer.follow}>
            {SOCIALS.map((s) => (
              <a
                key={s.name}
                href={s.href}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonClass("pill", "gap-2")}
              >
                {s.icon}
                <span>{s.name}</span>
                <ArrowOutIcon className="text-ink-muted" />
                <span className="sr-only">{t.footer.newTab}</span>
              </a>
            ))}
          </nav>
        </div>
      </div>

      {/* Legal links and copyright. */}
      <div className="border-stroke border-t">
        <div className="text-ink-muted mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-4 text-sm">
          <span>{t.footer.rights}</span>
          <nav className="ms-auto flex gap-4" aria-label="Legal">
            <Link href={`/${locale}/legal/terms`} className="hover:text-ink">
              {t.footer.terms}
            </Link>
            <Link href={`/${locale}/legal/privacy`} className="hover:text-ink">
              {t.footer.privacy}
            </Link>
            <Link href={`/${locale}/legal/refunds`} className="hover:text-ink">
              {t.footer.refunds}
            </Link>
          </nav>
        </div>
      </div>
    </footer>
  );
}
