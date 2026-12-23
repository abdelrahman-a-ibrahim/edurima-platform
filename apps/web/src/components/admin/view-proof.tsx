"use client";
/**
 * Opens a student's payment screenshot in a new tab (#152). The link is signed
 * when the admin clicks and works for a few minutes only, so it is never part
 * of the page. Screenshots that are not scanned yet cannot be opened.
 */
import { useState } from "react";

import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";

type Props = {
  orderId: string;
  status: string | null;
  t: Pick<Dictionary, "adminOrders">;
};

export function ViewProof({ orderId, status, t }: Props) {
  const [failed, setFailed] = useState(false);
  const a = t.adminOrders;

  async function open() {
    setFailed(false);
    // Open the tab during the click, or the browser blocks it as a pop-up.
    const tab = window.open("", "_blank");
    const { data } = await withRefresh(() =>
      api.GET("/admin/orders/{order_id}/payment-proof", {
        params: { path: { order_id: orderId } },
      }),
    );
    if (data && tab) {
      // The storage page must not be able to reach back into the admin panel.
      tab.opener = null;
      tab.location.replace(data.url);
    } else {
      tab?.close();
      setFailed(true);
    }
  }

  if (status === null) return <span className="text-ink-muted">{a.proofNone}</span>;
  if (status === "scanning") return <span>{a.proofScanning}</span>;
  if (status !== "clean") return <span className="text-danger">{a.proofRejected}</span>;
  return (
    <>
      <Button type="button" variant="secondary" onClick={open}>
        {a.proofView}
      </Button>
      {failed && (
        <span role="alert" className="text-danger mt-1 block">
          {a.proofFailed}
        </span>
      )}
    </>
  );
}
