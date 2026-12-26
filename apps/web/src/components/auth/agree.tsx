/** The sentence about the terms and the privacy policy, for every way to open an account (#486). */
import { AgreementText } from "@/components/legal/agreement";
import type { Locale } from "@/i18n/config";

import type { AuthText } from "./types";

export function AccountAgreement({
  locale,
  text = "agree",
  t,
}: {
  locale: Locale;
  /** Which sentence: next to a box, or under the Google button. */
  text?: "agree" | "googleAgree";
  t: Pick<AuthText, "auth">;
}) {
  return (
    <AgreementText
      template={t.auth[text]}
      locale={locale}
      links={{
        terms: { doc: "terms", label: t.auth.termsLink },
        privacy: { doc: "privacy", label: t.auth.privacyLink },
      }}
    />
  );
}
