/**
 * Home page (localised). A short hero pointing to the cohorts catalogue (#93)
 * and sign-up (#88). Fully static: prerendered for /ar and /en.
 */
import { notFound } from "next/navigation";

import { ButtonLink } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function HomePage({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);

  return (
    <section className="mx-auto flex w-full max-w-6xl flex-col items-start gap-6 px-4 py-20">
      <p className="text-teal text-sm font-semibold tracking-wide">{t.brand.slogan}</p>
      <h1 className="max-w-3xl text-4xl leading-tight font-bold sm:text-5xl">{t.home.heroTitle}</h1>
      <p className="text-ink-muted max-w-2xl text-lg">{t.home.heroBody}</p>
      <div className="flex flex-wrap gap-3">
        <ButtonLink href={`/${lang}/cohorts`}>{t.home.ctaCohorts}</ButtonLink>
        <ButtonLink href={`/${lang}/signup`} variant="secondary">
          {t.home.ctaSignup}
        </ButtonLink>
      </div>
    </section>
  );
}
