/**
 * Hands-on labs page. Not launched yet (see config/features.ts), so it shows the
 * under-construction view; the real page replaces it at launch.
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { UnderConstruction } from "@/components/catalog/under-construction";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pageMetadata } from "@/lib/page-info";

export async function generateMetadata({ params }: PageProps<"/[lang]/labs">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return pageMetadata("/labs", lang);
}

export default async function Page({ params }: PageProps<"/[lang]/labs">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-14">
      <UnderConstruction
        locale={lang}
        t={t}
        name={t.products.labs.name}
        description={t.products.labs.body}
        product="labs"
        path={`/${lang}/labs`}
      />
    </section>
  );
}
