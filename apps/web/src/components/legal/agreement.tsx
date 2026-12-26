/**
 * Agreeing to our legal texts (#486): the sentence with its links, and what the
 * form sends to the API. The API records it and refuses an older version.
 */
import Link from "next/link";
import type { ReactNode } from "react";

import { LEGAL_UPDATED, type LegalDocKey } from "@/content/legal/types";
import type { Locale } from "@/i18n/config";

/** The texts this page links to: their version, and the language it shows them in. */
export function agreedTerms(locale: Locale) {
  return { version: LEGAL_UPDATED, locale };
}

/** A sentence with "{terms}"-style placeholders, each a link to a legal page. */
export function AgreementText({
  template,
  links,
  locale,
}: {
  template: string;
  /** The link text of each document in the sentence. */
  links: Record<string, { doc: LegalDocKey; label: string }>;
  locale: Locale;
}) {
  const parts: ReactNode[] = template.split(/(\{\w+\})/).map((part, i) => {
    const link = links[part.slice(1, -1)];
    if (!link || !part.startsWith("{")) return part;
    return (
      // A new tab: what the person typed in the form stays.
      <Link
        key={i}
        href={`/${locale}/legal/${link.doc}`}
        target="_blank"
        className="text-accent underline"
      >
        {link.label}
      </Link>
    );
  });
  return <>{parts}</>;
}
