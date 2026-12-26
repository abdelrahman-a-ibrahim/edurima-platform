"use client";
/**
 * Finishes "tell me when it opens" for somebody who had to sign up first (#454).
 * My learning is the first page after that, so the wish is settled and shown here.
 */
import { useEffect, useState } from "react";

import { CheckIcon } from "@/components/icons";
import { api, withRefresh } from "@/lib/api/client";
import { interpolate } from "@/lib/format";
import { type LaunchProduct, takeWish } from "@/lib/launch";

export function PendingLaunchAlert({
  t,
}: {
  t: { onNamed: string; names: Record<LaunchProduct, string> };
}) {
  const [settled, setSettled] = useState<LaunchProduct | null>(null);

  useEffect(() => {
    const product = takeWish();
    if (!product) return;
    withRefresh(() =>
      api.PUT("/me/launch-alerts/{product}", { params: { path: { product } } }),
    ).then(
      ({ response }) => response.ok && setSettled(product),
      // Not reachable: they can still press the button on the page itself.
      () => undefined,
    );
  }, []);

  if (!settled) return null;
  return (
    <p
      role="status"
      className="border-stroke bg-surface mb-6 flex items-center gap-2 rounded-2xl border-2 px-4 py-3 font-semibold"
    >
      <CheckIcon className="text-teal-ink shrink-0" />
      {interpolate(t.onNamed, { name: t.names[settled] })}
    </p>
  );
}
