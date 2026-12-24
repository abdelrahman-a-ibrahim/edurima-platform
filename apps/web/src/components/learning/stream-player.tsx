"use client";
/**
 * Course video player (#14): encrypted HLS with quality and speed choice.
 *
 * - The playlists and the key come from our API with the visitor's session; it
 *   checks the enrollment and the release date on every request.
 * - The segments come straight from private storage with addresses signed for
 *   minutes, renewed in the background (lib/stream.ts). So pausing overnight
 *   works, and a copied address stops working soon.
 * - hls.js is loaded only when a player is on the page. Browsers without the
 *   API it needs (older iPhones) play HLS by themselves; there, an expired
 *   address reloads the video at the same position.
 */
import type Hls from "hls.js/light";
import type {
  FragmentLoaderContext,
  LoaderCallbacks,
  LoaderConfiguration,
  LoaderContext,
} from "hls.js/light";
import { useCallback, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { apiBaseUrl, refreshSession } from "@/lib/api/client";
import { SegmentUrls } from "@/lib/stream";

import { useSoftSignals } from "./use-soft-signals";

type State = "loading" | "ready" | "noAccess" | "error";
const SPEEDS = [0.75, 1, 1.25, 1.5, 1.75, 2];
const SPEED_KEY = "edurima-speed";
/** Failed recoveries in a row before the error is shown. */
const MAX_RECOVERIES = 4;

/** The API refused: retrying won't help. */
class RefusedError extends Error {}

/** GET from our API with the session, renewing it once when it expired. */
async function authorised(url: string): Promise<string> {
  const get = () => fetch(url, { credentials: "include" });
  let response = await get();
  if (response.status === 401 && (await refreshSession())) response = await get();
  if ([401, 403, 404].includes(response.status)) throw new RefusedError();
  if (!response.ok) throw new Error(String(response.status));
  return response.text();
}

export function StreamPlayer({
  path,
  startAt = 0,
  onPosition,
  onEnded,
  t,
}: {
  /** API folder of the stream, e.g. /lessons/{id}/stream. */
  path: string;
  /** Second to start from. */
  startAt?: number;
  /** Called about once a second while playing, and on pause. */
  onPosition?: (seconds: number, duration: number) => void;
  onEnded?: () => void;
  t: Dictionary["player"];
}) {
  const video = useRef<HTMLVideoElement>(null);
  const player = useRef<Hls | null>(null);
  const devtools = useSoftSignals(video);
  const [state, setState] = useState<State>("loading");
  const [attempt, setAttempt] = useState(0);
  const [qualities, setQualities] = useState<number[]>([]);
  // -1: hls.js picks the quality the connection can carry.
  const [quality, setQuality] = useState(-1);
  const [speed, setSpeed] = useState(1);
  // Where to go on after an error or "Try again".
  const position = useRef(startAt);

  useEffect(() => {
    let stopped = false;
    let recoveries = 0;
    const el = video.current;
    if (!el) return;
    const master = `${apiBaseUrl()}${path}/master.m3u8`;
    const ok = () => (recoveries = 0);
    el.addEventListener("playing", ok);

    async function start(el: HTMLVideoElement) {
      // Renews the session if needed and tells "no access" from "no network".
      await authorised(master);
      const { default: Hls } = await import("hls.js/light");
      if (stopped) return;
      if (!Hls.isSupported()) {
        el.src = master;
        el.currentTime = position.current;
        el.onerror = () => {
          if (stopped || ++recoveries > MAX_RECOVERIES) return setState("error");
          // The addresses expired: load fresh ones and go on from the same second.
          const playing = !el.paused;
          authorised(master)
            .then(() => {
              el.src = master;
              el.currentTime = position.current;
              if (playing) void el.play().catch(() => undefined);
            })
            .catch(() => setState("error"));
        };
        setState("ready");
        return;
      }

      const urls = new SegmentUrls(authorised);
      /** Loads a segment from an address that is valid at this moment. */
      class SegmentLoader extends Hls.DefaultConfig.loader {
        private cancelled = false;

        override load(
          context: LoaderContext,
          config: LoaderConfiguration,
          callbacks: LoaderCallbacks<LoaderContext>,
        ) {
          const { frag } = context as FragmentLoaderContext;
          const level = hls.levels[frag.level];
          const first = level?.details?.startSN ?? 0;
          urls
            .get(level?.url[0] ?? "", Number(frag.sn) - first)
            .then((url) => {
              if (this.cancelled) return;
              context.url = url;
              super.load(context, config, callbacks);
            })
            .catch(() => {
              if (this.cancelled) return;
              callbacks.onError({ code: 0, text: "playlist" }, context, null, this.stats);
            });
        }

        override abort() {
          this.cancelled = true;
          super.abort();
        }

        override destroy() {
          this.cancelled = true;
          super.destroy();
        }
      }

      const hls = new Hls({
        startPosition: position.current,
        // Two minutes ahead is enough for a bad connection and wastes little data.
        maxBufferLength: 60,
        maxMaxBufferLength: 120,
        // A phone gets no more pixels than it shows.
        capLevelToPlayerSize: true,
        fLoader: SegmentLoader as never,
        // Cookies go to our API only, never to storage.
        xhrSetup: (xhr, url) => {
          xhr.withCredentials = url.startsWith(`${apiBaseUrl()}/`);
        },
      });
      player.current = hls;
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        setQualities(hls.levels.map((l) => l.height));
        setState("ready");
      });
      hls.on(Hls.Events.ERROR, (_, data) => {
        if (!data.fatal || stopped) return;
        if (++recoveries > MAX_RECOVERIES) return setState("error");
        if (data.type === Hls.ErrorTypes.MEDIA_ERROR) return hls.recoverMediaError();
        // Offline, or the session ended while paused: check access, then go on.
        setTimeout(() => {
          if (stopped) return;
          authorised(master)
            .then(() => {
              if (!stopped) hls.startLoad(el.currentTime);
            })
            .catch((e) => setState(e instanceof RefusedError ? "noAccess" : "error"));
        }, 1000 * recoveries);
      });
      hls.loadSource(master);
      hls.attachMedia(el);
    }

    start(el).catch((e) => {
      if (!stopped) setState(e instanceof RefusedError ? "noAccess" : "error");
    });
    return () => {
      stopped = true;
      el.removeEventListener("playing", ok);
      el.onerror = null;
      player.current?.destroy();
      player.current = null;
      el.removeAttribute("src");
    };
  }, [path, attempt]);

  // The speed a student chose last time, on this device.
  const applySpeed = useCallback((value: number) => {
    setSpeed(value);
    if (!video.current) return;
    video.current.defaultPlaybackRate = value;
    video.current.playbackRate = value;
  }, []);
  const onLoadedMetadata = useCallback(() => {
    let saved = 1;
    try {
      saved = Number(localStorage.getItem(SPEED_KEY)) || 1;
    } catch {
      // Storage is blocked: normal speed.
    }
    applySpeed(SPEEDS.includes(saved) ? saved : 1);
  }, [applySpeed]);

  const report = useCallback(() => {
    const el = video.current;
    if (!el || !el.duration || el.seeking) return;
    position.current = el.currentTime;
    onPosition?.(el.currentTime, el.duration);
  }, [onPosition]);

  const select = "border-stroke bg-surface rounded-lg border-2 px-2 py-1 text-sm";
  const failed = state === "noAccess" || state === "error";
  return (
    <div className="flex flex-col gap-3">
      <div className="border-ink relative aspect-video overflow-hidden rounded-3xl border-2 bg-black">
        <video
          ref={video}
          className="size-full"
          controls={state === "ready"}
          playsInline
          controlsList="nodownload"
          onContextMenu={(e) => e.preventDefault()}
          onLoadedMetadata={onLoadedMetadata}
          onTimeUpdate={report}
          onPause={report}
          onEnded={onEnded}
        />
        {state !== "ready" && (
          <div
            role={failed ? "alert" : "status"}
            className="absolute inset-0 grid place-content-center justify-items-center gap-4 p-6 text-center text-white"
          >
            <p>
              {state === "loading" ? t.loading : state === "noAccess" ? t.noAccess : t.unavailable}
            </p>
            {state === "error" && (
              <Button
                type="button"
                onClick={() => {
                  setState("loading");
                  setAttempt((n) => n + 1);
                }}
              >
                {t.retry}
              </Button>
            )}
          </div>
        )}
      </div>
      {devtools && (
        <p role="status" className="text-ink-muted text-sm">
          {t.devtools}
        </p>
      )}
      {state === "ready" && (
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label className="flex items-center gap-2">
            {t.speed}
            <select
              className={select}
              value={speed}
              onChange={(e) => {
                applySpeed(Number(e.target.value));
                try {
                  localStorage.setItem(SPEED_KEY, e.target.value);
                } catch {
                  // Storage is blocked: the choice lasts for this page.
                }
              }}
            >
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {s}×
                </option>
              ))}
            </select>
          </label>
          {qualities.length > 1 && (
            <label className="flex items-center gap-2">
              {t.quality}
              <select
                className={select}
                value={quality}
                onChange={(e) => {
                  const level = Number(e.target.value);
                  setQuality(level);
                  if (player.current) player.current.nextLevel = level;
                }}
              >
                <option value={-1}>{t.auto}</option>
                {/* Best first; the value is the player's own index. */}
                {qualities
                  .map((height, level) => ({ height, level }))
                  .reverse()
                  .map(({ height, level }) => (
                    <option key={level} value={level}>
                      {height}p
                    </option>
                  ))}
              </select>
            </label>
          )}
        </div>
      )}
    </div>
  );
}
