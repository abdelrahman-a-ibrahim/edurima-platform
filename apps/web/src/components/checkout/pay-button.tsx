"use client";
/**
 * Opens the payment provider's page for a pending order (Paymob, #101).
 * The API returns the same page every time, so clicking again is safe.
 */
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { openPaymentPage } from "@/lib/payment";

type Props = { orderId: string; locale: Locale; t: Pick<Dictionary, "checkout" | "errors"> };

export function PayButton({ orderId, locale, t }: Props) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  // Stays busy on success: the browser is already leaving this page.
  async function pay() {
    setBusy(true);
    setProblem(null);
    const failed = await openPaymentPage(orderId, locale);
    if (failed) {
      setProblem(failed);
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col items-start gap-3">
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Button type="button" onClick={pay} disabled={busy}>
        {t.checkout.continuePayment}
      </Button>
    </div>
  );
}
