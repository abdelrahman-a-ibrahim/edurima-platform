"use client";
/**
 * The floating cards around the hero blocks, telling the whole business in turn.
 *
 * One timer drives all three cards so they always tell the same story:
 * - the terminal ("kubectl get trainings") highlights the current product's row,
 * - the status chip next to the blocks shows that product (LIVE or Soon),
 * - the chip under the blocks shows that product's key benefit.
 * Only two chips are ever shown, so the hero stays calm. Rotation pauses on
 * hover and is off entirely for people who prefer reduced motion.
 */
import { type ReactNode, useEffect, useState } from "react";

import type { FeatureKey, FeatureStatus } from "@/config/features";
import { cn } from "@/lib/cn";

export type ShowcaseItem = {
  key: FeatureKey;
  /** Resource-style name shown in the terminal (code stays English). */
  resource: string;
  /** Localised product name and benefit. */
  name: string;
  perk: string;
  status: FeatureStatus;
};

// Accent colour per product (same as the products grid on the home page).
const TONES: Record<FeatureKey, string> = {
  liveCourses: "bg-accent",
  recordedCourses: "bg-slogan-1",
  workshops: "bg-coral",
  labs: "bg-teal",
  consulting: "bg-sun",
};

// How long each product stays on screen.
const STEP_MS = 3500;

/** A floating card positioned around the illustration (logical sides: mirrors in RTL). */
function Floating({ className, children }: { className: string; children: ReactNode }) {
  return (
    <div
      className={`border-ink bg-surface absolute rounded-xl border-2 shadow-[var(--shadow-chunky-sm)] ${className}`}
    >
      {children}
    </div>
  );
}

export function HeroShowcase({
  items,
  liveLabel,
  soonLabel,
}: {
  items: ShowcaseItem[];
  liveLabel: string;
  soonLabel: string;
}) {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);

  // Advance every STEP_MS unless paused or the visitor prefers reduced motion.
  useEffect(() => {
    if (paused || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = window.setInterval(() => setIndex((i) => (i + 1) % items.length), STEP_MS);
    return () => window.clearInterval(timer);
  }, [paused, items.length]);

  const current = items[index];
  const live = current.status === "available";

  return (
    <div
      className="absolute inset-0"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
    >
      {/* Terminal: outer side of the hero, above the blocks; current row highlighted. */}
      <Floating className="animate-float -end-2 -top-12 p-2 font-mono text-[9px] leading-4 sm:-end-4 sm:-top-12 sm:p-3 sm:text-[11px] sm:leading-5">
        <div dir="ltr" className="text-start">
          <p className="text-ink-muted">$ kubectl get trainings</p>
          {items.map((item, i) => {
            const running = item.status === "available";
            return (
              <p
                key={item.key}
                className={cn(
                  "-mx-1 flex items-center gap-2 rounded px-1 transition-colors duration-500",
                  i === index && "bg-surface-2",
                )}
              >
                <span className="w-28 sm:w-32">
                  {i === index ? "▸ " : "  "}
                  {item.resource}
                </span>
                <span className={`size-2 rounded-full ${running ? "bg-success" : "bg-sun"}`} />
                <span className={running ? "text-success" : "text-ink-muted"}>
                  {running ? "Running" : "Pending"}
                </span>
              </p>
            );
          })}
        </div>
      </Floating>

      {/* Status chip next to the blocks: the product currently shown. */}
      <Floating className="animate-float start-0 top-[24%] hidden items-center gap-2 px-3 py-2 text-xs [animation-delay:1.2s] sm:flex">
        <span
          key={`dot-${current.key}`}
          className={cn("size-2.5 rounded-full", live ? "animate-ping-dot bg-coral" : "bg-sun")}
        />
        <span key={`status-${current.key}`} className="animate-fade-in flex items-center gap-2">
          <span className={cn("font-bold", live ? "text-coral" : "text-ink")}>
            {live ? liveLabel : soonLabel}
          </span>
          <span className="text-ink-muted">{current.name}</span>
        </span>
      </Floating>

      {/* Benefit chip under the blocks: seats meter for live courses, a coloured block otherwise. */}
      <Floating className="animate-float inset-x-0 bottom-[5%] mx-auto flex w-fit items-center gap-2 px-3 py-2 text-xs [animation-delay:2.4s]">
        <span key={`perk-${current.key}`} className="animate-fade-in flex items-center gap-2">
          {current.key === "liveCourses" ? (
            <span className="flex gap-0.5">
              {Array.from({ length: 8 }, (_, n) => (
                <span
                  key={n}
                  className={`border-ink size-2.5 rounded-[3px] border ${n < 6 ? "bg-teal" : "bg-surface"}`}
                />
              ))}
            </span>
          ) : (
            <span className={cn("border-ink size-3 rounded-[4px] border", TONES[current.key])} />
          )}
          <span className="font-semibold">{current.perk}</span>
        </span>
      </Floating>
    </div>
  );
}
