/** The student's certificate, ready to print or save as a PDF (#425). */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CertificateSheet } from "@/components/certificates/certificate-sheet";
import { PrintButton } from "@/components/certificates/print-button";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { getCertificate } from "@/lib/certificates";
import { siteUrl } from "@/lib/runtime-config";
import { requireUser } from "@/lib/session";

type Props = PageProps<"/[lang]/certificates/[id]">;

/** Private page: titled (also the name of the saved PDF), never indexed. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).certificate.title, robots: { index: false } };
}

/** The sheet with its buttons (request-time data). */
async function Sheet({ params }: Props) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  await requireUser(lang, `/${lang}/certificates/${id}`);
  const [en, ar, found] = await Promise.all([
    getDictionary("en"),
    getDictionary("ar"),
    getCertificate(id),
  ]);
  const t = (lang === "ar" ? ar : en).certificate;
  if (!found.ok && found.reason === "missing") notFound();
  if (!found.ok) return <p className="text-ink-muted">{t.unavailable}</p>;
  const c = found.data;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4 print:hidden">
        <div>
          <h1 className="font-display text-3xl font-extrabold">{t.title}</h1>
          <p className="text-ink-muted mt-1 text-sm">{t.printHint}</p>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <Link href={`/${lang}/verify/${c.code}`} className="text-accent font-semibold">
            {t.publicPage}
          </Link>
          <PrintButton label={t.print} />
        </div>
      </div>
      <CertificateSheet
        certificate={c}
        checkAddress={`${new URL(siteUrl()).host}/verify/${c.code}`}
        en={en.certificate.sheet}
        ar={ar.certificate.sheet}
      />
    </div>
  );
}

export default function CertificatePage(props: Props) {
  return (
    <section className="mx-auto w-full max-w-5xl px-4 py-12 print:max-w-none print:p-0">
      <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-3xl" />}>
        <Sheet {...props} />
      </Suspense>
    </section>
  );
}
