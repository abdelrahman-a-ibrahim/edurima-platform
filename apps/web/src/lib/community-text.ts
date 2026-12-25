/**
 * Reads the plain text of a post or comment (#360). Members write no HTML: three
 * backticks make a code block, one backtick makes inline code, and web
 * addresses become links. The result is data; React escapes all of it.
 */

/** A part of a line. */
export type Inline = { type: "text" | "code" | "link"; text: string };
/** A paragraph (with its line breaks), or a code block. */
export type Block = { type: "paragraph"; parts: Inline[] } | { type: "code"; text: string };

const FENCE = /^\s*```/;
// Inline code first, so an address inside backticks stays code. Only http(s): never javascript:.
const INLINE = /`([^`\n]+)`|(https?:\/\/[^\s<>"'`]+)/gi;
const TRAILING = /[.,;:!?»،؛؟*_]+$/;

/** Cut punctuation that belongs to the sentence, not to the address. */
function trimLink(url: string): string {
  let link = url.replace(TRAILING, "");
  // "(see https://x.example/a)" ends before the bracket; ".../Pod_(k8s)" keeps it.
  while (link.endsWith(")") && link.split(")").length > link.split("(").length) {
    link = link.slice(0, -1).replace(TRAILING, "");
  }
  return link;
}

/** Split one paragraph into text, inline code and links. */
export function parseInline(text: string): Inline[] {
  const parts: Inline[] = [];
  let from = 0;
  for (const match of text.matchAll(INLINE)) {
    const at = match.index;
    const link = match[2] ? trimLink(match[2]) : "";
    // Nothing useful left of the address, e.g. "https://!".
    if (match[2] && !URL.canParse(link)) continue;
    if (at > from) parts.push({ type: "text", text: text.slice(from, at) });
    parts.push(match[1] ? { type: "code", text: match[1] } : { type: "link", text: link });
    from = at + (match[1] ? match[0].length : link.length);
  }
  if (from < text.length) parts.push({ type: "text", text: text.slice(from) });
  return parts;
}

/** Split a whole text into paragraphs and code blocks. */
export function parseText(body: string): Block[] {
  const blocks: Block[] = [];
  let lines: string[] = [];

  /** Close the paragraph being read. */
  function endParagraph() {
    const text = lines.join("\n").trim();
    if (text) blocks.push({ type: "paragraph", parts: parseInline(text) });
    lines = [];
  }

  const all = body.replaceAll("\r\n", "\n").split("\n");
  for (let i = 0; i < all.length; i++) {
    const line = all[i]!;
    if (FENCE.test(line)) {
      endParagraph();
      // Up to the closing fence, or to the end when it is missing.
      const start = ++i;
      while (i < all.length && !FENCE.test(all[i]!)) i++;
      const code = all.slice(start, i).join("\n");
      if (code.trim()) blocks.push({ type: "code", text: code });
    } else if (line.trim() === "") endParagraph();
    else lines.push(line);
  }
  endParagraph();
  return blocks;
}
