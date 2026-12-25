/** Sends the browser to the payment provider's page of an order (Paymob, #101). */
import type { Locale } from "@/i18n/config";

import { api, withRefresh } from "./api/client";
import type { Problem } from "./api/errors";

/** Leaves this page on success; otherwise returns what went wrong. */
export async function openPaymentPage(orderId: string, locale: Locale): Promise<Problem | null> {
  try {
    const { data, error } = await withRefresh(() =>
      api.POST("/orders/{order_id}/pay", {
        params: { path: { order_id: orderId } },
        // Paymob sends the student back to this language.
        body: { locale },
      }),
    );
    if (!data?.redirect_url) return (error as Problem | undefined) ?? {};
    window.location.assign(data.redirect_url);
    return null;
  } catch {
    // The API can't be reached at all.
    return { code: "network" };
  }
}
