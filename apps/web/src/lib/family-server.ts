/** Reads for the family pages (#373); call inside <Suspense>. The API checks the caller. */
import "server-only";

import { publicApi, userApi } from "./api/server";
import type { Loaded } from "./catalog";
import type { Child, FamilyRules } from "./family";

/** Ages and the consent version in force. */
export async function getFamilyRules(): Promise<FamilyRules | null> {
  try {
    return (await publicApi.GET("/family/rules")).data ?? null;
  } catch {
    return null;
  }
}

/** The visitor's own children. */
export async function listChildren(): Promise<Loaded<Child[]>> {
  try {
    const { data, response } = await (await userApi()).GET("/family/children");
    return response.ok && data ? { ok: true, data } : { ok: false, reason: "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}
