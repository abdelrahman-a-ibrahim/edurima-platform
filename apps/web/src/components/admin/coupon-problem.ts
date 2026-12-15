/** Coupon API errors in the admin's language (#115). */
import type { Dictionary } from "@/i18n/get-dictionary";
import { errorMessage, type Problem } from "@/lib/api/errors";

const REASONS: Record<string, keyof Dictionary["adminCoupons"]> = {
  code_taken: "errCodeTaken",
  bad_percent: "errBadPercent",
  bad_fixed: "errBadFixed",
  bad_dates: "errBadDates",
  coupon_in_use: "errInUse",
  below_used_count: "errBelowUsed",
};

export function couponProblem(
  t: Pick<Dictionary, "adminCoupons" | "errors">,
  problem: Problem | undefined,
): string {
  const key = problem?.reason ? REASONS[problem.reason] : undefined;
  return key ? t.adminCoupons[key] : errorMessage(t, problem);
}
