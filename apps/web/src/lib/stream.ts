/**
 * Fresh segment addresses for the course video player (#14).
 *
 * Segment addresses are signed for minutes, but an HLS player reads a playlist
 * once and would use old addresses an hour later. So the player asks this class
 * for the address of each segment: it keeps the playlist of each quality and
 * loads it again once the time the API announced (RENEW_TAG) has passed.
 */

/** Added by the API: seconds after which the playlist should be loaded again. */
const RENEW_TAG = "#EXT-X-EDURIMA-RENEW:";
/** Without the tag (it should be there), don't trust an address for long. */
const DEFAULT_RENEW_SECONDS = 60;

type Playlist = { segments: string[]; staleAt: number };

/** Segment addresses in order, and how long they may be used. */
export function parsePlaylist(text: string): { segments: string[]; renewSeconds: number } {
  const lines = text.split("\n").map((l) => l.trim());
  const tag = lines.find((l) => l.startsWith(RENEW_TAG));
  return {
    segments: lines.filter((l) => l && !l.startsWith("#")),
    renewSeconds: Number(tag?.slice(RENEW_TAG.length)) || DEFAULT_RENEW_SECONDS,
  };
}

export class SegmentUrls {
  private playlists = new Map<string, Playlist>();
  private loading = new Map<string, Promise<Playlist>>();

  /** `load` fetches a playlist as text, with the visitor's session. */
  constructor(
    private readonly load: (url: string) => Promise<string>,
    private readonly now: () => number = Date.now,
  ) {}

  /** Address of one segment that is valid now. */
  async get(playlistUrl: string, index: number): Promise<string> {
    const kept = this.playlists.get(playlistUrl);
    const playlist = kept && this.now() < kept.staleAt ? kept : await this.renew(playlistUrl);
    const url = playlist.segments[index];
    if (!url) throw new Error(`no segment ${index}`);
    return url;
  }

  /** Load the playlist again; several waiting segments share one request. */
  private renew(playlistUrl: string): Promise<Playlist> {
    let running = this.loading.get(playlistUrl);
    if (!running) {
      const askedAt = this.now();
      running = this.load(playlistUrl)
        .then((text) => {
          const { segments, renewSeconds } = parsePlaylist(text);
          const playlist = { segments, staleAt: askedAt + renewSeconds * 1000 };
          this.playlists.set(playlistUrl, playlist);
          return playlist;
        })
        .finally(() => this.loading.delete(playlistUrl));
      this.loading.set(playlistUrl, running);
    }
    return running;
  }
}
