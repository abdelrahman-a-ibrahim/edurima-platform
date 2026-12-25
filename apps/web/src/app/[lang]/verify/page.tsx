/** Check a certificate by its code (#425): public, no login. */
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { CheckForm } from "@/components/certificates/check-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

type Props = PageProps<"/[lang]/verify">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = (await getDictionary(lang)).certificate;
  return { title: t.checkTitle, description: t.checkBody };
}

export default async function VerifyPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = (await getDictionary(lang)).certificate;
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <h1 className="font-display text-4xl font-extrabold">{t.checkTitle}</h1>
      <p className="text-ink-muted mt-2 mb-8">{t.checkBody}</p>
      <CheckForm locale={lang} t={t} />
    </section>
  );
}
