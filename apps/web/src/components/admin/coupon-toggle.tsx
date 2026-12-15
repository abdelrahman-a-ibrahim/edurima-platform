"use client";
/** Switch a coupon on or off (#115); used coupons are never deleted. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { api, withRefresh } from "@/lib/api/client";

export function CouponToggle({
  couponId,
  active,
  onLabel,
  offLabel,
}: {
  couponId: string;
  active: boolean;
  onLabel: string;
  offLabel: string;
}) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  // Flip the switch, then reload the list.
  async function flip() {
    setBusy(true);
    const { response } = await withRefresh(() =>
      api.PATCH("/admin/coupons/{coupon_id}", {
        params: { path: { coupon_id: couponId } },
        body: { is_active: !active },
      }),
    );
    setBusy(false);
    if (response.ok) router.refresh();
  }

  return (
    <Button type="button" variant={active ? "ghost" : "secondary"} disabled={busy} onClick={flip}>
      {active ? offLabel : onLabel}
    </Button>
  );
}
