"use client";
/** The text of the "not found" page, in the language of the address. */
import { useParams } from "next/navigation";

import { ButtonLink } from "@/components/ui/button";
import { defaultLocale, isLocale, type Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";

export function NotFoundMessage({ texts }: { texts: Record<Locale, Dictionary["notFound"]> }) {
  const { lang } = useParams<{ lang?: string }>();
  const locale = lang && isLocale(lang) ? lang : defaultLocale;
  const t = texts[locale];
  return (
    <section className="mx-auto flex w-full max-w-2xl flex-col items-center px-4 py-24 text-center">
      <p aria-hidden="true" className="font-display text-accent text-6xl font-extrabold">
        404
      </p>
      <h1 className="font-display mt-4 text-3xl font-extrabold">{t.title}</h1>
      <p className="text-ink-muted mt-3">{t.body}</p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <ButtonLink href={`/${locale}`}>{t.home}</ButtonLink>
        <ButtonLink href={`/${locale}/courses`} variant="secondary">
          {t.courses}
        </ButtonLink>
      </div>
    </section>
  );
}
