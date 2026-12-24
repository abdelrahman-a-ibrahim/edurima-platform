"use client";
/**
 * Lecture recording player (#163).
 *
 * The video streams straight from private storage with a short-lived signed
 * URL (GET /sessions/{id}/recording). The URL lives for minutes, never the
 * video length, so the player keeps it fresh in the background:
 *
 * 1. Fetch a URL and start.
 * 2. At `renew_after`, fetch the next URL. While paused it is swapped in at
 *    once (invisible); while playing it is kept until it is needed.
 * 3. If the video stops loading (the URL in use expired, or the network
 *    dropped), switch to a fresh URL at the same position and keep playing.
 *    Pausing overnight and resuming works the same way.
 *
 * A URL copied out of the page stops working within minutes. Access itself
 * (unlimited replays while enrolled) is decided by the API on every renewal.
 */
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { buttonClass } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { Locale } from "@/i18n/config";
import { api, withRefresh } from "@/lib/api/client";

import { useSoftSignals } from "./use-soft-signals";

type Ticket = { url: string; expires_at: string; renew_after: string };
type State = { kind: "loading" } | { kind: "ready" } | { kind: "error"; noAccess: boolean };

/** Give up after this many failed recoveries in a row (then show "Try again"). */
const MAX_RECOVERIES = 3;
/** Treat a URL as stale this long before it expires. */
const EXPIRY_MARGIN_MS = 15_000;

/** Ask the API for a fresh URL; `refused` says whether the API said no (vs. a network error). */
async function fetchTicket(sessionId: string): Promise<Ticket | { refused: boolean }> {
  try {
    const { data, response } = await withRefresh(() =>
      api.GET("/sessions/{session_id}/recording", {
        params: { path: { session_id: sessionId } },
      }),
    );
    if (response.ok && data) return data;
    // 401/403/404: not (or no longer) enrolled, or the recording was removed.
    return { refused: response.status >= 400 && response.status < 500 };
  } catch {
    return { refused: false };
  }
}

export function RecordingPlayer({
  sessionId,
  locale,
  t,
}: {
  sessionId: string;
  locale: Locale;
  t: Pick<Dictionary, "recording" | "player">;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const devtools = useSoftSignals(video);
  // The newest URL from the API (may be newer than the one the video uses).
  const fresh = useRef<Ticket | null>(null);
  // Position to restore after the source changes.
  const resumeAt = useRef<{ time: number; play: boolean } | null>(null);
  const recoveries = useRef(0);
  const renewTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const back = `/${locale}/dashboard`;

  // Point the video at a new URL, keeping position and play/pause state.
  const swapSource = useCallback((ticket: Ticket) => {
    const el = video.current;
    if (!el) return;
    if (el.currentSrc) resumeAt.current = { time: el.currentTime, play: !el.paused };
    el.src = ticket.url;
    el.load();
  }, []);

  // Fetch the next URL at `renew_after`, then schedule the one after it.
  // Kept in a ref so the named function can schedule itself again.
  const scheduleRenewal = useRef<(ticket: Ticket) => void>(() => undefined);
  useEffect(() => {
    scheduleRenewal.current = function schedule(ticket: Ticket) {
      clearTimeout(renewTimer.current);
      const wait = Math.max(5_000, Date.parse(ticket.renew_after) - Date.now());
      renewTimer.current = setTimeout(async () => {
        const next = await fetchTicket(sessionId);
        if (!("url" in next)) {
          // Try again shortly; playback continues on the current URL meanwhile.
          renewTimer.current = setTimeout(() => schedule(ticket), 30_000);
          return;
        }
        fresh.current = next;
        // Paused: swap now so resuming later starts on a valid URL.
        if (video.current?.paused) swapSource(next);
        schedule(next);
      }, wait);
    };
  }, [sessionId, swapSource]);

  // The video stopped loading: continue on a fresh URL from the same spot.
  const recover = useCallback(async () => {
    if (recoveries.current >= MAX_RECOVERIES) {
      setState({ kind: "error", noAccess: false });
      return;
    }
    recoveries.current += 1;
    let ticket = fresh.current;
    if (!ticket || Date.parse(ticket.expires_at) - Date.now() < EXPIRY_MARGIN_MS) {
      const next = await fetchTicket(sessionId);
      if (!("url" in next)) {
        setState({ kind: "error", noAccess: next.refused });
        return;
      }
      ticket = next;
      fresh.current = next;
      scheduleRenewal.current(next);
    }
    swapSource(ticket);
  }, [sessionId, swapSource]);

  // First load (and "Try again").
  useEffect(() => {
    let cancelled = false;
    recoveries.current = 0;
    (async () => {
      const ticket = await fetchTicket(sessionId);
      if (cancelled) return;
      if (!("url" in ticket)) {
        setState({ kind: "error", noAccess: ticket.refused });
        return;
      }
      fresh.current = ticket;
      setState({ kind: "ready" });
      swapSource(ticket);
      scheduleRenewal.current(ticket);
    })();
    return () => {
      cancelled = true;
      clearTimeout(renewTimer.current);
    };
  }, [sessionId, attempt, swapSource]);

  // Paused for a long time: make sure resuming starts on a valid URL.
  const onPlay = useCallback(() => {
    const el = video.current;
    const ticket = fresh.current;
    if (el && ticket && el.currentSrc !== ticket.url) swapSource(ticket);
  }, [swapSource]);

  // After a source change, go back to where the student was.
  const onLoadedMetadata = useCallback(() => {
    const el = video.current;
    const resume = resumeAt.current;
    resumeAt.current = null;
    if (!el || !resume) return;
    el.currentTime = resume.time;
    if (resume.play) void el.play().catch(() => undefined);
  }, []);

  const retry = useCallback(() => {
    setState({ kind: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  return (
    <div className="flex flex-col gap-3">
      <div className="border-ink relative aspect-video overflow-hidden rounded-3xl border-2 bg-black">
        {/* No download button or context menu; the URL itself expires within minutes. */}
        <video
          ref={video}
          className="size-full"
          controls
          playsInline
          preload="metadata"
          controlsList="nodownload"
          onContextMenu={(e) => e.preventDefault()}
          onPlay={onPlay}
          onPlaying={() => {
            recoveries.current = 0;
          }}
          onLoadedMetadata={onLoadedMetadata}
          onError={() => void recover()}
        />

        {/* Loading / error overlay. */}
        {state.kind !== "ready" && (
          <div className="bg-surface absolute inset-0 grid place-items-center p-6 text-center">
            {state.kind === "loading" ? (
              <p role="status" className="text-ink-muted animate-pulse">
                {t.recording.loading}
              </p>
            ) : (
              <div className="flex max-w-md flex-col items-center gap-4">
                <p role="alert" className="text-lg font-semibold">
                  {state.noAccess ? t.recording.noAccess : t.recording.unavailable}
                </p>
                <div className="flex gap-3">
                  {!state.noAccess && (
                    <button type="button" onClick={retry} className={buttonClass("primary")}>
                      {t.recording.retry}
                    </button>
                  )}
                  <Link href={back} className={buttonClass("secondary")}>
                    {t.recording.back}
                  </Link>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
      <p className="text-ink-muted text-sm">{t.recording.unlimited}</p>
      {devtools && (
        <p role="status" className="text-ink-muted text-sm">
          {t.player.devtools}
        </p>
      )}
    </div>
  );
}
