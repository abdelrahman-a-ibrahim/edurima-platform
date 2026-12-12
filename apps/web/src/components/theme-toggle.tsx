"use client";
/**
 * Light/dark switch. The choice is saved in localStorage ("edurima-theme") and
 * applied before paint by the inline script in the root layout, so there's no flash.
 */
import { useSyncExternalStore } from "react";

const KEY = "edurima-theme";

// Read the current theme from the <html> class (the source of truth after the boot script).
function subscribe(callback: () => void) {
  const observer = new MutationObserver(callback);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}
const isDark = () => document.documentElement.classList.contains("dark");

export function ThemeToggle({ label }: { label: string }) {
  const dark = useSyncExternalStore(subscribe, isDark, () => false);

  // Flip the class and remember the explicit choice.
  function toggle() {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem(KEY, next ? "dark" : "light");
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      aria-pressed={dark}
      className="text-ink hover:bg-surface rounded-lg p-2"
    >
      <span aria-hidden="true">{dark ? "☀" : "☾"}</span>
    </button>
  );
}

/** Inline script run before paint: applies the saved theme (light by default). */
export const themeBootScript = `try{if(localStorage.getItem("${KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`;
