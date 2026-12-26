/**
 * Site footer, organised like Coursera's: a brand column (lockup, tagline and
 * "Follow Edurima" with compact social icons) next to link columns (Learn,
 * Your account, Legal), and a bottom bar with the copyright. Columns follow
 * the reading direction, so the layout mirrors naturally in Arabic.
 */
import Link from "next/link";
import { type ReactNode, Suspense } from "react";

import { BrandLockup } from "@/components/brand-lockup";
import { FacebookIcon, LinkedInIcon, YouTubeIcon } from "@/components/icons";
import { TeachLink } from "@/components/teach-link";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { interpolate } from "@/lib/format";
import { SOCIALS } from "@/config/socials";

// The icon of each channel.
const ICONS: Record<(typeof SOCIALS)[number]["name"], ReactNode> = {
  YouTube: <YouTubeIcon width={22} height={22} />,
  LinkedIn: <LinkedInIcon width={22} height={22} />,
  Facebook: <FacebookIcon width={22} height={22} />,
};

const LINK = "text-ink-muted hover:text-ink text-sm";

/** One titled column of footer links. */
function LinkColumn({
  title,
  links,
  children,
}: {
  title: string;
  links: { href: string; label: string }[];
  children?: ReactNode;
}) {
  return (
    <nav aria-label={title} className="flex flex-col gap-3">
      <p className="font-display text-sm font-bold">{title}</p>
      {links.map((l) => (
        <Link key={l.href} href={l.href} className={LINK}>
          {l.label}
        </Link>
      ))}
      {children}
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
                {ICONS[s.name]}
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
        >
          <Suspense fallback={null}>
            <TeachLink locale={locale} t={t} className={LINK} />
          </Suspense>
        </LinkColumn>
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
