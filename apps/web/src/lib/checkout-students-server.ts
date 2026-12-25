/** Who the visitor could buy this place for (#374); call inside <Suspense>, after requireUser. */
import "server-only";

import { userApi } from "./api/server";
import type { CheckoutStudents, PlaceItem } from "./checkout-students";

/** For a group or a recorded course. Null when it can't be loaded. */
export async function getCheckoutStudents(item: PlaceItem): Promise<CheckoutStudents | null> {
  try {
    const { data } = await (await userApi()).GET("/checkout/students", { params: { query: item } });
    return data ?? null;
  } catch {
    return null;
  }
}
