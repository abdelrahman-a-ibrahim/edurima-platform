/**
 * Upload of a large video in parts (#13), straight from the browser to storage.
 *
 * A lost connection costs one part (64 MiB), not the whole file: each part is
 * sent again a few times, with a fresh URL. Pure logic; the callers pass in how
 * to get a URL and how to send bytes, so tests need no network.
 */

/** Same limit as the API's VIDEO_MAX_BYTES default (checked there too). */
export const VIDEO_MAX_BYTES = 20 * 1024 ** 3;
const PARALLEL = 3;
const TRIES = 5;

/** What is wrong with the file, or null when it can be uploaded. */
export function videoProblem(file: { type: string; size: number }): "type" | "size" | null {
  if (file.type !== "video/mp4" || file.size === 0) return "type";
  return file.size > VIDEO_MAX_BYTES ? "size" : null;
}

export type PartUpload = {
  file: Blob;
  partBytes: number;
  partCount: number;
  /** A fresh upload URL for one part (null: the server refused). */
  partUrl: (number: number) => Promise<string | null>;
  /** Send the bytes; report how many went out; true when storage accepted them. */
  send: (url: string, body: Blob, onSent: (bytes: number) => void) => Promise<boolean>;
  onProgress: (percent: number) => void;
  /** True once the admin cancelled. */
  cancelled: () => boolean;
  /** Pause between tries (tests pass one that returns at once). */
  wait?: (ms: number) => Promise<void>;
};

/** Send every part, a few at a time; false when one kept failing or on cancel. */
export async function uploadParts(u: PartUpload): Promise<boolean> {
  const wait = u.wait ?? ((ms: number) => new Promise((r) => setTimeout(r, ms)));
  // Bytes sent per part, so a repeated part doesn't count twice.
  const sent = new Array<number>(u.partCount).fill(0);
  let next = 1;
  let failed = false;

  const report = (number: number, bytes: number) => {
    sent[number - 1] = bytes;
    const total = sent.reduce((a, b) => a + b, 0);
    u.onProgress(Math.min(100, Math.floor((total / u.file.size) * 100)));
  };

  async function sendPart(number: number): Promise<boolean> {
    const start = (number - 1) * u.partBytes;
    const body = u.file.slice(start, start + u.partBytes);
    for (let attempt = 0; attempt < TRIES && !failed && !u.cancelled(); attempt++) {
      // 2, 4, 8, 16 seconds: long enough for a router to come back.
      if (attempt > 0) await wait(2 ** attempt * 1000);
      const url = await u.partUrl(number).catch(() => null);
      if (url && (await u.send(url, body, (bytes) => report(number, bytes)))) {
        report(number, body.size);
        return true;
      }
      report(number, 0);
    }
    return false;
  }

  // Each worker takes the next part until none is left.
  async function worker() {
    while (next <= u.partCount && !failed && !u.cancelled()) {
      if (!(await sendPart(next++))) failed = true;
    }
  }
  await Promise.all(Array.from({ length: PARALLEL }, worker));
  return !failed && !u.cancelled();
}
