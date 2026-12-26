"use client";
/**
 * The microphone or the camera for as long as one check runs (#467).
 *
 * The device is released when the check stops, when the page is left or put in the
 * background cache, and when the device goes away. The stream never leaves the hook's
 * user: nothing records it and nothing sends it.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { type DeviceProblem, deviceProblem } from "@/lib/device-check";

export function useDevice(kind: "audio" | "video") {
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [starting, setStarting] = useState(false);
  const [problem, setProblem] = useState<DeviceProblem | null>(null);
  const [devices, setDevices] = useState<{ id: string; label: string }[]>([]);
  const open = useRef<MediaStream | null>(null);
  // An answer to the permission question that comes after "Stop" is too late.
  const turn = useRef(0);

  const stop = useCallback(() => {
    turn.current += 1;
    open.current?.getTracks().forEach((track) => track.stop());
    open.current = null;
    setStream(null);
    setStarting(false);
  }, []);

  const start = useCallback(
    async (deviceId?: string) => {
      stop();
      const mine = turn.current;
      setProblem(null);
      setStarting(true);
      try {
        const wanted = deviceId ? { deviceId: { exact: deviceId } } : true;
        const got = await navigator.mediaDevices.getUserMedia({ [kind]: wanted });
        if (mine !== turn.current) {
          got.getTracks().forEach((track) => track.stop());
          return;
        }
        open.current = got;
        // Unplugged, or the permission was taken back.
        got.getTracks()[0]?.addEventListener("ended", stop);
        setStream(got);
        // Names are only given once the permission is there.
        const all = await navigator.mediaDevices.enumerateDevices();
        setDevices(
          all
            .filter((d) => d.kind === `${kind}input` && d.deviceId)
            .map((d) => ({ id: d.deviceId, label: d.label })),
        );
      } catch (error) {
        if (mine === turn.current) setProblem(deviceProblem(error));
      } finally {
        if (mine === turn.current) setStarting(false);
      }
    },
    [kind, stop],
  );

  // Leaving in any way switches the device off.
  useEffect(() => {
    window.addEventListener("pagehide", stop);
    return () => {
      window.removeEventListener("pagehide", stop);
      stop();
    };
  }, [stop]);

  return { stream, starting, problem, devices, start, stop };
}
