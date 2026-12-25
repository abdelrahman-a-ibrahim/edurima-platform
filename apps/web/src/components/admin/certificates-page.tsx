/** The admin's certificates page (#425), for a group and for a recorded course. */
import Link from "next/link";
import { notFound } from "next/navigation";

import type { Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { listCertificates } from "@/lib/certificates";

import { Certificates } from "./certificates";

export async function CertificatesPage({
  locale,
  item,
  back,
}: {
  locale: Locale;
  item: { cohort_id: string } | { course_id: string };
  /** The page of the group or course. */
  back: string;
}) {
  const [t, found] = await Promise.all([getDictionary(locale), listCertificates(item)]);
  const a = t.adminCertificates;
  if (!found.ok && found.reason === "missing") notFound();
  if (!found.ok) return <p className="text-ink-muted">{a.unavailable}</p>;
  const { course_title_ar, course_title_en, students } = found.data;
  return (
    <div className="flex flex-col gap-6">
      <header>
        <Link href={back} className="text-accent text-sm font-semibold">
          {locale === "ar" ? course_title_ar : course_title_en}
        </Link>
        <h1 className="font-display mt-2 text-3xl font-extrabold">{a.manage}</h1>
        <p className="text-ink-muted mt-2">{a.body}</p>
        <p className="text-ink-muted mt-1 text-sm">{a.namesNote}</p>
      </header>
      <Certificates
        item={item}
        students={students}
        locale={locale}
        t={{ adminCertificates: a, errors: t.errors }}
      />
    </div>
  );
}
