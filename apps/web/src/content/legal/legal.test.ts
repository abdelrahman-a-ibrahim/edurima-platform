/**
 * Keeps the English and Arabic legal texts in step: same documents, same
 * sections (ids) in the same order, so anchors like #accounts work in both.
 */
import { describe, expect, it } from "vitest";

import { legalAr } from "./ar";
import { legalEn } from "./en";
import { LEGAL_DOCS } from "./types";

describe("legal texts", () => {
  it.each(LEGAL_DOCS)("%s has the same sections in both languages", (key) => {
    const ids = (doc: typeof legalEn.terms) => doc.sections.map((s) => s.id);
    expect(ids(legalAr[key])).toEqual(ids(legalEn[key]));
  });

  // Section ids are anchors, so they must be unique within a document.
  it.each(LEGAL_DOCS)("%s has unique section ids", (key) => {
    const ids = legalEn[key].sections.map((s) => s.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
