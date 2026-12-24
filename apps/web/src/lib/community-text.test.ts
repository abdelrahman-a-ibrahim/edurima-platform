/** Code blocks, inline code and links in community texts (#360). */
import { describe, expect, it } from "vitest";

import { parseInline, parseText } from "./community-text";

/** The addresses that become links in `text`. */
const links = (text: string) =>
  parseInline(text)
    .filter((p) => p.type === "link")
    .map((p) => p.text);

describe("parseText", () => {
  it("splits paragraphs and code blocks", () => {
    expect(parseText("Hi\nthere\n\n\nMy file:\n```yaml\na:\n\n  b: 1\n```\nThanks")).toEqual([
      { type: "paragraph", parts: [{ type: "text", text: "Hi\nthere" }] },
      { type: "paragraph", parts: [{ type: "text", text: "My file:" }] },
      { type: "code", text: "a:\n\n  b: 1" },
      { type: "paragraph", parts: [{ type: "text", text: "Thanks" }] },
    ]);
  });

  it("reads a code block nobody closed, and drops an empty one", () => {
    expect(parseText("```\nkubectl get pods")).toEqual([
      { type: "code", text: "kubectl get pods" },
    ]);
    expect(parseText("```\n```")).toEqual([]);
  });

  it("leaves HTML as text", () => {
    const html = "<img src=x onerror=alert(1)>";
    expect(parseText(html)).toEqual([{ type: "paragraph", parts: [{ type: "text", text: html }] }]);
  });
});

describe("parseInline", () => {
  it("finds inline code before links", () => {
    expect(parseInline("run `curl https://x.example` now")).toEqual([
      { type: "text", text: "run " },
      { type: "code", text: "curl https://x.example" },
      { type: "text", text: " now" },
    ]);
  });

  it("keeps the sentence's punctuation out of links", () => {
    expect(
      links("See https://x.example/a. (or https://y.example/b)، ثم https://z.example؟"),
    ).toEqual(["https://x.example/a", "https://y.example/b", "https://z.example"]);
    expect(links("https://en.wikipedia.org/wiki/Pod_(k8s)")).toEqual([
      "https://en.wikipedia.org/wiki/Pod_(k8s)",
    ]);
  });

  it("only links web addresses", () => {
    expect(links("javascript:alert(1) data:text/html,x ftp://x.example http://")).toEqual([]);
  });

  it("loses no text", () => {
    const text = "a https://x.example, `b` https://! c";
    const shown = parseInline(text).map((p) => (p.type === "code" ? `\`${p.text}\`` : p.text));
    expect(shown.join("")).toBe(text);
  });
});
