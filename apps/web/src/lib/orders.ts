/**
 * The visitor's own orders, for Server Components (#104).
 *
 * Forwards the visitor's cookies (request-time data): call inside <Suspense>.
 * Other people's orders come back as 404 from the API, i.e. "missing".
 */
import "server-only";

import type { components } from "./api/schema";
import { userApi } from "./api/server";
import type { Loaded } from "./catalog";

export type Order = components["schemas"]["OrderOut"];

/** Load one of the visitor's orders. */
export async function getOrder(id: string): Promise<Loaded<Order>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/orders/{order_id}", {
      params: { path: { order_id: id } },
    });
    // 404: not theirs or doesn't exist; 422: not a valid id. Both look missing.
    if (response.status === 404 || response.status === 422) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

export type RefundView = components["schemas"]["OrderRefundViewOut"];

/** The refund policy for one of the visitor's orders, and their last request (#487). */
export async function getRefundView(id: string): Promise<RefundView | null> {
  try {
    const client = await userApi();
    const { data } = await client.GET("/orders/{order_id}/refund-request", {
      params: { path: { order_id: id } },
    });
    return data ?? null;
  } catch {
    return null;
  }
}

/** Orders on one page of "My payments". */
export const PAGE = 20;
export type MyOrder = components["schemas"]["MyOrderOut"];

/** One page of the visitor's orders, newest first (#444), and whether older ones follow. */
export async function getMyOrders(
  before?: string,
): Promise<Loaded<{ orders: MyOrder[]; more: boolean }>> {
  try {
    const client = await userApi();
    // One more than the page shows tells whether there is a next page.
    const { data, response } = await client.GET("/me/orders", {
      params: { query: { before, limit: PAGE + 1 } },
    });
    // 422: somebody changed the address by hand.
    if (response.status === 422) return { ok: false, reason: "missing" };
    if (!response.ok || !data) return { ok: false, reason: "unavailable" };
    return { ok: true, data: { orders: data.slice(0, PAGE), more: data.length > PAGE } };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Short order number people can read out to support (end of the id). */
export function orderNumber(id: string): string {
  return id.replaceAll("-", "").slice(-8).toUpperCase();
}

export type SeriesQuote = components["schemas"]["SeriesQuoteOut"];

/** What a series costs the visitor, given the courses they already have (#327). */
export async function getSeriesQuote(seriesId: string): Promise<Loaded<SeriesQuote>> {
  try {
    const client = await userApi();
    const { data, response } = await client.GET("/me/series/{series_id}/quote", {
      params: { path: { series_id: seriesId } },
    });
    if (response.status === 404) return { ok: false, reason: "missing" };
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
