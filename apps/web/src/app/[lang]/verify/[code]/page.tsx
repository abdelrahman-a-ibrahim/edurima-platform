/**
 * Is this certificate real? (#425) Public: the name (short for a minor), the
 * course, the date, and whether it is still valid. Nothing else about the
 * student, and never in search engines.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CheckForm } from "@/components/certificates/check-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { checkCertificate } from "@/lib/certificates";
import { cn } from "@/lib/cn";
import { formatDay } from "@/lib/format";

type Props = PageProps<"/[lang]/verify/[code]">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return {
    title: (await getDictionary(lang)).certificate.checkTitle,
    robots: { index: false, follow: false },
  };
}

/** The answer (request-time data). */
async function Result({ params }: Props) {
  await connection();
  const { lang, code } = await params;
  if (!isLocale(lang)) notFound();
  const [dictionary, found] = await Promise.all([
    getDictionary(lang),
    checkCertificate(decodeURIComponent(code)),
  ]);
  const t = dictionary.certificate;

  // An unknown code is an answer too, so the page says it and offers another try.
  if (!found.ok) {
    return (
      <div className="flex flex-col gap-8">
        <div role="status" className="border-stroke rounded-3xl border-2 border-dashed p-6">
          <p className="font-display text-xl font-bold">
            {found.reason === "missing" ? t.unknown : t.unavailable}
          </p>
          {found.reason === "missing" && <p className="text-ink-muted mt-1">{t.unknownBody}</p>}
        </div>
        <CheckForm locale={lang} t={t} />
      </div>
    );
  }

  const c = found.data;
  const rows: [string, string][] = [
    [t.name, c.name],
    [t.course, lang === "ar" ? c.course_title_ar : c.course_title_en],
    [t.issued, formatDay(c.issued_at, lang)],
    [t.code, c.code],
  ];
  return (
    <div className="flex flex-col gap-6">
      <div
        role="status"
        className={cn(
          "border-ink bg-surface rounded-3xl border-2 p-6 shadow-[var(--shadow-chunky)]",
          !c.valid && "border-danger",
        )}
      >
        <p
          className={cn(
            "font-display text-2xl font-extrabold",
            c.valid ? "text-teal-ink" : "text-danger",
          )}
        >
          {c.valid ? t.valid : t.withdrawn}
        </p>
        <p className="text-ink-muted mt-1">{c.valid ? t.validBody : t.withdrawnBody}</p>
        <dl className="mt-6 grid gap-x-6 gap-y-3 sm:grid-cols-[auto_1fr]">
          {rows.map(([label, value]) => (
            <div key={label} className="sm:contents">
              <dt className="text-ink-muted text-sm">{label}</dt>
              <dd className="font-semibold">
                <bdi>{value}</bdi>
              </dd>
            </div>
          ))}
        </dl>
      </div>
      <Link href={`/${lang}/verify`} className="text-accent font-semibold">
        {t.another}
      </Link>
    </div>
  );
}

export default async function VerifyCodePage(props: Props) {
  const { lang } = await props.params;
  if (!isLocale(lang)) notFound();
  const t = (await getDictionary(lang)).certificate;
  return (
    <section className="mx-auto w-full max-w-3xl px-4 py-12">
      <h1 className="font-display mb-8 text-4xl font-extrabold">{t.checkTitle}</h1>
      <Suspense fallback={<div className="bg-surface-2 h-64 animate-pulse rounded-3xl" />}>
        <Result {...props} />
      </Suspense>
    </section>
  );
}
