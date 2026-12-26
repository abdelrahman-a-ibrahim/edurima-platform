/**
 * Decisions of the device check (#467), apart from the browser so they can be
 * tested: why a device didn't start, how loud a sound is, how good a connection is.
 */

/** Why the microphone or camera didn't start. */
export type DeviceProblem = "denied" | "missing" | "busy" | "unsupported" | "other";

/** From the error of `getUserMedia`. Browsers agree on these names. */
export function deviceProblem(error: unknown): DeviceProblem {
  const name = error instanceof Error || error instanceof DOMException ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "missing";
  // Windows: another program holds the device.
  if (name === "NotReadableError" || name === "AbortError") return "busy";
  // Browsers inside other apps have no `mediaDevices` at all.
  if (name === "TypeError") return "unsupported";
  return "other";
}

/** Quieter than this many decibels below the loudest possible is silence. */
const QUIET_DB = -60;

/** How loud a piece of sound is, 0 to 100, the way ears hear it. */
export function loudness(samples: Float32Array): number {
  const sum = samples.reduce((total, x) => total + x * x, 0);
  if (sum === 0) return 0;
  const db = 10 * Math.log10(sum / samples.length);
  return Math.round(Math.min(100, Math.max(0, (1 - db / QUIET_DB) * 100)));
}

/** A voice at a normal distance is louder than this; a quiet room is not. */
export const HEARD_AT = 35;

export type ConnectionResult = "good" | "slow" | "blocked" | "unreachable";

/** A lecture still works with this delay, but people start to talk over each other. */
const SLOW_MS = 400;

/**
 * What the measurements mean.
 *
 * @param times milliseconds of each answered request; empty when none was answered
 * @param socket whether the permanent connection of a lecture could be opened
 */
export function connectionResult(times: number[], socket: boolean): ConnectionResult {
  if (times.length === 0) return "unreachable";
  if (!socket) return "blocked";
  return median(times) > SLOW_MS ? "slow" : "good";
}

/** The one in the middle: one slow answer among five says little. */
export function median(times: number[]): number {
  return [...times].sort((a, b) => a - b)[Math.floor(times.length / 2)] ?? 0;
}
