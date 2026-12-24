/**
 * Goes to `path` with a full page load, for the moments when the session changes
 * (login, logout, renewal).
 *
 * `router.replace(path)` followed by `router.refresh()` is a race: the refresh can
 * win and re-render the page we are leaving, so a student who had just logged in
 * sometimes stayed on the login form. A full load can't race, and it also drops
 * pages the router remembered for the previous session.
 */
export function replaceWithFullLoad(path: string): void {
  window.location.replace(path);
}
