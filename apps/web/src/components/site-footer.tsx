/** Site footer: legal links (pages arrive with #24) and copyright. */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

export function SiteFooter({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <footer className="border-stroke mt-auto border-t">
      <div className="text-ink-muted mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-6 text-sm">
        <span>{t.footer.rights}</span>
        <nav className="ms-auto flex gap-4" aria-label="Legal">
          <Link href={`/${locale}/legal/terms`}>{t.footer.terms}</Link>
          <Link href={`/${locale}/legal/privacy`}>{t.footer.privacy}</Link>
          <Link href={`/${locale}/legal/refunds`}>{t.footer.refunds}</Link>
        </nav>
      </div>
    </footer>
  );
}
