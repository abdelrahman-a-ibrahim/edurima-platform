/**
 * Session renewal must never race: the API revokes the session when an
 * already-rotated refresh token is reused.
 */
import { afterEach, describe, expect, it, vi } from "vitest";

import { api, refreshSession } from "./client";

afterEach(() => vi.restoreAllMocks());

describe("refreshSession", () => {
  it("sends one /auth/refresh for concurrent callers and reuses a fresh success", async () => {
    const post = vi
      .spyOn(api, "POST")
      .mockResolvedValue({ response: new Response(null, { status: 200 }) } as never);
    const results = await Promise.all([refreshSession(), refreshSession(), refreshSession()]);
    expect(results).toEqual([true, true, true]);
    // A caller right after a success doesn't refresh again.
    expect(await refreshSession()).toBe(true);
    expect(post).toHaveBeenCalledTimes(1);
  });
});
