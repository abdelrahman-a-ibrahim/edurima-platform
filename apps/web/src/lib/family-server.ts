/** Reads for the family pages (#373); call inside <Suspense>. The API checks the caller. */
import "server-only";

import { publicApi, userApi } from "./api/server";
import type { Loaded } from "./catalog";
import type { Child, FamilyRules, StudentReport } from "./family";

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

/** One child's lectures, lessons, exercises and points (#378); "missing" if not the visitor's. */
export async function getChildProgress(childId: string): Promise<Loaded<StudentReport>> {
  try {
    const { data, response } = await (
      await userApi()
    ).GET("/family/children/{child_id}/progress", { params: { path: { child_id: childId } } });
    if (response.ok && data) return { ok: true, data };
    const missing = response.status === 404 || response.status === 422;
    return { ok: false, reason: missing ? "missing" : "unavailable" };
  } catch {
    return { ok: false, reason: "unavailable" };
  }
}

/** Whether the visitor gets the weekly email; null when it can't be read. */
export async function getWeeklyEmail(): Promise<boolean | null> {
  try {
    return (await (await userApi()).GET("/family/weekly-email")).data?.wanted ?? null;
  } catch {
    return null;
  }
}

/** Whether the visitor is 18 and can make a guardian's or school's account their own (#412). */
export async function canOwnAccount(): Promise<boolean> {
  try {
    return (await (await userApi()).GET("/me/handover")).data?.available ?? false;
  } catch {
    return false;
  }
}
