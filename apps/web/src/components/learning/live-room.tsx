"use client";
/**
 * The live lecture room (#129): embeds the self-hosted Jitsi meeting with the
 * student's personal entry ticket.
 *
 * 1. Ask the API for a ticket (POST /sessions/{id}/join): a short-lived JWT
 *    tied to this student and room. It is kept in memory only.
 * 2. Load Jitsi's external_api.js from the meeting domain and mount the room.
 * 3. If Jitsi reports a fatal error (for example a reconnect after the ticket
 *    expired), fetch a fresh ticket and remount, up to 3 times.
 * Leaving the meeting returns to My learning.
 */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import type { Problem } from "@/lib/api/errors";

/** The bits of Jitsi's IFrame API we use. */
type JitsiApi = {
  addListener: (event: string, fn: (e: { isFatal?: boolean }) => void) => void;
  dispose: () => void;
};
declare global {
  interface Window {
    JitsiMeetExternalAPI?: new (domain: string, options: Record<string, unknown>) => JitsiApi;
  }
}

type State =
  { kind: "connecting" } | { kind: "live" } | { kind: "error"; message: string; canRetry: boolean };

const MAX_REMOUNTS = 3;

/** Load external_api.js once per domain. */
function loadJitsi(domain: string): Promise<void> {
  if (window.JitsiMeetExternalAPI) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = `https://${domain}/external_api.js`;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("jitsi script failed"));
    document.head.appendChild(script);
  });
}

export function LiveRoom({
  sessionId,
  locale,
  t,
}: {
  sessionId: string;
  locale: Locale;
  t: Pick<Dictionary, "live">;
}) {
  const router = useRouter();
  const container = useRef<HTMLDivElement>(null);
  const meeting = useRef<JitsiApi | null>(null);
  const remounts = useRef(0);
  const [state, setState] = useState<State>({ kind: "connecting" });
  const [attempt, setAttempt] = useState(0);
  const back = `/${locale}/dashboard`;

  // Map API refusals to a message; only network/room problems are retryable.
  const refusal = useCallback(
    (p: Problem | undefined): State => {
      const reason = p?.reason ?? p?.code;
      if (reason === "not_open_yet")
        return { kind: "error", message: t.live.notOpenYet, canRetry: true };
      if (reason === "ended") return { kind: "error", message: t.live.ended, canRetry: false };
      if (reason === "cancelled")
        return { kind: "error", message: t.live.cancelled, canRetry: false };
      if (reason === "forbidden" || reason === "not_found")
        return { kind: "error", message: t.live.noAccess, canRetry: false };
      return { kind: "error", message: t.live.roomUnreachable, canRetry: true };
    },
    [t],
  );

  // Start over: show "connecting" and run the effect below again.
  const retry = useCallback(() => {
    setState({ kind: "connecting" });
    setAttempt((n) => n + 1);
  }, []);

  // Get a ticket and mount the meeting (again on every attempt).
  useEffect(() => {
    let cancelled = false;

    (async () => {
      const { data, error, response } = await withRefresh(() =>
        api.POST("/sessions/{session_id}/join", { params: { path: { session_id: sessionId } } }),
      ).catch(() => ({ data: undefined, error: undefined, response: undefined }));
      if (cancelled) return;
      if (!response?.ok || !data) {
        setState(refusal(error as Problem | undefined));
        return;
      }
      try {
        await loadJitsi(data.domain);
      } catch {
        if (!cancelled)
          setState({ kind: "error", message: t.live.roomUnreachable, canRetry: true });
        return;
      }
      if (cancelled || !container.current || !window.JitsiMeetExternalAPI) return;

      meeting.current?.dispose();
      const jitsi = new window.JitsiMeetExternalAPI(data.domain, {
        roomName: data.room,
        jwt: data.jwt,
        parentNode: container.current,
        lang: locale,
        width: "100%",
        height: "100%",
        configOverwrite: {
          prejoinPageEnabled: true,
          disableDeepLinking: true,
          // Ages 9 to 17 (#375): camera and microphone start off, no private chat. These
          // are room settings; the short name comes from the API, inside the ticket.
          ...(data.young && {
            startWithVideoMuted: true,
            startWithAudioMuted: true,
            remoteVideoMenu: { disablePrivateChat: "all" },
          }),
        },
      });
      meeting.current = jitsi;
      setState({ kind: "live" });

      // Leaving the meeting goes back to My learning.
      jitsi.addListener("readyToClose", () => router.push(back));
      // A fatal error usually means the ticket expired during a reconnect: get a new one.
      jitsi.addListener("errorOccurred", (e) => {
        if (e.isFatal && remounts.current < MAX_REMOUNTS) {
          remounts.current += 1;
          retry();
        }
      });
    })();

    return () => {
      cancelled = true;
      meeting.current?.dispose();
      meeting.current = null;
    };
  }, [sessionId, locale, attempt, refusal, retry, router, back, t]);

  return (
    <div className="border-ink relative h-[calc(100dvh-160px)] min-h-[480px] overflow-hidden rounded-3xl border-2 bg-[#0b1020]">
      {/* Jitsi mounts its iframe here. */}
      <div ref={container} className="absolute inset-0" />

      {/* Connecting / error overlay. */}
      {state.kind !== "live" && (
        <div className="bg-surface absolute inset-0 grid place-items-center p-6 text-center">
          {state.kind === "connecting" ? (
            <p role="status" className="text-ink-muted animate-pulse">
              {t.live.connecting}
            </p>
          ) : (
            <div className="flex max-w-md flex-col items-center gap-4">
              <p role="alert" className="text-lg font-semibold">
                {state.message}
              </p>
              <div className="flex gap-3">
                {state.canRetry && (
                  <button type="button" onClick={retry} className={buttonClass("primary")}>
                    {t.live.retry}
                  </button>
                )}
                <Link href={back} className={buttonClass("secondary")}>
                  {t.live.back}
                </Link>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
