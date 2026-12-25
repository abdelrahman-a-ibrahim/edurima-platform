"use client";
/**
 * Soft signals for the video players (#172): deterrence only, not protection.
 *
 * - The video pauses when its tab is hidden or the window loses focus, and
 *   goes on when the student comes back (only if this hook paused it).
 * - Returns whether developer tools look open, so the player can show a note.
 *   Playback never stops for that: the guess can be wrong.
 */
import { type RefObject, useEffect, useState } from "react";

import { devtoolsLikelyOpen } from "@/lib/soft-signals";

const CHECK_EVERY_MS = 3_000;

export function useSoftSignals(video: RefObject<HTMLVideoElement | null>): boolean {
  const [devtools, setDevtools] = useState(false);

  useEffect(() => {
    let pausedHere = false;

    /** Leaving: remember that the pause was ours. */
    function leave() {
      const el = video.current;
      if (!el || el.paused) return;
      pausedHere = true;
      el.pause();
    }

    /** Back: go on, unless the page is still hidden or in the background. */
    function back() {
      if (!pausedHere || document.hidden || !document.hasFocus()) return;
      pausedHere = false;
      // The browser may refuse to play without a click; the play button is there.
      void video.current?.play().catch(() => undefined);
    }

    const onVisibility = () => (document.hidden ? leave() : back());
    const check = () => setDevtools(devtoolsLikelyOpen(window));
    check();
    const timer = setInterval(check, CHECK_EVERY_MS);
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("blur", leave);
    window.addEventListener("focus", back);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("blur", leave);
      window.removeEventListener("focus", back);
    };
  }, [video]);

  return devtools;
}
