/** "Ages 12 to 14", or "Age 12" when a course is for one age only (#371). */
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { formatNumber, interpolate } from "@/lib/format";

export function agesText(
  min: number,
  max: number,
  locale: Locale,
  t: Pick<Dictionary, "nextgen">,
): string {
  return interpolate(min === max ? t.nextgen.oneAge : t.nextgen.ages, {
    min: formatNumber(min, locale),
    max: formatNumber(max, locale),
  });
}
