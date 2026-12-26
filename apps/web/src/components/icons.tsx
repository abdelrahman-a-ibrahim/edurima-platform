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

export const StarIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="m12 3 2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 16.8l-5.4 2.9 1.1-6.1L3.2 9.4l6.1-.8Z" />
  </svg>
);

export const TrophyIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M7 4h10v6a5 5 0 0 1-10 0Z" />
    <path d="M7 6H4v1a3 3 0 0 0 3 3M17 6h3v1a3 3 0 0 1-3 3M12 15v3M8 21h8M9 21c0-2 1-3 3-3s3 1 3 3" />
  </svg>
);

export const GameIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M7 7h10a5 5 0 0 1 5 5v2a3 3 0 0 1-5.4 1.8L15.5 14h-7l-1.1 1.8A3 3 0 0 1 2 14v-2a5 5 0 0 1 5-5Z" />
    <path d="M8 9v3M6.5 10.5h3M15 10h.01M17.5 11.5h.01" />
  </svg>
);

export const BuildingIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M5 21V5l7-2 7 2v16M3 21h18M10 21v-4h4v4M9 8h.01M15 8h.01M9 12h.01M15 12h.01" />
  </svg>
);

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

// Admin and account menu icons (#219).
export const ReceiptIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M6 3h12v18l-3-2-3 2-3-2-3 2Z" />
    <path d="M9 8h6M9 12h6" />
  </svg>
);

export const ChatIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M21 12a8 8 0 0 1-8 8H4l2.2-3A8 8 0 1 1 21 12Z" />
    <path d="M9 11h8m-8 4h5" />
  </svg>
);

export const BookIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2Z" />
    <path d="M4 19V5M9 7h6" />
  </svg>
);

/** Stacked layers: a series of courses (#324). */
export const LayersIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="m12 3 9 5-9 5-9-5Z" />
    <path d="m3 12.5 9 5 9-5M3 17l9 5 9-5" />
  </svg>
);

/** A clipboard with a list: work to follow (#385). */
export const ClipboardIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <rect x="5" y="4" width="14" height="17" rx="2" />
    <path d="M9 4V3h6v1M9 11h6M9 15h4" />
  </svg>
);

export const CalendarIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <rect x="3" y="5" width="18" height="16" rx="2" />
    <path d="M3 10h18M8 3v4M16 3v4" />
  </svg>
);

export const UsersIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <circle cx="9" cy="8" r="3.5" />
    <path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6" />
  </svg>
);

export const ChartIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M4 4v16h16" />
    <path d="M8 16v-4M12 16V8M16 16v-6" />
  </svg>
);

export const TicketIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M3 8a2 2 0 0 0 0 4v0a2 2 0 0 0 0 4v2h18v-2a2 2 0 0 1 0-4 2 2 0 0 1 0-4V6H3Z" />
    <path d="M14 6v12" strokeDasharray="2 2" />
  </svg>
);

export const VideoIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M3 6h12v12H3Z" />
    <path d="m15 11 6-4v10l-6-4" />
  </svg>
);

export const MailIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M4 6h16v12H4Z" />
    <path d="m4 7 8 6 8-6" />
  </svg>
);

export const ShieldIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M12 3 4 6v6c0 4.5 3.4 8 8 9 4.6-1 8-4.5 8-9V6Z" />
  </svg>
);

export const TeachIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M3 4h18M5 4v11h14V4M12 15v5M8 20h8M9 11l2-2 2 1 2-3" />
  </svg>
);

export const LogoutIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10" />
  </svg>
);

export const ChevronDownIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="m6 9 6 6 6-6" />
  </svg>
);

export const SettingsIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M4 7h10M18 7h2M4 17h2M10 17h10" />
    <circle cx="16" cy="7" r="2" />
    <circle cx="8" cy="17" r="2" />
  </svg>
);

export const LockIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M6 11h12v9H6Z" />
    <path d="M8 11V8a4 4 0 0 1 8 0v3" />
  </svg>
);

export const PlayIcon = (p: IconProps) => (
  <svg {...base} {...p}>
    <path d="M8 5v14l11-7Z" />
  </svg>
);
