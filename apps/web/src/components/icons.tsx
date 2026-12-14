/**
 * Small inline SVG icons (stroke-based, inherit the text colour).
 * Decorative by default (aria-hidden); give the parent an accessible label.
 */
import type { ComponentProps } from "react";

type IconProps = ComponentProps<"svg">;

// Shared defaults: 20px, round strokes in the current text colour.
const base = {
  width: 20,
  height: 20,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
};

export const MoonIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M20.7 13.4A9 9 0 0 1 10.6 3.3a9 9 0 1 0 10.1 10.1Z" />
  </svg>
);

export const SunIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" />
  </svg>
);

export const YouTubeIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <rect x="2" y="5" width="20" height="14" rx="4" fill="#ff0033" stroke="none" />
    <path d="m10 9 5 3-5 3Z" fill="#fff" stroke="none" />
  </svg>
);

export const LinkedInIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <rect x="3" y="3" width="18" height="18" rx="3" fill="#0a66c2" stroke="none" />
    <path d="M8 10.5v6m0-9v.1m3.5 8.9v-6m0 2.5c0-3.3 5-3.3 5 0v3.5" stroke="#fff" />
  </svg>
);

export const FacebookIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <rect x="2" y="2" width="20" height="20" rx="5" fill="#1877f2" stroke="none" />
    <path
      d="M14.5 22v-7.5h2.6l.4-3h-3V9.6c0-.9.3-1.5 1.5-1.5h1.6V5.4a21 21 0 0 0-2.4-.1c-2.4 0-4 1.4-4 4.1v2.1H8.6v3h2.6V22Z"
      fill="#fff"
      stroke="none"
    />
  </svg>
);

/** "Opens elsewhere" arrow; mirrored automatically in RTL. */
export const ArrowOutIcon = (p: IconProps) => (
  <svg {...base} width={14} height={14} {...p} className={`rtl:-scale-x-100 ${p.className ?? ""}`}>
    <path d="M7 17 17 7M8 7h9v9" />
  </svg>
);

/** Forward arrow ("go"); mirrored in RTL so it always points in reading direction. */
export const ArrowForwardIcon = (p: IconProps) => (
  <svg {...base} width={18} height={18} {...p} className={`rtl:-scale-x-100 ${p.className ?? ""}`}>
    <path d="M5 12h14m-6-6 6 6-6 6" />
  </svg>
);

export const CheckIcon = (p: IconProps) => (
  <svg {...base} width={18} height={18} {...p}>
    <path d="m5 12 5 5 9-10" />
  </svg>
);

export const MenuIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M4 7h16M4 12h16M4 17h16" />
  </svg>
);
