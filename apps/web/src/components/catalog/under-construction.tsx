/**
 * "Under construction" view for products that aren't launched yet.
 *
 * Same spirit as the build game on edurima.com: three blocks in place and one
 * dashed outline where the next block (this feature) will go. Offers one email
 * when it opens (#454) and a way back to what's available today.
 */
import { LaunchAlert } from "@/components/catalog/launch-alert";
import { ArrowForwardIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { interpolate } from "@/lib/format";
import type { LaunchProduct } from "@/lib/launch";

/** Isometric scene: three solid blocks and a dashed "not built yet" block. */
function MissingBlock() {
  const S = 34;
  // One block's faces at (x, y): top, left, right.
  const faces = (x: number, y: number) => [
    `${x},${y} ${x + S},${y + S / 2} ${x},${y + S} ${x - S},${y + S / 2}`,
    `${x - S},${y + S / 2} ${x},${y + S} ${x},${y + 2 * S} ${x - S},${y + 1.5 * S}`,
    `${x},${y + S} ${x + S},${y + S / 2} ${x + S},${y + 1.5 * S} ${x},${y + 2 * S}`,
  ];
  const solid = [
    { x: 90, y: 60, c: ["#6f9bff", "#0956ff", "#0640c4"] },
    { x: 56, y: 77, c: ["#5fd6d4", "#00aaa9", "#007d7d"] },
    { x: 124, y: 77, c: ["#3a5b87", "#17365f", "#00132f"] },
  ];
  return (
    <svg viewBox="0 0 180 170" className="w-44" aria-hidden="true">
      <ellipse cx="90" cy="150" rx="70" ry="12" fill="var(--ink)" opacity="0.08" />
      {solid.map((b) =>
        faces(b.x, b.y).map((points, i) => (
          <polygon
            key={`${b.x}-${b.y}-${i}`}
            points={points}
            fill={b.c[i]}
            stroke="var(--ink)"
            strokeWidth={2}
            strokeLinejoin="round"
          />
        )),
      )}
      {/* The block that isn't built yet: a dashed sun-yellow outline on top. */}
      {faces(90, 26).map((points, i) => (
        <polygon
          key={`missing-${i}`}
          points={points}
          fill="var(--sun)"
          fillOpacity={0.15}
          stroke="var(--ink)"
          strokeWidth={2}
          strokeDasharray="5 4"
          strokeLinejoin="round"
        />
      ))}
    </svg>
  );
}

export function UnderConstruction({
  locale,
  t,
  name,
  description,
  product,
  path,
}: {
  locale: Locale;
  t: Dictionary;
  name: string;
  description: string;
  /** What the visitor can ask to hear about, and this page's address. */
  product: LaunchProduct;
  path: string;
}) {
  return (
    <div className="border-stroke bg-surface flex flex-col items-center gap-5 rounded-3xl border-2 border-dashed px-6 py-14 text-center">
      <MissingBlock />
      <span className="border-sun bg-sun/25 rounded-full border px-3 py-1 text-xs font-bold">
        {t.soon.badge}
      </span>
      <h2 className="font-display text-2xl font-extrabold sm:text-3xl">
        {interpolate(t.soon.title, { name })}
      </h2>
      <p className="text-ink-muted max-w-lg">{description}</p>
      <p className="text-ink-muted max-w-lg">{t.soon.body}</p>
      <LaunchAlert
        product={product}
        path={path}
        locale={locale}
        t={{ launch: t.launch, errors: t.errors }}
        className="items-center"
      />
      <ButtonLink href={`/${locale}/courses`} variant="secondary">
        {t.soon.alt}
        <ArrowForwardIcon />
      </ButtonLink>
    </div>
  );
}
