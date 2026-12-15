/**
 * Admin data for Server Components (#114). Forwards the admin's cookies, so
 * call inside <Suspense>; the API enforces the admin role on every call.
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import type { Loaded } from "./catalog";

export type AdminOrder = components["schemas"]["AdminOrderOut"];
export const ORDER_STATUSES = ["pending", "paid", "expired", "failed", "refunded"] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];

/** Narrow a ?status= value to a known order status (default: the pending queue). */
export function orderStatus(value: string | string[] | undefined): OrderStatus {
  return (ORDER_STATUSES as readonly string[]).includes(String(value))
    ? (value as OrderStatus)
    : "pending";
}

/** Orders in one status (pending: oldest first; others: newest first). */
export async function listOrders(status: OrderStatus): Promise<Loaded<AdminOrder[]>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/admin/orders", {
      params: { query: { status, limit: 100 } },
    });
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
