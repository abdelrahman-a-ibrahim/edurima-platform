/**
 * Root layout for every localised page (/ar/..., /en/...).
 *
 * Sets <html lang dir>, loads fonts (Latin from next/font/google, Arabic from the
 * bundled Noto Sans Arabic file), applies the saved theme before paint, and
 * renders the shared header and footer. Pages render per request so the
 * Content-Security-Policy nonce reaches every script (#120).
 */
import "../globals.css";

import type { Metadata } from "next";
import { Bricolage_Grotesque, Geist, Readex_Pro } from "next/font/google";
import localFont from "next/font/local";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { connection } from "next/server";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { dir, isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { pictureUrl } from "@/lib/page-info";
import { publicApiUrl, siteUrl } from "@/lib/runtime-config";
import { themeBootScript } from "@/lib/theme";

// Fonts are self-hosted by Next at build time (no runtime requests to Google).
// Body (Latin): Geist. Headings: Bricolage Grotesque (Latin), Readex Pro (Arabic).
const latin = Geist({ variable: "--font-latin", subsets: ["latin"] });
const displayLatin = Bricolage_Grotesque({ variable: "--font-display-latin", subsets: ["latin"] });
const displayArabic = Readex_Pro({
  variable: "--font-display-arabic",
  subsets: ["arabic", "latin"],
});

// Arabic font bundled in the repo (license: src/fonts/NotoSansArabic-OFL.txt).
const arabic = localFont({
  src: "../../fonts/NotoSansArabic.ttf",
  variable: "--font-noto-arabic",
  display: "swap",
});

// General title, description and picture. Public pages have their own (lib/page-info.ts).
export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return {
    title: { default: t.meta.title, template: `%s · ${t.brand.name}` },
    description: t.meta.description,
    // Addresses in <head> must be complete, with this environment's own host.
    metadataBase: new URL(siteUrl()),
    openGraph: {
      type: "website",
      siteName: t.brand.name,
      images: [{ url: pictureUrl("", lang), width: 1200, height: 630, alt: t.brand.name }],
    },
    twitter: { card: "summary_large_image" },
  };
}

export default async function RootLayout({ children, params }: LayoutProps<"/[lang]">) {
  // Render per request: the proxy's CSP nonce must be stamped on every script,
  // which a page prerendered at build time can't have (#120).
  await connection();
  // The proxy's nonce, for our own inline script (Next stamps its scripts itself).
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  const { lang } = await params;
  // Unknown locale segments (e.g. /fr) are 404s.
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);

  return (
    <html
      lang={lang}
      dir={dir(lang)}
      // The browser API client reads its origin from here (runtime config, #58).
      data-api-url={publicApiUrl()}
      className={`${latin.variable} ${arabic.variable} ${displayLatin.variable} ${displayArabic.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        {/* Apply the saved dark/light theme before the first paint. */}
        <script nonce={nonce} dangerouslySetInnerHTML={{ __html: themeBootScript }} />
      </head>
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="focus:bg-surface sr-only focus:not-sr-only focus:absolute focus:start-2 focus:top-2 focus:rounded focus:p-2"
        >
          {t.nav.skipToContent}
        </a>
        <SiteHeader locale={lang} t={t} />
        <main id="main" className="flex flex-1 flex-col">
          {children}
        </main>
        <SiteFooter locale={lang} t={t} />
      </body>
    </html>
  );
}
