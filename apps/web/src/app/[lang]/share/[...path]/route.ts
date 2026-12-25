/**
 * The picture of a shared link (#443): /en/share/courses/live/<slug>.png is the
 * picture of the page /en/courses/live/<slug>.
 *
 * Only pages that exist have one, and the words come from the page itself,
 * never from the address: nobody can make our site draw their own text.
 */
import { isLocale } from "@/i18n/config";
import { pageInfo, pictureOf } from "@/lib/page-info";
import { sharePicture } from "@/lib/share-picture";

export async function GET(_request: Request, ctx: RouteContext<"/[lang]/share/[...path]">) {
  const { lang, path } = await ctx.params;
  const page = pictureOf(path);
  const info = page !== null && isLocale(lang) ? await pageInfo(page, lang) : null;
  if (!info || !isLocale(lang)) {
    // Not remembered: a course may be published a minute later.
    return new Response(null, { status: 404, headers: { "Cache-Control": "no-store" } });
  }
  const picture = await sharePicture({ title: info.title, ...info.picture }, lang);
  return new Response(new Uint8Array(picture), {
    headers: {
      "Content-Type": "image/png",
      // An hour: a new start date shows soon, and a popular link costs one drawing.
      "Cache-Control": "public, max-age=3600",
    },
  });
}
