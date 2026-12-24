/** Add an organisation (#381); its agreements are written on its own page. */
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { OrganisationForm } from "@/components/admin/organisations/organisation-form";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

type Props = PageProps<"/[lang]/admin/organisations/new">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminOrganisations.new };
}

export default async function NewOrganisationPage({ params }: Props) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  const a = t.adminOrganisations;
  return (
    <div className="max-w-4xl">
      <Link href={`/${lang}/admin/organisations`} className="text-accent text-sm font-semibold">
        {a.back}
      </Link>
      <h1 className="font-display mt-2 mb-6 text-3xl font-extrabold">{a.new}</h1>
      <OrganisationForm locale={lang} t={{ adminOrganisations: a, errors: t.errors }} />
    </div>
  );
}
