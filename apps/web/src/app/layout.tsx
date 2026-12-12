/**
 * Root layout: wraps every page with the <html> and <body> elements,
 * global styles and fonts. Language and direction (EN/AR, RTL) move here in #83.
 */
import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

// Latin fonts, self-hosted by next/font at build time (no runtime request to Google).
const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Default metadata for every page; individual pages override title and description.
export const metadata: Metadata = {
  title: "Edurima",
  description: "Learn AI, Cloud, DevOps and Infrastructure from real production experience.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">{children}</body>
    </html>
  );
}
