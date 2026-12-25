/**
 * Site footer, organised like Coursera's: a brand column (lockup, tagline and
 * "Follow Edurima" with compact social icons) next to link columns (Learn,
 * Your account, Legal), and a bottom bar with the copyright. Columns follow
 * the reading direction, so the layout mirrors naturally in Arabic.
 */
import Link from "next/link";
import type { ReactNode } from "react";

import { BrandLockup } from "@/components/brand-lockup";
import { FacebookIcon, LinkedInIcon, YouTubeIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { interpolate } from "@/lib/format";

// Edurima's official channels (same links as edurima.com).
const SOCIALS: { name: string; href: string; icon: ReactNode }[] = [
  {
    name: "YouTube",
    href: "https://www.youtube.com/channel/UCI-slprv1DopbKpB7j9IPAQ",
    icon: <YouTubeIcon width={22} height={22} />,
  },
  {
    name: "LinkedIn",
    href: "https://www.linkedin.com/company/edurima/",
    icon: <LinkedInIcon width={22} height={22} />,
  },
  {
    name: "Facebook",
    href: "https://www.facebook.com/edurimaofficial",
    icon: <FacebookIcon width={22} height={22} />,
  },
];

/** One titled column of footer links. */
function LinkColumn({ title, links }: { title: string; links: { href: string; label: string }[] }) {
  return (
    <nav aria-label={title} className="flex flex-col gap-3">
      <p className="font-display text-sm font-bold">{title}</p>
      {links.map((l) => (
        <Link key={l.href} href={l.href} className="text-ink-muted hover:text-ink text-sm">
          {l.label}
        </Link>
      ))}
    </nav>
  );
}

export function SiteFooter({ locale, t }: { locale: Locale; t: Dictionary }) {
  const at = (path: string) => `/${locale}${path}`;
  return (
    <footer className="border-stroke bg-surface mt-auto border-t">
      <div className="mx-auto grid max-w-6xl grid-cols-2 gap-10 px-4 py-12 md:grid-cols-[1.6fr_1fr_1fr_1fr]">
        {/* Brand column: lockup, tagline, and social channels. */}
        <div className="col-span-2 flex flex-col items-start gap-4 md:col-span-1">
          <BrandLockup locale={locale} t={t} />
          <p className="text-ink-muted max-w-xs text-sm">{t.footer.tagline}</p>
          <p className="font-display mt-2 text-sm font-bold">{t.footer.follow}</p>
          {/* Compact icon buttons; each has an accessible name and opens a new tab. */}
          <div className="flex gap-2">
            {SOCIALS.map((s) => (
              <a
                key={s.name}
                href={s.href}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={interpolate(t.footer.socialLabel, { name: s.name })}
                title={s.name}
                className="border-stroke bg-page hover:border-ink grid size-10 place-items-center rounded-xl border transition hover:-translate-y-0.5"
              >
                {s.icon}
              </a>
            ))}
          </div>
        </div>

        {/* Link columns. */}
        <LinkColumn
          title={t.footer.learn}
          links={[
            { href: at("/courses"), label: t.nav.courses },
            { href: at("/courses/workshops"), label: t.nav.workshops },
            { href: at("/labs"), label: t.nav.labs },
            { href: at("/nextgen"), label: t.nav.nextgen },
            { href: at("/institutions"), label: t.nav.consulting },
          ]}
        />
        <LinkColumn
          title={t.footer.account}
          links={[
            { href: at("/signup"), label: t.nav.signup },
            { href: at("/login"), label: t.nav.login },
            { href: at("/dashboard"), label: t.nav.dashboard },
            { href: at("/help"), label: t.help.title },
          ]}
        />
        <LinkColumn
          title={t.footer.legal}
          links={[
            { href: at("/legal/terms"), label: t.footer.terms },
            { href: at("/legal/privacy"), label: t.footer.privacy },
            { href: at("/legal/refunds"), label: t.footer.refunds },
            { href: at("/legal/cookies"), label: t.footer.cookies },
            { href: at("/legal/young"), label: t.footer.young },
          ]}
        />
      </div>

      {/* Bottom bar: copyright only. */}
      <div className="border-stroke border-t">
        <p className="text-ink-muted mx-auto max-w-6xl px-4 py-5 text-sm">{t.footer.rights}</p>
      </div>
    </footer>
  );
}
