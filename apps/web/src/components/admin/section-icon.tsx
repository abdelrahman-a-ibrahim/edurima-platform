/** Icon for each admin section (#219), drawn on a coloured tile. */
import {
  BookIcon,
  BuildingIcon,
  CalendarIcon,
  ChartIcon,
  ChatIcon,
  ClipboardIcon,
  GameIcon,
  LayersIcon,
  LockIcon,
  MailIcon,
  VideoIcon,
  ReceiptIcon,
  SettingsIcon,
  ShieldIcon,
  StarIcon,
  TeachIcon,
  TicketIcon,
  TrophyIcon,
  UsersIcon,
} from "@/components/icons";
import { cn } from "@/lib/cn";

import type { AdminSection } from "./sections";

const ICONS = {
  orders: ReceiptIcon,
  sales: ChartIcon,
  courses: BookIcon,
  cohorts: CalendarIcon,
  enrollments: UsersIcon,
  people: UsersIcon,
  coupons: TicketIcon,
  leads: MailIcon,
  videos: VideoIcon,
  series: LayersIcon,
  community: ChatIcon,
  protection: LockIcon,
  young: UsersIcon,
  games: GameIcon,
  points: TrophyIcon,
  organisations: BuildingIcon,
  projects: ClipboardIcon,
  reviews: StarIcon,
  instructors: TeachIcon,
  settings: SettingsIcon,
  emails: MailIcon,
  audit: ShieldIcon,
} as const;

export function SectionIcon({
  section,
  size = "md",
}: {
  section: Pick<AdminSection, "icon" | "tone">;
  size?: "sm" | "md";
}) {
  const Icon = ICONS[section.icon];
  return (
    <span
      aria-hidden
      className={cn(
        "border-ink grid shrink-0 place-items-center rounded-lg border-2 text-white",
        section.tone,
        // Yellow needs dark ink for contrast.
        section.tone === "bg-sun" && "text-ink",
        size === "sm" ? "size-7" : "size-11",
      )}
    >
      <Icon width={size === "sm" ? 15 : 20} height={size === "sm" ? 15 : 20} />
    </span>
  );
}
