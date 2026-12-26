/**
 * "Continue with Google" (#82), above the login and sign-up forms.
 *
 * A Server Component: it asks the API whether Google sign-in is configured and
 * renders nothing when it is off. The button is a plain link, because the whole
 * browser travels to Google and back. When the API refuses the sign-in it
 * returns here with `?google=<code>`, and the reason is shown above the button.
 */
import { Alert } from "@/components/forms/alert";
import { buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { publicApi } from "@/lib/api/server";
import { safeNext } from "@/lib/format";
import { googleProblem, googleStartUrl } from "@/lib/google-sign-in";
import { publicApiUrl } from "@/lib/runtime-config";

import { AccountAgreement } from "./agree";

/** True when the API offers Google sign-in; false when it can't be reached. */
async function googleEnabled(): Promise<boolean> {
  try {
    return (await publicApi.GET("/auth/methods")).data?.google ?? false;
  } catch {
    return false;
  }
}

/** Google's "G", in its brand colours as their guidelines require. */
function GoogleMark() {
  return (
    <svg viewBox="0 0 48 48" className="size-5" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}

export async function GoogleSignIn({
  locale,
  t,
  query,
}: {
  locale: Locale;
  t: Pick<Dictionary, "auth" | "errors">;
  query: { [key: string]: string | string[] | undefined };
}) {
  if (!(await googleEnabled())) return null;
  const next = typeof query.next === "string" ? safeNext(query.next, locale, "") : "";
  const problem = googleProblem(query.google);
  const href = (signOutOldest = false) =>
    googleStartUrl(publicApiUrl(), { locale, next, signOutOldest });

  return (
    <div className="mb-6 flex flex-col gap-4">
      {problem && (
        <Alert tone="error">
          <p>{t.errors[problem]}</p>
          {problem === "device_limit" && (
            <a href={href(true)} className="mt-2 block font-semibold underline">
              {t.auth.signOutOldest}
            </a>
          )}
        </Alert>
      )}
      <a href={href()} className={buttonClass("secondary")}>
        <GoogleMark />
        {t.auth.googleContinue}
      </a>
      {/* The first time opens an account, also from the login page (#486). */}
      <p className="text-ink-muted -mt-2 text-xs">
        <AccountAgreement locale={locale} text="googleAgree" t={t} />
      </p>
      {/* Divider between Google and the email form. */}
      <div className="text-ink-muted flex items-center gap-3 text-sm">
        <span className="border-stroke h-0 flex-1 border-t" />
        {t.auth.or}
        <span className="border-stroke h-0 flex-1 border-t" />
      </div>
    </div>
  );
}
