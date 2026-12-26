/** Keeps the two languages of the help page in step, and its links alive (#446). */
import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

import { LEGAL_DOCS } from "@/content/legal";

import { helpAr } from "./ar";
import { helpEn } from "./en";
import type { HelpTopic } from "./types";

const items = (topics: HelpTopic[]) => topics.flatMap((t) => t.items);
const shape = (topics: HelpTopic[]) =>
  topics.map((t) => [t.id, t.items.map((i) => [i.id, i.answer.length, i.link?.href])]);

describe("help page", () => {
  it("has the same questions and links in both languages", () => {
    expect(shape(helpAr)).toEqual(shape(helpEn));
  });

  it("has unique anchors", () => {
    const ids = helpEn.flatMap((t) => [t.id, ...t.items.map((i) => i.id)]);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("links only to pages that exist", () => {
    const app = join(process.cwd(), "src/app/[lang]");
    for (const { link } of items(helpEn)) {
      if (!link) continue;
      const legal = LEGAL_DOCS.some((d) => link.href === `/legal/${d}`);
      // Without the place on the page (#468).
      const path = link.href.split("#")[0]!;
      const page = ["", "(auth)"].some((g) => existsSync(join(app, g, path, "page.tsx")));
      expect(legal || page, link.href).toBe(true);
    }
  });
});
