/**
 * The certificate itself (#425): one landscape A4 page in both languages.
 *
 * Every size is a share of the sheet's width (`cqw`), so it looks the same on a
 * phone and on paper. The colours are the light ones in dark mode too: this is
 * a document. The words come from one place in both languages whatever the
 * page's language is, and they say "completion", nothing about accreditation.
 */
import Image from "next/image";

import type { Dictionary } from "@/i18n/get-dictionary";
import { formatDay } from "@/lib/format";

type Words = Dictionary["certificate"]["sheet"];

/** The same thing in both languages, English on the left. */
function Pair({ en, ar, className }: { en: string; ar: string; className: string }) {
  return (
    <div className={`grid grid-cols-2 gap-[4cqw] ${className}`} dir="ltr">
      <p lang="en" dir="ltr" className="text-end">
        {en}
      </p>
      <p lang="ar" dir="rtl" className="text-end">
        {ar}
      </p>
    </div>
  );
}

export function CertificateSheet({
  certificate: c,
  checkAddress,
  en,
  ar,
}: {
  certificate: {
    name: string;
    course_title_en: string;
    course_title_ar: string;
    issued_at: string;
    code: string;
  };
  /** Where to check it, as it is typed: "www.edurima.com/verify/…". */
  checkAddress: string;
  en: Words;
  ar: Words;
}) {
  return (
    <div className="certificate-frame">
      <article className="certificate" dir="ltr">
        {/* Logo: never translated or mirrored. */}
        <div className="flex items-center gap-[1cqw]">
          <Image
            src="/brand/logo.svg"
            alt=""
            width={39}
            height={46}
            className="h-[6.4cqw] w-auto"
          />
          <Image
            src="/brand/wordmark.svg"
            alt="Edurima"
            width={135}
            height={29}
            className="h-[4cqw] w-auto"
          />
        </div>

        <Pair en={en.title} ar={ar.title} className="certificate-title" />

        {/* Who. */}
        <div className="flex w-full flex-col items-center gap-[1.2cqw]">
          <Pair en={en.to} ar={ar.to} className="certificate-small" />
          <p dir="auto" className="certificate-name">
            {c.name}
          </p>
        </div>

        {/* What for: technical titles are often the same in both languages. */}
        <div className="flex w-full flex-col items-center gap-[1cqw]">
          <Pair en={en.course} ar={ar.course} className="certificate-small" />
          <p dir="auto" className="certificate-course">
            {c.course_title_en}
          </p>
          {c.course_title_ar !== c.course_title_en && (
            <p lang="ar" dir="rtl" className="certificate-course">
              {c.course_title_ar}
            </p>
          )}
        </div>

        {/* When, and how to check it. */}
        <div className="certificate-foot">
          <div>
            <p>
              {en.issued} <strong>{formatDay(c.issued_at, "en")}</strong>
            </p>
            <p lang="ar" dir="rtl" className="text-end">
              {ar.issued} <strong>{formatDay(c.issued_at, "ar")}</strong>
            </p>
          </div>
          <div className="text-end">
            <p>
              {en.check} · <span lang="ar">{ar.check}</span>
            </p>
            <p>
              <strong>{checkAddress}</strong>
            </p>
          </div>
        </div>
      </article>
    </div>
  );
}
