/**
 * "Tell me when it opens" (#454): the products, and the wish of a visitor who
 * has no account yet. It waits in the browser while they sign up and confirm
 * their email, because that can end on another page or another day.
 */
import type { components } from "./api/schema";

export type LaunchProduct = components["schemas"]["LaunchCountOut"]["product"];

const PRODUCTS: readonly LaunchProduct[] = ["live", "workshop", "recorded", "labs"];
const KEY = "launch-alert";

/** Remember what the visitor asked for. Without browser storage they ask again later. */
export function rememberWish(product: LaunchProduct): void {
  try {
    localStorage.setItem(KEY, product);
  } catch {
    // Storage is blocked: nothing to remember it with.
  }
}

/** The remembered wish, if any; it is forgotten by reading it. */
export function takeWish(): LaunchProduct | null {
  try {
    const wish = localStorage.getItem(KEY);
    localStorage.removeItem(KEY);
    return PRODUCTS.find((p) => p === wish) ?? null;
  } catch {
    return null;
  }
}
