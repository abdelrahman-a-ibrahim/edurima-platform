/** Whether the visitor has a calendar address (#457), for Server Components. */
import "server-only";

import { userApi } from "./api/server";

/** When it was made; null: none; undefined: it couldn't be read. */
export async function getCalendarSince(): Promise<string | null | undefined> {
  try {
    const { data } = await (await userApi()).GET("/me/calendar-address");
    return data?.since;
  } catch {
    return undefined;
  }
}
