/**
 * Draws the picture that WhatsApp, LinkedIn and Facebook show under a shared
 * link (#443): the logo, what the page is, its title and one more line.
 *
 * It uses sharp, which Next.js already ships for images. Its text renderer
 * joins Arabic letters and orders mixed Arabic and English lines correctly;
 * the usual choice for this job, next/og, supports neither.
 */
import "server-only";

import path from "node:path";

import sharp, { type OverlayOptions } from "sharp";

import { dir, type Locale } from "@/i18n/config";

/** The size every network asks for. */
export const PICTURE_WIDTH = 1200;
export const PICTURE_HEIGHT = 630;

/** The words on a picture, already in the page's language. */
export type PictureText = { title: string; badge?: string; detail?: string };

// Font, logo and font settings. The server starts in apps/web, also in the image.
const FILES = path.join(process.cwd(), "src/share-picture");
const FONT = path.join(FILES, "ReadexPro.ttf");
const LOGO = path.join(FILES, "logo.png");
const CUBES = path.join(process.cwd(), "public/brand/email-blocks.png");
// Without this the text renderer looks for system settings and logs an error.
process.env.FONTCONFIG_FILE ??= path.join(FILES, "fonts.conf");

// Colours of the light theme (globals.css).
const PAGE = "#f8faff";
const INK = "#00132f";
const MUTED = "#425973";

// Space around the picture, and the width of the column of words.
const MARGIN = 72;
const COLUMN = 700;
// Title sizes, largest first: the first one that fits is used.
const TITLE_SIZES = [76, 66, 58, 50, 44];
const TITLE_HEIGHT = 262;
/** Longest title drawn; the rest of it becomes "…". */
const TITLE_LENGTH = 110;

type Piece = { data: Buffer; width: number; height: number };

/** Text for the renderer's markup: no tags from admins, no control characters. */
export function escapeMarkup(text: string): string {
  return text
    .replace(/[\u0000-\u001f\u007f]+/g, " ")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

/** Cut a long text at a word and add "…". */
export function shorten(text: string, length: number): string {
  const clean = text.trim();
  if (clean.length <= length) return clean;
  const cut = clean.slice(0, length);
  const lastSpace = cut.lastIndexOf(" ");
  return `${(lastSpace > 0 ? cut.slice(0, lastSpace) : cut).trimEnd()}…`;
}

/** Draw wrapped text; the result is only as large as the words. */
export async function drawText(
  text: string,
  locale: Locale,
  style: { size: number; weight: number; color: string; width: number },
): Promise<Piece> {
  // An Arabic title may start with an English word ("Kubernetes من الصفر"): the
  // invisible right-to-left mark keeps the line an Arabic one.
  const mark = dir(locale) === "rtl" ? "\u200f" : "\u200e";
  const { data, info } = await sharp({
    text: {
      text: `<span foreground="${style.color}" weight="${style.weight}">${mark}${escapeMarkup(text)}</span>`,
      font: `Readex Pro ${style.size}`,
      fontfile: FONT,
      width: style.width,
      // "left" is the start of the line: the renderer mirrors it for Arabic.
      align: "left",
      wrap: "word-char",
      rgba: true,
      dpi: 72,
    },
  })
    .png()
    .toBuffer({ resolveWithObject: true });
  return { data, width: info.width, height: info.height };
}

/** The title in the largest size that fits its space. */
async function drawTitle(title: string, locale: Locale): Promise<Piece> {
  const text = shorten(title, TITLE_LENGTH);
  let piece: Piece | undefined;
  for (const size of TITLE_SIZES) {
    piece = await drawText(text, locale, { size, weight: 700, color: INK, width: COLUMN });
    if (piece.height <= TITLE_HEIGHT && piece.width <= COLUMN) return piece;
  }
  // Even the smallest is too tall (very long words): scale it down.
  const { data, info } = await sharp(piece!.data)
    .resize({ width: COLUMN, height: TITLE_HEIGHT, fit: "inside" })
    .png()
    .toBuffer({ resolveWithObject: true });
  return { data, width: info.width, height: info.height };
}

/** Blueprint grid and the strip in the slogan's colours. */
function background(): Buffer {
  const third = PICTURE_WIDTH / 3;
  return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${PICTURE_WIDTH}" height="${PICTURE_HEIGHT}">
  <defs><pattern id="g" width="40" height="40" patternUnits="userSpaceOnUse">
    <path d="M40 0H0V40" fill="none" stroke="#0956ff" stroke-opacity=".09" stroke-width="2"/></pattern></defs>
  <rect width="100%" height="100%" fill="${PAGE}"/><rect width="100%" height="100%" fill="url(#g)"/>
  ${["#174f7c", "#0956ff", "#007d7d"]
    .map((c, i) => `<rect x="${i * third}" y="614" width="${third}" height="16" fill="${c}"/>`)
    .join("")}
</svg>`);
}

/** Draw one picture as a PNG. */
export async function drawPicture(text: PictureText, locale: Locale): Promise<Buffer> {
  const rtl = dir(locale) === "rtl";
  /** Left edge of a piece that starts `inset` from the side where reading starts. */
  const start = (width: number, inset = 0) =>
    Math.round(rtl ? PICTURE_WIDTH - MARGIN - inset - width : MARGIN + inset);

  const [logo, cubes, badge, title, detail] = await Promise.all([
    sharp(LOGO).resize({ height: 76 }).png().toBuffer({ resolveWithObject: true }),
    // The drawing has wide empty margins: cut them off first.
    sharp(CUBES).trim().resize({ width: 330 }).png().toBuffer({ resolveWithObject: true }),
    text.badge
      ? drawText(text.badge, locale, { size: 26, weight: 600, color: "#ffffff", width: COLUMN })
      : null,
    drawTitle(text.title, locale),
    text.detail
      ? drawText(shorten(text.detail, 90), locale, {
          size: 32,
          weight: 500,
          color: MUTED,
          width: COLUMN,
        })
      : null,
  ]);

  const layers: OverlayOptions[] = [
    { input: logo.data, left: start(logo.info.width), top: 56 },
    // The cubes stand on the other side, in the middle of the height.
    {
      input: cubes.data,
      left: rtl ? 56 : PICTURE_WIDTH - 56 - cubes.info.width,
      top: Math.round((PICTURE_HEIGHT - cubes.info.height) / 2),
    },
  ];

  // Words: badge, title and detail as one block, in the middle of the space under the logo.
  const badgeHeight = 52;
  const height = (badge ? badgeHeight + 28 : 0) + title.height + (detail ? 28 + detail.height : 0);
  let top = Math.round(160 + Math.max(0, 430 - height) / 2);
  if (badge) {
    const width = badge.width + 44;
    layers.push(
      {
        input: Buffer.from(
          `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${badgeHeight}"><rect width="${width}" height="${badgeHeight}" rx="${badgeHeight / 2}" fill="${INK}"/></svg>`,
        ),
        left: start(width),
        top,
      },
      {
        input: badge.data,
        left: start(badge.width, 22),
        top: top + Math.round((badgeHeight - badge.height) / 2),
      },
    );
    top += badgeHeight + 28;
  }
  layers.push({ input: title.data, left: start(title.width), top });
  top += title.height + 28;
  if (detail) layers.push({ input: detail.data, left: start(detail.width), top });

  // Few colours, so a palette keeps the file far below what WhatsApp accepts (300 KB).
  return sharp(background()).composite(layers).png({ palette: true, quality: 90 }).toBuffer();
}

// Pictures already drawn, by their words: links are opened many times in a row.
// Bounded, because titles and dates change while the server runs.
const DRAWN_MAX = 100;
const drawn = new Map<string, Promise<Buffer>>();

/** The picture for these words, drawn once. */
export function sharePicture(text: PictureText, locale: Locale): Promise<Buffer> {
  const key = JSON.stringify([locale, text.title, text.badge, text.detail]);
  const known = drawn.get(key);
  if (known) return known;
  const picture = drawPicture(text, locale);
  drawn.set(key, picture);
  // A failure must not stay: the next visitor tries again.
  picture.catch(() => drawn.delete(key));
  // Forget the oldest one.
  if (drawn.size > DRAWN_MAX) drawn.delete(drawn.keys().next().value!);
  return picture;
}
