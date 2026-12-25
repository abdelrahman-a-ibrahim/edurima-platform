// @vitest-environment node
/** Share pictures: size, joined Arabic, and texts of any shape (#443). */
import sharp from "sharp";
import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));
const { drawPicture, drawText, escapeMarkup, sharePicture, shorten } =
  await import("./share-picture");

const style = { size: 60, weight: 700, color: "#000000", width: 1000 };

describe("drawPicture", () => {
  it.each([
    ["en", { title: "Kubernetes", badge: "Live course", detail: "Starts 24 January 2027" }],
    ["ar", { title: "Kubernetes من الصفر", badge: "دورة مباشرة", detail: "تبدأ ٢٤ يناير" }],
    // Hostile and awkward texts: markup, control characters, one endless word, no spaces.
    ["en", { title: '<b>&"\u0000</span>', badge: "<", detail: "&amp;" }],
    ["en", { title: "x".repeat(400) }],
    ["ar", { title: "كلمة ".repeat(80), detail: "سطر طويل ".repeat(40) }],
  ] as const)("is a 1200×630 PNG small enough for WhatsApp (%s)", async (locale, text) => {
    const picture = await drawPicture(text, locale);
    expect(await sharp(picture).metadata()).toMatchObject({
      format: "png",
      width: 1200,
      height: 630,
    });
    expect(picture.length).toBeLessThan(300_000);
  });
});

describe("drawText", () => {
  it("joins Arabic letters", async () => {
    // The same letters kept apart by a zero-width non-joiner are wider.
    const joined = await drawText("ببببب", "ar", style);
    const apart = await drawText([..."ببببب"].join("\u200c"), "ar", style);
    expect(joined.width).toBeLessThan(apart.width * 0.8);
  });

  it("starts Arabic lines on the right, also after an English first word", async () => {
    // Two lines, the second one shorter: its empty part must be on the left.
    const { data, width, height } = await drawText("Kubernetes من الصفر إلى الإنتاج مع", "ar", {
      ...style,
      width: 640,
    });
    const half = { top: Math.round(height * 0.6), height: Math.floor(height * 0.4) };
    const alpha = async (left: number) => {
      const area = { ...half, left, width: Math.round(width * 0.15) };
      const { channels } = await sharp(await sharp(data).extract(area).toBuffer()).stats();
      return channels[3]!.max;
    };
    expect(await alpha(0)).toBe(0);
    expect(await alpha(width - Math.round(width * 0.15))).toBeGreaterThan(0);
  });
});

describe("texts", () => {
  it("never reach the renderer as markup", () => {
    expect(escapeMarkup("<i>a & b</i>\n")).toBe("&lt;i&gt;a &amp; b&lt;/i&gt; ");
  });

  it("are cut at a word", () => {
    expect(shorten("one two three", 9)).toBe("one two…");
    expect(shorten(" short ", 9)).toBe("short");
  });

  it("are drawn once", () => {
    const text = { title: "Once" };
    expect(sharePicture(text, "en")).toBe(sharePicture({ ...text }, "en"));
  });
});
