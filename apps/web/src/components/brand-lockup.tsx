/**
 * Edurima brand lockup, identical to edurima.com: logo mark, wordmark and the
 * three-colour slogan (Understand · Build · Grow). The wordmark stays English in
 * both languages (it is the brand); the slogan is translated.
 *
 * The lockup is one fixed graphic, so it is always laid out left-to-right (mark
 * right before the wordmark, slogan under it), even on Arabic pages. Only the
 * Arabic slogan itself reads right-to-left inside that box.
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
      className="flex shrink-0 items-center gap-1.5"
    >
      {/* Logo mark; gets a light backing in dark mode so the navy stays visible. */}
      <Image
        src="/brand/logo.svg"
        alt=""
        width={39}
        height={46}
        priority
        className="h-11 w-auto dark:rounded-lg dark:bg-white dark:p-1"
      />
      <span className="flex w-[130px] flex-col gap-1">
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
            In Arabic the words read right-to-left across the same width. */}
        <span
          aria-hidden="true"
          dir={locale === "ar" ? "rtl" : "ltr"}
          className="flex justify-between px-0.5 text-[11px] leading-none font-semibold"
        >
          <span className="text-slogan-1">{t.brand.understand}</span>
          <span className="text-slogan-2">{t.brand.build}</span>
          <span className="text-slogan-3">{t.brand.grow}</span>
        </span>
      </span>
    </Link>
  );
}
