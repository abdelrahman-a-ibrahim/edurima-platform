/**
 * Legal pages (#24): /legal/terms, /legal/privacy, /legal/refunds and
 * /legal/cookies, in Arabic and English. Fully static (prerendered).
 *
 * Layout: title, last-updated date and a plain-language summary, then a
 * sticky list of sections (desktop) next to the numbered sections.
 */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import {
  getLegalDoc,
  isLegalDoc,
  LEGAL_DOCS,
  LEGAL_UPDATED,
  type LegalBlock,
} from "@/content/legal";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { formatDate, formatNumber } from "@/lib/format";

// Every document exists in both languages ([lang] params come from the layout).
export function generateStaticParams() {
  return LEGAL_DOCS.map((doc) => ({ doc }));
}

/** Title and description per document and language. */
export async function generateMetadata({
  params,
}: PageProps<"/[lang]/legal/[doc]">): Promise<Metadata> {
  const { lang, doc } = await params;
  if (!isLocale(lang) || !isLegalDoc(doc)) return {};
  const d = getLegalDoc(lang, doc);
  return {
    title: d.title,
    description: d.summary,
    alternates: { languages: { ar: `/ar/legal/${doc}`, en: `/en/legal/${doc}` } },
  };
}

/** Render one paragraph or bullet list. */
function Block({ block }: { block: LegalBlock }) {
  if (typeof block === "string") return <p>{block}</p>;
  return (
    <ul className="marker:text-accent list-disc space-y-2 ps-5">
      {block.list.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

export default async function LegalPage({ params }: PageProps<"/[lang]/legal/[doc]">) {
  const { lang, doc } = await params;
  if (!isLocale(lang) || !isLegalDoc(doc)) notFound();
  const t = await getDictionary(lang);
  const d = getLegalDoc(lang, doc);

  return (
    <section className="mx-auto w-full max-w-6xl px-4 py-14">
      {/* Header: which document, when it changed, what it says in one line. */}
      <header className="max-w-3xl">
        <p className="text-accent text-sm font-semibold">{t.legal.label}</p>
        <h1 className="font-display mt-2 text-4xl font-extrabold">{d.title}</h1>
        <p className="text-ink-muted mt-2 text-sm">
          {t.legal.updated}{" "}
          <time dateTime={LEGAL_UPDATED}>{formatDate(LEGAL_UPDATED, lang, "Africa/Cairo")}</time>
        </p>
        <p className="border-ink bg-surface mt-6 rounded-2xl border-2 p-4 text-lg">{d.summary}</p>
      </header>

      <div className="mt-10 grid gap-10 lg:grid-cols-[240px_1fr]">
        {/* Side navigation: the other legal documents and this one's sections. */}
        <aside className="lg:sticky lg:top-24 lg:self-start">
          <nav aria-label={t.legal.documents} className="flex flex-wrap gap-2 lg:flex-col">
            {LEGAL_DOCS.map((key) => (
              <Link
                key={key}
                href={`/${lang}/legal/${key}`}
                aria-current={key === doc ? "page" : undefined}
                className="aria-[current=page]:border-ink aria-[current=page]:bg-surface rounded-lg border-2 border-transparent px-3 py-1.5 text-sm font-semibold"
              >
                {getLegalDoc(lang, key).title}
              </Link>
            ))}
          </nav>
          <nav aria-label={t.legal.contents} className="mt-6 hidden lg:block">
            <p className="text-ink-muted mb-2 text-xs font-semibold uppercase">
              {t.legal.contents}
            </p>
            <ol className="space-y-1.5 text-sm">
              {d.sections.map((s) => (
                <li key={s.id}>
                  <a href={`#${s.id}`} className="text-ink-muted hover:text-ink">
                    {s.heading}
                  </a>
                </li>
              ))}
            </ol>
          </nav>
        </aside>

        {/* The text itself, numbered so support can point to "section 5". */}
        <article className="flex max-w-3xl flex-col gap-10 leading-relaxed">
          {d.sections.map((s, i) => (
            <section key={s.id} id={s.id} className="scroll-mt-24">
              <h2 className="font-display flex items-baseline gap-3 text-2xl font-bold">
                <span className="text-accent text-base">{formatNumber(i + 1, lang)}.</span>
                {s.heading}
              </h2>
              <div className="text-ink-muted mt-3 flex flex-col gap-3">
                {s.body.map((block, j) => (
                  <Block key={j} block={block} />
                ))}
              </div>
            </section>
          ))}
        </article>
      </div>
    </section>
  );
}
