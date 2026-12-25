/** Signed segment addresses that stay fresh while a long video plays (#14). */
import { describe, expect, it, vi } from "vitest";

import { parsePlaylist, SegmentUrls } from "./stream";

/** A playlist of two segments whose signature changes on every load. */
const playlist = (version: number) => `#EXTM3U
#EXT-X-KEY:METHOD=AES-128,URI="key"
#EXTINF:6.0,
https://storage/seg_0.ts?sig=${version}
#EXTINF:2.0,
https://storage/seg_1.ts?sig=${version}
#EXT-X-EDURIMA-RENEW:180
#EXT-X-ENDLIST
`;

describe("SegmentUrls", () => {
  it("loads a playlist once, and again when its addresses get old", async () => {
    let time = 0;
    let version = 0;
    const load = vi.fn(async () => playlist(++version));
    const urls = new SegmentUrls(load, () => time);
    expect(await urls.get("720p.m3u8", 0)).toBe("https://storage/seg_0.ts?sig=1");
    time = 179_000;
    expect(await urls.get("720p.m3u8", 1)).toBe("https://storage/seg_1.ts?sig=1");
    expect(load).toHaveBeenCalledTimes(1);
    // After a night on pause the next segment still loads.
    time = 8 * 3_600_000;
    expect(await urls.get("720p.m3u8", 1)).toBe("https://storage/seg_1.ts?sig=2");
  });

  it("shares one request between segments, and tries again after a failure", async () => {
    const load = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue(playlist(1));
    const urls = new SegmentUrls(load);
    await expect(urls.get("a", 0)).rejects.toThrow("offline");
    await Promise.all([urls.get("a", 0), urls.get("a", 1)]);
    expect(load).toHaveBeenCalledTimes(2);
  });

  it("fails for a segment that does not exist", async () => {
    await expect(new SegmentUrls(async () => playlist(1)).get("a", 9)).rejects.toThrow();
  });
});

describe("parsePlaylist", () => {
  it("falls back to a short life without the tag", () => {
    expect(parsePlaylist("#EXTM3U\na.ts").renewSeconds).toBe(60);
  });
});
