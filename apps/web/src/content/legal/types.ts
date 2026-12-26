/**
 * Shape of a legal document (terms, privacy, refunds, cookies, young students) (#24).
 *
 * Documents are plain data so the text can be reviewed by a lawyer without
 * touching components. One file per language: `en.ts` and `ar.ts`.
 */

/** The legal documents, in the order they appear in navigation. */
export const LEGAL_DOCS = ["terms", "privacy", "refunds", "cookies", "young"] as const;
export type LegalDocKey = (typeof LEGAL_DOCS)[number];

/** A block of body text: a paragraph or a bullet list. */
export type LegalBlock = string | { list: string[] };

/** One numbered section of a document. */
export type LegalSection = {
  /** Anchor id for links like /legal/terms#accounts. */
  id: string;
  heading: string;
  body: LegalBlock[];
};

export type LegalDoc = {
  title: string;
  /** One-sentence plain-language summary shown under the title. */
  summary: string;
  sections: LegalSection[];
};

/**
 * Date the current texts took effect (ISO). Bump it when any text changes, together
 * with TERMS_VERSION in the API's `terms/service.py`: people agree to this version (#486).
 */
export const LEGAL_UPDATED = "2026-12-26";

/** Where people send legal and privacy requests. */
export const LEGAL_EMAIL = "support@edurima.com";

/** Type guard for route params. */
export function isLegalDoc(value: string): value is LegalDocKey {
  return (LEGAL_DOCS as readonly string[]).includes(value);
}
