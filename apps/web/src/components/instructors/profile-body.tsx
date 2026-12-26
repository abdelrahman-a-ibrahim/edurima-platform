/** The words of a profile: paragraphs and links (#466). For visitors and for admins. */
import { ArrowOutIcon } from "@/components/icons";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { components } from "@/lib/api/schema";

type Text = Pick<components["schemas"]["ProfileText"], "bio_en" | "bio_ar"> & {
  links?: components["schemas"]["Link"][];
};

export function ProfileBody({
  text,
  locale,
  t,
}: {
  text: Text;
  locale: Locale;
  t: Dictionary["instructors"];
}) {
  const links = text.links ?? [];
  return (
    <>
      <p dir="auto" className="max-w-2xl [overflow-wrap:anywhere] whitespace-pre-line">
        {locale === "ar" ? text.bio_ar : text.bio_en}
      </p>
      {links.length > 0 && (
        <ul className="flex flex-wrap gap-x-5 gap-y-2">
          {links.map((link) => (
            <li key={link.url}>
              <a
                href={link.url}
                target="_blank"
                // We don't vouch for other sites, and they needn't know our page.
                rel="noopener noreferrer nofollow"
                className="text-accent inline-flex items-center gap-1 font-semibold"
              >
                {t.links[link.kind]}
                <ArrowOutIcon />
              </a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
