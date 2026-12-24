/** The old "For teams" address (#32): it is now the page for companies (#380). */
import { notFound, permanentRedirect } from "next/navigation";

import { isLocale } from "@/i18n/config";

export default async function Page({ params }: PageProps<"/[lang]/consulting">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  permanentRedirect(`/${lang}/institutions/companies`);
}
