"use client";

/**
 * Goes to the card a link points to (`/settings#sign-ins`, #468). The cards arrive
 * after the rest of the page, so the browser often looks for the place too early.
 */
import { useEffect } from "react";

export function ScrollToLinked() {
  useEffect(() => {
    const target = document.getElementById(window.location.hash.slice(1));
    // Not when the browser found it, or when the reader scrolled already.
    if (window.scrollY === 0) target?.scrollIntoView();
  }, []);
  return null;
}
