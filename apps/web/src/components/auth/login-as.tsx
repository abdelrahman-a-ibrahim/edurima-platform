/** "Student" or "Instructor", at the top of the login page (#482). Links, so they work without JavaScript. */
import Link from "next/link";

import type { Locale } from "@/i18n/config";
import { cn } from "@/lib/cn";
import type { LoginSide } from "@/lib/login-side";

import type { AuthText } from "./types";

export function LoginAs({
  locale,
  side,
  next,
  t,
}: {
  locale: Locale;
  side: LoginSide;
  /** Where they were going; changing the side keeps it. */
  next: string | string[] | undefined;
  t: AuthText;
}) {
  const keep = typeof next === "string" ? `&next=${encodeURIComponent(next)}` : "";
  const sides = [
    { key: "student", label: t.auth.asStudent },
    { key: "instructor", label: t.auth.asInstructor },
  ] as const;
  return (
    <nav aria-label={t.auth.loginAs} className="mb-6">
      <p className="mb-2 text-sm font-semibold">{t.auth.loginAs}</p>
      <div className="border-ink bg-surface-2 grid grid-cols-2 gap-1 rounded-xl border-2 p-1">
        {sides.map(({ key, label }) => (
          <Link
            key={key}
            href={`/${locale}/login?as=${key}${keep}`}
            replace
            scroll={false}
            aria-current={side === key ? "page" : undefined}
            className={cn(
              "rounded-lg px-3 py-2 text-center font-semibold transition",
              side === key ? "bg-accent text-accent-ink" : "text-ink-muted hover:text-ink",
            )}
          >
            {label}
          </Link>
        ))}
      </div>
    </nav>
  );
}
