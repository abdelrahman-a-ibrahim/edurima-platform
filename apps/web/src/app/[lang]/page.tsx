/**
 * Home page (localised, fully static).
 *
 * Sections:
 * 1. Hero: headline with a marker highlight, calls to action, quick proof
 *    points, and the "build cluster" illustration on a blueprint grid.
 * 2. What Edurima offers: every product with its status (available / coming soon).
 * 3. How a live course works: Understand / Build / Grow, in the slogan colours.
 * 4. Instructor: why this academy is credible.
 * 5. Call to action band.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ProductsGrid } from "@/components/catalog/products-grid";
import { ArrowForwardIcon, CheckIcon } from "@/components/icons";
import { BuildCluster } from "@/components/illustrations/build-cluster";
import { ButtonLink } from "@/components/ui/button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pageMetadata } from "@/lib/page-info";
import { JsonLd } from "@/components/json-ld";
import { siteUrl } from "@/lib/runtime-config";
import { organization } from "@/lib/structured-data";

export async function generateMetadata({ params }: PageProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("", lang);
}

export default async function HomePage({ params }: PageProps<"/[lang]">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const h = t.home;

  // The three steps, each with its slogan colour and block number.
  const steps = [
    { n: 1, title: h.step1Title, body: h.step1Body, tone: "bg-slogan-1" },
    { n: 2, title: h.step2Title, body: h.step2Body, tone: "bg-accent" },
    { n: 3, title: h.step3Title, body: h.step3Body, tone: "bg-teal" },
  ];

  return (
    <>
      {/* For search engines: who Edurima is. */}
      <JsonLd data={organization(siteUrl(), t.meta.description)} />
      {/* 1. Hero ------------------------------------------------------------ */}
      <section className="relative overflow-hidden">
        <div className="bg-blueprint pointer-events-none absolute inset-0" aria-hidden="true" />
        <div className="relative mx-auto grid max-w-6xl items-center gap-12 px-4 py-12 md:grid-cols-[1.1fr_1fr] md:py-16">
          <div className="flex flex-col items-start gap-6">
            {/* Eyebrow pill with a "healthy" status dot. */}
            <p className="border-stroke bg-surface text-ink-muted inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold">
              <span className="bg-success size-2 rounded-full" aria-hidden="true" />
              {h.eyebrow}
            </p>
            <h1 className="font-display text-4xl leading-[1.1] font-extrabold tracking-tight sm:text-6xl">
              {h.titleBefore} <span className="marker">{h.titleHighlight}</span> {h.titleAfter}
            </h1>
            <p className="text-ink-muted max-w-xl text-lg">{h.body}</p>
            <div className="flex flex-wrap gap-3">
              <ButtonLink href={`/${lang}/courses`}>
                {h.ctaCohorts}
                <ArrowForwardIcon />
              </ButtonLink>
              <ButtonLink href={`/${lang}/signup`} variant="secondary">
                {h.ctaSignup}
              </ButtonLink>
            </div>
            {/* Proof points. */}
            <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm font-medium">
              {[h.proof1, h.proof2, h.proof3].map((p) => (
                <li key={p} className="flex items-center gap-1.5">
                  <CheckIcon className="text-teal-ink" />
                  {p}
                </li>
              ))}
            </ul>
          </div>
          <BuildCluster t={t} />
        </div>
      </section>

      {/* 2. What Edurima offers --------------------------------------------- */}
      <section className="mx-auto w-full max-w-6xl px-4 pt-10 pb-14 md:pt-12 md:pb-[72px]">
        <h2 className="font-display text-3xl font-extrabold sm:text-4xl">{t.products.title}</h2>
        <p className="text-ink-muted mt-2 max-w-2xl">{t.products.body}</p>
        <div className="mt-8">
          <ProductsGrid locale={lang} t={t} />
        </div>
      </section>

      {/* 3. How a live course works ------------------------------------------- */}
      <section className="border-stroke bg-surface-2/60 border-y">
        <div className="mx-auto max-w-6xl px-4 py-14 md:py-[72px]">
          <h2 className="font-display text-3xl font-extrabold sm:text-4xl">{h.stepsTitle}</h2>
          <p className="text-ink-muted mt-2 max-w-2xl">{h.stepsBody}</p>
          <ol className="mt-8 grid gap-6 md:grid-cols-3">
            {steps.map((s) => (
              <li
                key={s.n}
                className="border-ink bg-surface relative rounded-2xl border-2 p-6 shadow-[var(--shadow-chunky)]"
              >
                {/* Numbered block in the slogan colour. */}
                <span
                  className={`border-ink font-display mb-5 grid size-12 place-items-center rounded-xl border-2 text-xl font-extrabold text-white ${s.tone}`}
                  aria-hidden="true"
                >
                  {s.n}
                </span>
                <h3 className="font-display text-xl font-bold">{s.title}</h3>
                <p className="text-ink-muted mt-2">{s.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* 4. Instructor ---------------------------------------------------------- */}
      <section className="mx-auto w-full max-w-6xl px-4 py-14 md:py-[72px]">
        <div className="border-ink bg-surface grid items-center gap-10 rounded-3xl border-2 p-8 shadow-[var(--shadow-chunky)] md:grid-cols-[auto_1fr] md:p-12">
          {/* Monogram block (a photo can replace it later). */}
          <div
            className="border-ink bg-sun font-display grid size-28 rotate-3 place-items-center rounded-2xl border-2 text-5xl font-extrabold text-[#00132f] shadow-[var(--shadow-chunky-sm)]"
            aria-hidden="true"
          >
            A
          </div>
          <div>
            <p className="text-teal-ink text-sm font-semibold">{h.teacherEyebrow}</p>
            <h2 className="font-display mt-1 text-3xl font-extrabold">{h.teacherTitle}</h2>
            <p className="text-ink-muted mt-3 max-w-2xl">{h.teacherBody}</p>
            <ul className="mt-5 flex flex-wrap gap-2">
              {[h.teacherFact1, h.teacherFact2, h.teacherFact3].map((f) => (
                <li
                  key={f}
                  className="border-stroke bg-surface-2 rounded-full border px-3 py-1 text-sm font-medium"
                >
                  {f}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* 5. Call to action ------------------------------------------------------ */}
      <section className="mx-auto w-full max-w-6xl px-4 pb-[72px]">
        <div className="border-ink bg-accent relative overflow-hidden rounded-3xl border-2 px-8 py-14 text-white shadow-[var(--shadow-chunky)] dark:bg-[#0b3fb8]">
          {/* Decorative blocks in the corner. */}
          <div
            className="absolute -end-6 -top-6 flex rotate-12 gap-2 opacity-90"
            aria-hidden="true"
          >
            <span className="border-ink bg-sun size-16 rounded-xl border-2" />
            <span className="border-ink bg-teal mt-8 size-12 rounded-xl border-2" />
          </div>
          <h2 className="font-display relative max-w-2xl text-3xl font-extrabold sm:text-4xl">
            {h.ctaTitle}
          </h2>
          <p className="relative mt-3 max-w-xl text-white/85">{h.ctaBody}</p>
          <ButtonLink href={`/${lang}/signup`} variant="secondary" className="relative mt-7">
            {h.ctaButton}
            <ArrowForwardIcon />
          </ButtonLink>
        </div>
      </section>
    </>
  );
}
