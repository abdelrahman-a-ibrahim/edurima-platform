/**
 * Join button for one lecture. The API decides when joining is possible
 * (`join_available`, opens shortly before the start and stays open until the
 * instructor ends the lecture); otherwise a disabled pill says why.
 */
import { buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { MySession } from "@/lib/learning";

export function JoinButton({
  session,
  locale,
  t,
  big = false,
}: {
  session: MySession;
  locale: Locale;
  t: Pick<Dictionary, "learning">;
  big?: boolean;
}) {
  if (session.join_available) {
    return (
      // A plain link: only a full page load allows the camera there (lib/csp.ts).
      // The big version sits on the blue "next lecture" card, so it is white.
      <a
        href={`/${locale}/live/${session.id}`}
        className={buttonClass(big ? "secondary" : "primary", big ? "px-8 py-3 text-lg" : "")}
      >
        {t.learning.join}
      </a>
    );
  }
  const reason =
    session.join_reason === "ended"
      ? t.learning.ended
      : session.join_reason === "cancelled"
        ? t.learning.cancelled
        : t.learning.joinSoon;
  return (
    <span
      aria-disabled
      // The sentence takes two lines on the smallest phones instead of pushing the page wide.
      className={buttonClass(
        "pill",
        "cursor-default text-center text-sm whitespace-normal! opacity-70",
      )}
    >
      {reason}
    </span>
  );
}
