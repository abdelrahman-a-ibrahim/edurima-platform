/** hls.js ships no types for its small build (no subtitles, no DRM); they are the same. */
declare module "hls.js/light" {
  export * from "hls.js";
  export { default } from "hls.js";
}
