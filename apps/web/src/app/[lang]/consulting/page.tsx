/**
 * For teams (consulting and training) page. Not launched yet (see config/features.ts), so it shows the
 * under-construction view; the real page replaces it at launch.
 */
import { notFound } from "next/navigation";

import { UnderConstruction } from "@/components/catalog/under-construction";
import { isLocale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function Page({ params }: PageProps<"/[lang]/consulting">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <section className="mx-auto w-full max-w-4xl px-4 py-14">
      <UnderConstruction
        locale={lang}
        t={t}
        name={t.products.consulting.name}
        description={t.products.consulting.body}
      />
    </section>
  );
}
