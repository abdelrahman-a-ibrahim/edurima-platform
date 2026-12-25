"use client";

/**
 * Opens the question a link points to (`/help#refund`). Browsers scroll to a
 * closed <details> but leave it closed, so the reader would see no answer.
 */
import { useEffect } from "react";

/** Open the question named in the address, if there is one. */
function openLinked(): void {
  const target = document.getElementById(window.location.hash.slice(1));
  if (target instanceof HTMLDetailsElement) target.open = true;
}

export function OpenLinked() {
  useEffect(() => {
    openLinked();
    // A second link on the same page changes only the hash.
    window.addEventListener("hashchange", openLinked);
    return () => window.removeEventListener("hashchange", openLinked);
  }, []);
  return null;
}
