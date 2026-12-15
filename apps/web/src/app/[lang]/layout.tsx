/**
 * Root layout for every localised page (/ar/..., /en/...).
 *
 * Sets <html lang dir>, loads fonts (Latin from next/font/google, Arabic from the
 * bundled Noto Sans Arabic file), applies the saved theme before paint, and
 * renders the shared header and footer.
 */
import "../globals.css";

import type { Metadata } from "next";
import { Bricolage_Grotesque, Geist, Readex_Pro } from "next/font/google";
import localFont from "next/font/local";
import { notFound } from "next/navigation";

import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { themeBootScript } from "@/components/theme-toggle";
import { dir, isLocale, locales } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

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

// Both locales are known at build time, so every page can be prerendered.
export function generateStaticParams() {
  return locales.map((lang) => ({ lang }));
}

// Localised default title and description (pages override them).
export async function generateMetadata({ params }: LayoutProps<"/[lang]">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  const t = await getDictionary(lang);
  return {
    title: { default: t.meta.title, template: `%s · ${t.brand.name}` },
    description: t.meta.description,
    alternates: { languages: { ar: "/ar", en: "/en" } },
  };
}

export default async function RootLayout({ children, params }: LayoutProps<"/[lang]">) {
  const { lang } = await params;
  // Unknown locale segments (e.g. /fr) are 404s.
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);

  return (
    <html
      lang={lang}
      dir={dir(lang)}
      className={`${latin.variable} ${arabic.variable} ${displayLatin.variable} ${displayArabic.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        {/* Apply the saved dark/light theme before the first paint. */}
        <script dangerouslySetInnerHTML={{ __html: themeBootScript }} />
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
