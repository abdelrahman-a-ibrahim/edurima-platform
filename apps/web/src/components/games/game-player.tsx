"use client";
/**
 * Plays a game (#406). The file loads on the first click, so a phone doesn't
 * download megabytes for a visitor who only reads the page.
 *
 * The game runs in a frame with an origin of its own: it can't read this page,
 * its cookies or storage, and can't open windows or leave the frame. The API
 * sends the same rules with the file (`games/service.py`).
 */
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";

export function GamePlayer({
  src,
  title,
  before,
  t,
}: {
  /** Address of the game file. */
  src: string;
  title: string;
  /** Runs before the file is asked for: the admin's preview renews the login. */
  before?: () => Promise<unknown>;
  t: Dictionary["games"];
}) {
  const box = useRef<HTMLDivElement>(null);
  // 0: not started. Every restart is a new frame.
  const [round, setRound] = useState(0);

  async function play() {
    await before?.();
    setRound((n) => n + 1);
  }

  return (
    <div className="flex flex-col gap-3">
      <div
        ref={box}
        className="border-ink bg-surface-2 relative h-[70dvh] max-h-[52rem] overflow-hidden rounded-2xl border-2"
      >
        {round > 0 ? (
          <iframe
            key={round}
            src={src}
            title={title}
            sandbox="allow-scripts allow-pointer-lock"
            // The keyboard goes to the game at once.
            onLoad={(e) => e.currentTarget.focus()}
            className="size-full bg-white"
          />
        ) : (
          <div className="bg-blueprint grid size-full place-items-center">
            <Button type="button" onClick={play}>
              {t.play}
            </Button>
          </div>
        )}
      </div>
      {round > 0 && (
        <div className="flex flex-wrap gap-3">
          <Button type="button" variant="secondary" onClick={play}>
            {t.restart}
          </Button>
          {/* iPhones can't show a part of a page in full screen. */}
          {document.fullscreenEnabled && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => void box.current?.requestFullscreen()}
            >
              {t.fullscreen}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
