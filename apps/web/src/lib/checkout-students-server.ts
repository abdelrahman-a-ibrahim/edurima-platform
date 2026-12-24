/** Who the visitor could buy this place for (#374); call inside <Suspense>, after requireUser. */
import "server-only";

import { userApi } from "./api/server";
import type { CheckoutStudents } from "./checkout-students";

/** Null when it can't be loaded. */
export async function getCheckoutStudents(cohortId: string): Promise<CheckoutStudents | null> {
  try {
    const { data } = await (
      await userApi()
    ).GET("/checkout/students", { params: { query: { cohort_id: cohortId } } });
    return data ?? null;
  } catch {
    return null;
  }
}
