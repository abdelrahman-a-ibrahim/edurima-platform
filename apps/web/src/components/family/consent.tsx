"use client";
/**
 * The guardian's agreement: the whole text, then one box that starts empty
 * (#373). `family.consentItems` is a legal text: change CONSENT_VERSION in the
 * API's `family/service.py` with it, so every record names what was agreed to.
 */
import Link from "next/link";

import type { Locale } from "@/i18n/config";

import type { FamilyText } from "./types";

export function Consent({
  locale,
  checked,
  onChange,
  t,
}: {
  locale: Locale;
  checked: boolean;
  onChange: (checked: boolean) => void;
  t: FamilyText;
}) {
  return (
    <fieldset className="border-stroke bg-surface-2/60 rounded-2xl border-2 p-4">
      <legend className="px-1 text-sm font-semibold">{t.family.consentTitle}</legend>
      <ul className="flex list-disc flex-col gap-2 ps-5 text-sm">
        {t.family.consentItems.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <Link href={`/${locale}/legal/young`} className="text-accent underline" target="_blank">
          {t.family.safetyLink}
        </Link>
        <Link href={`/${locale}/legal/privacy`} className="text-accent underline" target="_blank">
          {t.family.privacyLink}
        </Link>
      </p>
      <label className="mt-4 flex items-start gap-3 text-sm font-semibold">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          className="accent-accent mt-0.5 size-4 shrink-0"
        />
        <span>{t.family.consentAgree}</span>
      </label>
    </fieldset>
  );
}
