/** The weekly board: places, nicknames and points; the student's own row stands out (#377). */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { formatNumber } from "@/lib/format";
import type { Board } from "@/lib/points";

/** The first three places get a colour as well as their number. */
const TOP = ["bg-sun text-[#00132f]", "bg-teal text-white", "bg-coral text-white"];

export function BoardTable({
  rows,
  locale,
  t,
}: {
  rows: Board["rows"];
  locale: Locale;
  t: Dictionary["points"];
}) {
  return (
    <table className="w-full border-separate border-spacing-y-2 text-start">
      <thead>
        <tr className="text-ink-muted text-sm">
          {[t.place, t.nickname, t.pointsHead].map((head, i) => (
            <th
              key={head}
              scope="col"
              className={cn("px-3 font-semibold", i === 2 ? "text-end" : "text-start")}
            >
              {head}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr
            key={row.nickname_en}
            className={cn(
              "[&>td]:border-y-2 [&>td]:py-3 [&>td:first-child]:rounded-s-2xl [&>td:first-child]:border-s-2 [&>td:last-child]:rounded-e-2xl [&>td:last-child]:border-e-2",
              row.me
                ? "[&>td]:border-accent [&>td]:bg-accent/10 font-semibold"
                : "[&>td]:border-stroke [&>td]:bg-surface",
            )}
          >
            <td className="w-16 px-3">
              <span
                className={cn(
                  "grid size-9 place-items-center rounded-lg font-bold",
                  row.place <= 3 && "border-ink border-2",
                  TOP[row.place - 1],
                )}
              >
                {formatNumber(row.place, locale)}
              </span>
            </td>
            <td className="px-3">
              <bdi>{locale === "ar" ? row.nickname_ar : row.nickname_en}</bdi>
              {row.me && <span className="text-accent ms-2 text-sm">{t.you}</span>}
            </td>
            <td className="px-3 text-end tabular-nums">{formatNumber(row.points, locale)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
