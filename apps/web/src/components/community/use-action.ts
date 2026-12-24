"use client";
/** Runs one API call at a time and keeps its problem, for the community's buttons and forms. */
import { useState } from "react";

import { withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";

type Answer<T> = { data?: T; error?: unknown; response: Response };

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);

  /** Make the call; resolves to its answer when it worked, else to null with `problem` set. */
  async function run<T>(call: () => Promise<Answer<T>>): Promise<Answer<T> | null> {
    setBusy(true);
    setProblem(null);
    try {
      const answer = await withRefresh(call);
      if (answer.response.ok) return answer;
      setProblem((answer.error as Problem | undefined) ?? {});
    } catch {
      // The API can't be reached at all.
      setProblem({ code: "network" });
    } finally {
      setBusy(false);
    }
    return null;
  }

  return { busy, problem, run };
}
