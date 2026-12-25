/**
 * "This page isn't here", inside the site's own header and footer. It shows for
 * an address that doesn't exist and for anything the visitor may not see: the
 * API answers both the same way, so the text can't tell them apart either.
 *
 * Next gives this file no params. The texts of both languages go to a client
 * component, which knows the language from the address.
 */
import { NotFoundMessage } from "@/components/not-found-message";
import { getDictionary } from "@/i18n/get-dictionary";

export default async function NotFound() {
  const [ar, en] = await Promise.all([getDictionary("ar"), getDictionary("en")]);
  return <NotFoundMessage texts={{ ar: ar.notFound, en: en.notFound }} />;
}
