/**
 * The saved theme, shared by the root layout and the theme switch.
 *
 * Keep this file free of "use client". The layout puts the script inside <head>;
 * from a client file its text arrives as a reference to a chunk, and when that
 * chunk was not loaded yet React read <head> twice, lost its place in the page
 * and rendered everything again (error #418, #364).
 */

/** Where the browser remembers the choice. */
export const THEME_KEY = "edurima-theme";

/** Inline script run before paint: applies the saved theme (light by default). */
export const themeBootScript = `try{if(localStorage.getItem("${THEME_KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`;
