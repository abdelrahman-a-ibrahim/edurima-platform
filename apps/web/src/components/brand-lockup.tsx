/**
 * Edurima logo block, identical to edurima.com: logo mark, wordmark and the
 * three-colour slogan (Understand. Build. Grow.).
 *
 * The logo block is the brand, so it is never translated or mirrored: the same
 * English graphic, laid out left-to-right, on Arabic and English pages (as
 * large sites do). It is only as wide as its content (`w-fit`), so the page
 * direction puts it at the same edge spacing in both languages: left in
 * English, right in Arabic.
 */
import Image from "next/image";
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

export function BrandLockup({ locale, t }: { locale: Locale; t: Dictionary }) {
  return (
    <Link
      href={`/${locale}`}
      aria-label={t.brand.homeLabel}
      dir="ltr"
      className="flex w-fit shrink-0 items-center gap-1.5 justify-self-start"
    >
      {/* Logo mark; gets a light backing in dark mode so the navy stays visible.
          The narrowest phones have room for the wordmark only. */}
      <Image
        src="/brand/logo.svg"
        alt=""
        width={39}
        height={46}
        priority
        className="h-11 w-auto max-[359px]:hidden dark:rounded-lg dark:bg-white dark:p-1"
      />
      <span className="flex w-[130px] shrink-0 flex-col gap-1">
        {/* The wordmark is a dark SVG; render it white in dark mode. */}
        <Image
          src="/brand/wordmark.svg"
          alt="Edurima"
          width={135}
          height={29}
          priority
          className="h-7 w-[130px] dark:brightness-0 dark:invert"
        />
        {/* Same colours as the landing page slogan; the three words are spread to the
            wordmark's exact width (px-0.5 matches the wordmark's built-in side bearing).
            Always the Latin brand font: Arabic pages' font stack would make it wider. */}
        <span
          aria-hidden="true"
          lang="en"
          className="flex justify-between px-0.5 font-[family-name:var(--font-latin)] text-[11px] leading-none font-semibold"
        >
          <span className="text-slogan-1">Understand.</span>
          <span className="text-slogan-2">Build.</span>
          <span className="text-slogan-3">Grow.</span>
        </span>
      </span>
    </Link>
  );
}
