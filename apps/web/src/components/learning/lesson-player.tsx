"use client";
/**
 * A lesson's video with progress (#15).
 *
 * - Starts where the student stopped (from the beginning if that was the end).
 * - Saves the position every few seconds while playing, and when the page is
 *   hidden or left. The API completes the lesson when most of it was watched.
 * - "Mark as complete" works both ways.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";

import { StreamPlayer } from "./stream-player";

const SAVE_EVERY_MS = 10_000;
/** Stopped this close to the end: start over next time. */
const NEAR_END_SECONDS = 10;

export function LessonPlayer({
  lessonId,
  position,
  duration,
  initiallyDone,
  t,
}: {
  lessonId: string;
  /** Second the student stopped at. */
  position: number;
  duration: number;
  initiallyDone: boolean;
  t: Pick<Dictionary, "learn" | "player">;
}) {
  const [done, setDone] = useState(initiallyDone);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const latest = useRef(position);
  const saved = useRef(position);

  /** Send the position if it changed; a lost save is repaired by the next one. */
  const save = useCallback(async () => {
    const at = latest.current;
    if (at === saved.current) return;
    saved.current = at;
    try {
      const { data } = await withRefresh(() =>
        api.PUT("/lessons/{lesson_id}/progress", {
          params: { path: { lesson_id: lessonId } },
          body: { position_seconds: at },
          // The request survives leaving the page.
          keepalive: true,
        }),
      );
      if (data?.completed) setDone(true);
    } catch {
      // Offline for a moment.
    }
  }, [lessonId]);

  useEffect(() => {
    const timer = setInterval(save, SAVE_EVERY_MS);
    const onHidden = () => {
      if (document.visibilityState === "hidden") void save();
    };
    document.addEventListener("visibilitychange", onHidden);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onHidden);
      void save();
    };
  }, [save]);

  const onPosition = useCallback((seconds: number) => {
    latest.current = Math.floor(seconds);
  }, []);

  /** The button: the student decides, whatever was watched. */
  async function mark(completed: boolean) {
    setBusy(true);
    setFailed(false);
    try {
      const { data } = await withRefresh(() =>
        api.PUT("/lessons/{lesson_id}/progress", {
          params: { path: { lesson_id: lessonId } },
          body: { completed },
        }),
      );
      if (data) setDone(data.completed);
      else setFailed(true);
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }

  return (
    <div className="flex flex-col gap-4">
      <StreamPlayer
        path={`/lessons/${lessonId}/stream`}
        startAt={position < duration - NEAR_END_SECONDS ? position : 0}
        onPosition={onPosition}
        onEnded={save}
        t={t.player}
      />
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" variant="secondary" disabled={busy} onClick={() => mark(!done)}>
          {done ? t.learn.markUndone : t.learn.markDone}
        </Button>
        <span role="status" className="text-teal font-semibold">
          {done && `✓ ${t.learn.completed}`}
        </span>
        {failed && (
          <span role="alert" className="text-danger text-sm">
            {t.learn.problem}
          </span>
        )}
      </div>
    </div>
  );
}
