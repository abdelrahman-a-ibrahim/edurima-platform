"use client";
/**
 * Light/dark switch (pill button with moon/sun icon, as on edurima.com).
 * The choice is saved in localStorage ("edurima-theme") and applied before
 * paint by the inline script in the root layout, so there's no flash.
 */
import { useSyncExternalStore } from "react";

import { MoonIcon, SunIcon } from "@/components/icons";
import { buttonClass } from "@/components/ui/button";

const KEY = "edurima-theme";

// The <html> class is the source of truth; re-render when it changes.
function subscribe(callback: () => void) {
  const observer = new MutationObserver(callback);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}
const isDark = () => document.documentElement.classList.contains("dark");

export function ThemeToggle({ toDark, toLight }: { toDark: string; toLight: string }) {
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
      aria-label={dark ? toLight : toDark}
      aria-pressed={dark}
      className={buttonClass("pill", "size-10 p-0")}
    >
      {dark ? <SunIcon /> : <MoonIcon />}
    </button>
  );
}

/** Inline script run before paint: applies the saved theme (light by default). */
export const themeBootScript = `try{if(localStorage.getItem("${KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`;
