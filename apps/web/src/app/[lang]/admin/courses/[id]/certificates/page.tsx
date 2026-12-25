/** Certificates of a recorded course (#425). */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CertificatesPage } from "@/components/admin/certificates-page";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

type Props = PageProps<"/[lang]/admin/courses/[id]/certificates">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCertificates.manage };
}

/** The list (request-time data). */
async function List({ params }: Props) {
  await connection();
  const { lang, id } = await params;
  if (!isLocale(lang)) notFound();
  return (
    <CertificatesPage
      locale={lang}
      item={{ course_id: id }}
      back={`/${lang}/admin/courses/${id}`}
    />
  );
}

export default function Page(props: Props) {
  return (
    <Suspense fallback={<div className="bg-surface-2 h-96 animate-pulse rounded-2xl" />}>
      <List {...props} />
    </Suspense>
  );
}
