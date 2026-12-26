"use client";
/**
 * "Tell me when it opens" (#454), on every page that isn't open yet.
 *
 * Uses the visitor's account, so there is no address to type or confirm. The
 * state loads in the browser: only the browser can refresh the access cookie.
 */
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { CheckIcon } from "@/components/icons";
import { Button, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import { type LaunchProduct, rememberWish, takeWish } from "@/lib/launch";

// "never": students aged 9 to 17 and accounts without an address can't ask.
type View = "loading" | "anonymous" | "on" | "off" | "never";

/** Ask for the email, or take the request back. */
function send(product: LaunchProduct, on: boolean) {
  const params = { params: { path: { product } } };
  return withRefresh(() =>
    on
      ? api.PUT("/me/launch-alerts/{product}", params)
      : api.DELETE("/me/launch-alerts/{product}", params),
  );
}

export function LaunchAlert({
  product,
  path,
  locale,
  t,
  className,
}: {
  product: LaunchProduct;
  /** This page, to come back to after logging in. */
  path: string;
  locale: Locale;
  t: Pick<Dictionary, "launch" | "errors">;
  className?: string;
}) {
  const l = t.launch;
  const [view, setView] = useState<View>("loading");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Load once; 401 after a refresh attempt means logged out.
  useEffect(() => {
    let active = true;
    async function load() {
      const { data, response } = await withRefresh(() => api.GET("/me/launch-alerts"));
      if (response.status === 401) return "anonymous";
      if (!data?.can_ask) return "never";
      if (data.products.includes(product)) return "on";
      // Back from logging in: finish what they asked for before.
      if (takeWish() === product) return (await send(product, true)).response.ok ? "on" : "off";
      return "off";
    }
    load().then(
      (next) => active && setView(next),
      () => active && setView("off"),
    );
    return () => {
      active = false;
    };
  }, [product]);

  async function change(on: boolean) {
    setBusy(true);
    setProblem(null);
    const { error, response } = await send(product, on);
    setBusy(false);
    if (response.status === 401) setView("anonymous");
    else if (response.ok) setView(on ? "on" : "off");
    else setProblem((error as Problem) ?? {});
  }

  if (view === "never") return null;
  // Placeholder with the button's height, so the page doesn't jump.
  if (view === "loading") {
    return <div className="bg-surface-2 h-12 w-56 animate-pulse rounded-xl" aria-hidden />;
  }
  return (
    <div className={cn("flex flex-col items-start gap-2", className)}>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {view === "anonymous" ? (
        <>
          <Link
            href={`/${locale}/login?next=${encodeURIComponent(path)}`}
            onClick={() => rememberWish(product)}
            className={buttonClass("primary")}
          >
            {l.ask}
          </Link>
          <p className="text-ink-muted text-sm">{l.askNote}</p>
        </>
      ) : view === "on" ? (
        <>
          <p role="status" className="flex items-center gap-2 font-semibold">
            <CheckIcon className="text-teal-ink shrink-0" />
            {l.on}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => change(false)}
            className="text-ink-muted hover:text-ink text-sm underline"
          >
            {l.off}
          </button>
        </>
      ) : (
        <Button disabled={busy} onClick={() => change(true)}>
          {l.ask}
        </Button>
      )}
    </div>
  );
}
