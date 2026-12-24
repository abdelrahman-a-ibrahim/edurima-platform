/**
 * Guess whether developer tools are docked in this window (#172).
 *
 * A deterrent, not protection: undocked tools, other browsers and recording
 * software are invisible to a page. Zoom shrinks the page equally in both
 * directions, docked tools in one, so only the difference between the two counts.
 */
export function devtoolsLikelyOpen(w: {
  outerWidth: number;
  outerHeight: number;
  innerWidth: number;
  innerHeight: number;
}): boolean {
  // Phones report no outer size, or the same as the page.
  if (!w.outerWidth || !w.outerHeight || !w.innerWidth || !w.innerHeight) return false;
  // Tabs, address bar and bookmarks.
  const toolbar = 120;
  const across = w.outerWidth / w.innerWidth;
  const down = Math.max(1, w.outerHeight - toolbar) / w.innerHeight;
  // Side panels and tall toolbars stay below this; docked tools go above it.
  const limit = 1.35;
  return across / down > limit || down / across > limit;
}
