/**
 * "Build cluster": Edurima's signature hero illustration.
 *
 * An isometric stack of blocks (nine on the base, like the build game on
 * edurima.com) with a sun-yellow block dropping into place: learning as
 * building, one block at a time. Drawn in code (no stock art), with thick ink
 * outlines for a hand-made, cartoon feel. Floating chips around it show the
 * whole business at a glance: a terminal "kubectl get trainings" lists every
 * product, Running when launched and Pending while still being built (driven by
 * the feature flags), plus chips that rotate through every product (see
 * hero-showcase.tsx).
 *
 * Decorative: the whole figure is aria-hidden; the hero text carries the message.
 */
import { features, type ProductKey } from "@/config/features";
import type { Dictionary } from "@/i18n/get-dictionary";

import { HeroShowcase, type ShowcaseItem } from "./hero-showcase";

// Size of one block edge in SVG units, and where the grid origin sits.
const S = 52;
const ORIGIN = { x: 250, y: 150 };

// Face colours per block style: [top, left side, right side].
const PALETTES = {
  blue: ["#6f9bff", "#0956ff", "#0640c4"],
  teal: ["#5fd6d4", "#00aaa9", "#007d7d"],
  navy: ["#3a5b87", "#17365f", "#00132f"],
  sun: ["#ffe08a", "#ffc83d", "#e0a400"],
} as const;
type Palette = keyof typeof PALETTES;

/** Screen position of the block at grid cell (i, j) on layer k (isometric projection). */
function project(i: number, j: number, k: number) {
  return { x: ORIGIN.x + (i - j) * S, y: ORIGIN.y + ((i + j) * S) / 2 - k * S };
}

/** One isometric block: three outlined faces. */
function Block({ i, j, k, palette }: { i: number; j: number; k: number; palette: Palette }) {
  const { x, y } = project(i, j, k);
  const [top, left, right] = PALETTES[palette];
  const h = S / 2;
  return (
    <g stroke="var(--ink)" strokeWidth={2.5} strokeLinejoin="round">
      {/* Top face (lightest), then the two sides. */}
      <polygon points={`${x},${y} ${x + S},${y + h} ${x},${y + S} ${x - S},${y + h}`} fill={top} />
      <polygon
        points={`${x - S},${y + h} ${x},${y + S} ${x},${y + 2 * S} ${x - S},${y + h + S}`}
        fill={left}
      />
      <polygon
        points={`${x},${y + S} ${x + S},${y + h} ${x + S},${y + h + S} ${x},${y + 2 * S}`}
        fill={right}
      />
    </g>
  );
}

// The cluster layout: (i, j, k, palette). Listed back-to-front so nearer blocks
// are painted over farther ones (painter's algorithm).
const BLOCKS: [number, number, number, Palette][] = [
  // Base layer: 3 x 3 = nine blocks.
  [0, 0, 0, "navy"],
  [1, 0, 0, "blue"],
  [0, 1, 0, "teal"],
  [2, 0, 0, "teal"],
  [1, 1, 0, "navy"],
  [0, 2, 0, "blue"],
  [2, 1, 0, "blue"],
  [1, 2, 0, "teal"],
  [2, 2, 0, "navy"],
  // Second layer.
  [0, 0, 1, "blue"],
  [1, 0, 1, "teal"],
  [0, 1, 1, "navy"],
  [1, 1, 1, "blue"],
];

// Terminal rows: resource-style names (code stays English) for every product.
const TRAININGS: { key: ProductKey; name: string }[] = [
  { key: "liveCourses", name: "live-courses" },
  { key: "recordedCourses", name: "recorded-courses" },
  { key: "workshops", name: "live-workshops" },
  { key: "labs", name: "hands-on-labs" },
  { key: "consulting", name: "team-training" },
  { key: "nextgen", name: "nextgen-9-17" },
];

export function BuildCluster({ t }: { t: Pick<Dictionary, "hero" | "products"> }) {
  // One entry per product, with its live status from the feature flags.
  const items: ShowcaseItem[] = TRAININGS.map(({ key, name }) => ({
    key,
    resource: name,
    name: t.products[key].name,
    perk: t.hero.perks[key],
    status: features[key],
  }));
  const liveLabel = t.hero.live;
  const soonLabel = t.hero.soon;

  return (
    <div className="relative mx-auto aspect-[5/5] w-full max-w-lg" aria-hidden="true">
      <svg viewBox="0 -60 500 520" className="size-full overflow-visible">
        {/* Soft ground shadow under the cluster. */}
        <ellipse cx="250" cy="352" rx="190" ry="34" fill="var(--ink)" opacity="0.08" />
        {BLOCKS.map(([i, j, k, p]) => (
          <Block key={`${i}-${j}-${k}`} i={i} j={j} k={k} palette={p} />
        ))}
        {/* The block being placed: drops in with a bounce (disabled with reduced motion). */}
        <g className="animate-block-drop">
          <Block i={0} j={0} k={2} palette="sun" />
        </g>
      </svg>

      {/* Floating cards that present every product in turn (client component). */}
      <HeroShowcase items={items} liveLabel={liveLabel} soonLabel={soonLabel} />
    </div>
  );
}
