"use client";
/**
 * Tries sound, microphone, camera and the way to the lecture server (#467).
 * Everything happens in the browser; only the connection check sends anything, and
 * that is an empty request.
 */
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { connectionResult, HEARD_AT, loudness, median } from "@/lib/device-check";
import { formatNumber, interpolate } from "@/lib/format";

import { type Outcome, Step } from "./step";
import { useDevice } from "./use-device";

type Text = Dictionary["deviceCheck"];

/** Say something when the microphone stays silent for this long. */
const SILENT_AFTER_MS = 6000;

/** Chooses between several microphones or cameras. */
function DeviceSelect({
  label,
  unnamed,
  devices,
  current,
  onChange,
}: {
  label: string;
  unnamed: string;
  devices: { id: string; label: string }[];
  current: string | undefined;
  onChange: (id: string) => void;
}) {
  if (devices.length < 2) return null;
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm font-semibold">{label}</span>
      <select
        value={current}
        onChange={(e) => onChange(e.target.value)}
        className="border-stroke bg-surface focus:border-ink w-full min-w-0 rounded-xl border-2 px-3 py-2.5"
      >
        {devices.map((d, i) => (
          <option key={d.id} value={d.id}>
            {d.label || `${unnamed} ${i + 1}`}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Two short notes, first left then right. */
function Speaker({ t }: { t: Text }) {
  const [state, setState] = useState<"idle" | "playing" | "asked" | "yes" | "no">("idle");
  const audio = useRef<AudioContext | null>(null);
  useEffect(() => () => void audio.current?.close(), []);

  async function play() {
    setState("playing");
    await audio.current?.close();
    try {
      const context = new AudioContext();
      audio.current = context;
      // The click allows it, but some browsers still start it paused.
      await context.resume();
      [-1, 1].forEach((side, i) => {
        const at = context.currentTime + i * 0.7;
        const note = new OscillatorNode(context, { frequency: 523 + i * 136 });
        const volume = new GainNode(context, { gain: 0 });
        // Soft edges: a sudden start clicks.
        volume.gain.setValueAtTime(0, at);
        volume.gain.linearRampToValueAtTime(0.25, at + 0.05);
        volume.gain.linearRampToValueAtTime(0, at + 0.55);
        note
          .connect(volume)
          .connect(new StereoPannerNode(context, { pan: side }))
          .connect(context.destination);
        note.start(at);
        note.stop(at + 0.6);
      });
      setTimeout(() => setState((now) => (now === "playing" ? "asked" : now)), 1400);
    } catch {
      setState("no");
    }
  }

  const outcome: Outcome =
    state === "yes"
      ? { tone: "good", text: t.soundYes }
      : state === "no"
        ? { tone: "bad", text: t.soundNo }
        : null;
  return (
    <Step title={t.sound} body={t.soundBody} outcome={outcome}>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="secondary" disabled={state === "playing"} onClick={play}>
          {t.soundPlay}
        </Button>
        {state === "asked" && (
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{t.soundAsk}</span>
            <Button type="button" variant="pill" onClick={() => setState("yes")}>
              {t.yes}
            </Button>
            <Button type="button" variant="pill" onClick={() => setState("no")}>
              {t.no}
            </Button>
          </span>
        )}
      </div>
    </Step>
  );
}

/** The microphone with a level that moves. */
function Microphone({ t }: { t: Text }) {
  const { stream, starting, problem, devices, start, stop } = useDevice("audio");
  const [level, setLevel] = useState(0);
  const [heard, setHeard] = useState(false);
  const [silent, setSilent] = useState(false);

  // Read the level ten times a second while the microphone is on.
  useEffect(() => {
    if (!stream) return;
    const context = new AudioContext();
    const analyser = new AnalyserNode(context, { fftSize: 2048 });
    context.createMediaStreamSource(stream).connect(analyser);
    void context.resume();
    const samples = new Float32Array(analyser.fftSize);
    const timer = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const now = loudness(samples);
      setLevel(now);
      if (now > HEARD_AT) setHeard(true);
    }, 100);
    const patience = setTimeout(() => setSilent(true), SILENT_AFTER_MS);
    return () => {
      clearInterval(timer);
      clearTimeout(patience);
      void context.close();
      setLevel(0);
    };
  }, [stream]);

  function begin(id?: string) {
    setHeard(false);
    setSilent(false);
    void start(id);
  }

  const outcome: Outcome = problem
    ? { tone: "bad", text: t.problems[problem] }
    : heard
      ? { tone: "good", text: t.micHeard }
      : stream
        ? silent
          ? { tone: "bad", text: t.micSilent }
          : { tone: "info", text: t.micSpeak }
        : null;
  return (
    <Step title={t.mic} body={t.micBody} outcome={outcome}>
      <div>
        <Button
          type="button"
          variant="secondary"
          disabled={starting}
          onClick={() => (stream ? stop() : begin())}
        >
          {stream ? t.stop : starting ? t.asking : t.micStart}
        </Button>
      </div>
      {stream && (
        <>
          {/* Moves all the time, so it is not read out; the result below is. */}
          <div
            aria-hidden
            className="border-ink bg-surface-2 h-5 overflow-hidden rounded-full border-2"
          >
            <div
              data-testid="level"
              className="bg-teal h-full transition-[width] duration-100"
              style={{ width: `${level}%` }}
            />
          </div>
          <DeviceSelect
            label={t.micChoose}
            unnamed={t.mic}
            devices={devices}
            current={stream.getAudioTracks()[0]?.getSettings().deviceId}
            onChange={begin}
          />
        </>
      )}
    </Step>
  );
}

/** The camera with a preview only its owner sees. */
function Camera({ t }: { t: Text }) {
  const { stream, starting, problem, devices, start, stop } = useDevice("video");
  const video = useRef<HTMLVideoElement>(null);
  const [works, setWorks] = useState(false);

  useEffect(() => {
    if (video.current) video.current.srcObject = stream;
  }, [stream]);

  function begin(id?: string) {
    setWorks(false);
    void start(id);
  }

  const outcome: Outcome = problem
    ? { tone: "bad", text: t.problems[problem] }
    : works
      ? { tone: "good", text: t.cameraWorks }
      : null;
  return (
    <Step title={t.camera} body={t.cameraBody} outcome={outcome}>
      <div>
        <Button
          type="button"
          variant="secondary"
          disabled={starting}
          onClick={() => (stream ? stop() : begin())}
        >
          {stream ? t.stop : starting ? t.asking : t.cameraStart}
        </Button>
      </div>
      {stream && (
        <>
          <video
            ref={video}
            autoPlay
            playsInline
            muted
            aria-label={t.cameraPreview}
            onPlaying={() => setWorks(true)}
            // Like a mirror, as in the lecture.
            className="border-ink aspect-video w-full -scale-x-100 rounded-xl border-2 bg-black object-cover"
          />
          <DeviceSelect
            label={t.cameraChoose}
            unnamed={t.camera}
            devices={devices}
            current={stream.getVideoTracks()[0]?.getSettings().deviceId}
            onChange={begin}
          />
        </>
      )}
    </Step>
  );
}

const TRIES = 5;
const GIVE_UP_MS = 5000;

/** Whether the permanent connection a lecture needs can be opened. */
function socketOpens(domain: string): Promise<boolean> {
  return new Promise((resolve) => {
    try {
      const socket = new WebSocket(`wss://${domain}/xmpp-websocket`, "xmpp");
      const done = (opened: boolean) => {
        clearTimeout(timer);
        socket.close();
        resolve(opened);
      };
      const timer = setTimeout(() => done(false), GIVE_UP_MS);
      socket.onopen = () => done(true);
      socket.onerror = () => done(false);
    } catch {
      resolve(false);
    }
  });
}

/** How long the lecture server takes to answer, a few times. */
async function answerTimes(domain: string): Promise<number[]> {
  const times: number[] = [];
  for (let i = 0; i < TRIES; i++) {
    const from = performance.now();
    try {
      // We only learn that it answered; what it says stays closed to other sites.
      await fetch(`https://${domain}/external_api.js?check=${Date.now()}`, {
        method: "HEAD",
        mode: "no-cors",
        cache: "no-store",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        signal: AbortSignal.timeout(GIVE_UP_MS),
      });
      times.push(performance.now() - from);
    } catch {
      // Not even the first one: no use in waiting for the others.
      if (times.length === 0) break;
    }
  }
  return times;
}

/** The way to the lecture server. */
function Connection({ domain, locale, t }: { domain: string; locale: string; t: Text }) {
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>(null);

  async function check() {
    setBusy(true);
    setOutcome({ tone: "info", text: t.connectionBusy });
    const [times, socket] = await Promise.all([answerTimes(domain), socketOpens(domain)]);
    const result = connectionResult(times, socket);
    setOutcome({
      tone: result === "good" ? "good" : "bad",
      text: interpolate(t.connectionResults[result], {
        ms: formatNumber(Math.round(median(times)), locale),
      }),
    });
    setBusy(false);
  }

  return (
    <Step title={t.connection} body={t.connectionBody} outcome={outcome}>
      <div>
        <Button type="button" variant="secondary" disabled={busy} onClick={check}>
          {t.connectionStart}
        </Button>
      </div>
    </Step>
  );
}

export function DeviceCheck({ domain, locale, t }: { domain: string; locale: string; t: Text }) {
  // Camera and microphone are allowed per document, by the answer that loaded it. Who
  // came from another page of the site without a full load has that page's answer.
  useEffect(() => {
    const policy = (
      document as Document & { featurePolicy?: { allowsFeature: (name: string) => boolean } }
    ).featurePolicy;
    const [entry] = performance.getEntriesByType("navigation") as PerformanceNavigationTiming[];
    const loadedHere = entry && new URL(entry.name).pathname === window.location.pathname;
    if (policy && !policy.allowsFeature("microphone") && !loadedHere) window.location.reload();
  }, []);

  return (
    <ol className="grid items-start gap-4 md:grid-cols-2">
      <Speaker t={t} />
      <Microphone t={t} />
      <Camera t={t} />
      <Connection domain={domain} locale={locale} t={t} />
    </ol>
  );
}
