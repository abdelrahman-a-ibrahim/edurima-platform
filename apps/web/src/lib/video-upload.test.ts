// @vitest-environment node
/** Uploading a video in parts (#13): order, retries, progress and cancelling. */
import { describe, expect, it, vi } from "vitest";

import { type PartUpload, uploadParts, VIDEO_MAX_BYTES, videoProblem } from "./video-upload";

/** An upload of ten bytes in parts of four, with a storage that always accepts. */
function upload(changes: Partial<PartUpload> = {}): PartUpload {
  return {
    file: new Blob(["0123456789"]),
    partBytes: 4,
    partCount: 3,
    partUrl: async (n) => `https://storage/${n}`,
    send: async () => true,
    onProgress: () => {},
    cancelled: () => false,
    wait: async () => {},
    ...changes,
  };
}

describe("uploadParts", () => {
  it("cuts the file so that the parts make the whole again", async () => {
    const parts: Record<string, string> = {};
    const send = async (url: string, body: Blob) => {
      parts[url] = await new Response(body).text();
      return true;
    };
    expect(await uploadParts(upload({ send }))).toBe(true);
    expect(parts).toEqual({
      "https://storage/1": "0123",
      "https://storage/2": "4567",
      "https://storage/3": "89",
    });
  });

  it("sends a failed part again with a new URL and ends at 100%", async () => {
    let broken = 2;
    const partUrl = vi.fn(async (n: number) => `https://storage/${n}`);
    const seen: number[] = [];
    const ok = await uploadParts(
      upload({
        partUrl,
        send: async (url) => !(url.endsWith("/2") && broken-- > 0),
        onProgress: (p) => seen.push(p),
      }),
    );
    expect(ok).toBe(true);
    expect(partUrl.mock.calls.filter(([n]) => n === 2)).toHaveLength(3);
    expect(seen.at(-1)).toBe(100);
  });

  it("gives up when a part keeps failing", async () => {
    const partUrl = async () => {
      throw new Error("offline");
    };
    expect(await uploadParts(upload({ partUrl }))).toBe(false);
  });

  it("stops when the admin cancels", async () => {
    const send = vi.fn(async () => true);
    expect(await uploadParts(upload({ send, cancelled: () => true }))).toBe(false);
    expect(send).not.toHaveBeenCalled();
  });
});

describe("videoProblem", () => {
  it("accepts MP4 up to the limit only", () => {
    expect(videoProblem({ type: "video/mp4", size: VIDEO_MAX_BYTES })).toBeNull();
    expect(videoProblem({ type: "video/mp4", size: VIDEO_MAX_BYTES + 1 })).toBe("size");
    expect(videoProblem({ type: "video/webm", size: 5 })).toBe("type");
    expect(videoProblem({ type: "video/mp4", size: 0 })).toBe("type");
  });
});
