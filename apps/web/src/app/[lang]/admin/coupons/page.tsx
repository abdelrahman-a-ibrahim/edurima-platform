/**
 * Admin coupons (#115): create discount codes and switch them on or off.
 * Each row shows the discount, usage against the limit, validity dates and
 * the group it's limited to. Used coupons keep their terms (no deleting).
 */
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { connection } from "next/server";
import { Suspense } from "react";

import { CouponForm } from "@/components/admin/coupon-form";
import { CouponToggle } from "@/components/admin/coupon-toggle";
import { isLocale, type Locale } from "@/i18n/config";
import { getDictionary } from "@/i18n/get-dictionary";
import { cn } from "@/lib/cn";
import { listCohorts, listCoupons, listCourses, listSeries } from "@/lib/admin";
import { formatDate, formatMoney, formatNumber, interpolate } from "@/lib/format";

export async function generateMetadata({
  params,
}: PageProps<"/[lang]/admin/coupons">): Promise<Metadata> {
  const { lang } = await params;
  if (!isLocale(lang)) return {};
  return { title: (await getDictionary(lang)).adminCoupons.title };
}

/** Form and list (request-time data). */
async function Coupons({ locale }: { locale: Locale }) {
  await connection();
  const [t, coupons, cohorts, courses, series] = await Promise.all([
    getDictionary(locale),
    listCoupons(),
    listCohorts(),
    listCourses(),
    listSeries(),
  ]);
  const c = t.adminCoupons;
  if (!coupons.ok) return <p className="text-ink-muted mt-8">{c.unavailable}</p>;
  const ar = locale === "ar";
  // What a coupon can be limited to: a group, a recorded course (#30), or a series (#326).
  const cohortName = new Map([
    ...(cohorts.ok ? cohorts.data : []).map((g) => [g.id, ar ? g.name_ar : g.name_en] as const),
    ...(courses.ok ? courses.data : [])
      .filter((x) => x.kind === "recorded")
      .map((x) => [x.id, ar ? x.title_ar : x.title_en] as const),
    ...(series.ok ? series.data : []).map(
      (x) => [x.id, `${t.checkout.series.name}: ${ar ? x.title_ar : x.title_en}`] as const,
    ),
  ]);
  const zone = "Africa/Cairo";

  return (
    <div className="mt-6 flex flex-col gap-8">
      <CouponForm
        cohorts={[...cohortName].map(([id, name]) => ({ id, name }))}
        t={{ adminCoupons: c, errors: t.errors }}
      />

      {coupons.data.length === 0 ? (
        <p className="text-ink-muted">{c.empty}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {coupons.data.map((k) => (
            <li
              key={k.id}
              className={cn(
                "bg-surface flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 p-4",
                k.is_active ? "border-stroke" : "border-stroke border-dashed opacity-70",
              )}
            >
              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-2">
                  <bdi dir="ltr" className="font-mono text-lg font-bold">
                    {k.code}
                  </bdi>
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-xs font-semibold",
                      k.is_active
                        ? "border-success/40 bg-success/10 text-success"
                        : "border-stroke bg-surface-2",
                    )}
                  >
                    {k.is_active ? c.active : c.inactive}
                  </span>
                </div>
                <p className="text-sm">
                  {/* The discount itself. */}
                  {k.kind === "percent"
                    ? `${formatNumber(k.value, locale)}%`
                    : formatMoney(k.value, k.currency ?? "EGP", locale)}
                  {" · "}
                  {k.max_uses
                    ? interpolate(c.used, {
                        used: formatNumber(k.used_count, locale),
                        max: formatNumber(k.max_uses, locale),
                      })
                    : interpolate(c.usedUnlimited, { used: formatNumber(k.used_count, locale) })}
                  {k.applies_to_item_id && ` · ${cohortName.get(k.applies_to_item_id) ?? ""}`}
                </p>
                <p className="text-ink-muted text-xs">
                  {/* Dates only when the coupon has any. */}
                  {k.starts_at || k.expires_at
                    ? interpolate(c.validity, {
                        from: k.starts_at ? formatDate(k.starts_at, locale, zone) : c.anytime,
                        to: k.expires_at ? formatDate(k.expires_at, locale, zone) : c.anytime,
                      })
                    : c.noDates}
                </p>
              </div>
              <CouponToggle
                couponId={k.id}
                active={k.is_active}
                onLabel={c.turnOn}
                offLabel={c.turnOff}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default async function AdminCouponsPage({ params }: PageProps<"/[lang]/admin/coupons">) {
  const { lang } = await params;
  if (!isLocale(lang)) notFound();
  const t = await getDictionary(lang);
  return (
    <div>
      <h1 className="font-display text-3xl font-extrabold">{t.adminCoupons.title}</h1>
      <p className="text-ink-muted mt-1 max-w-2xl">{t.adminCoupons.body}</p>
      <Suspense fallback={<div className="bg-surface-2 mt-8 h-64 animate-pulse rounded-2xl" />}>
        <Coupons locale={lang} />
      </Suspense>
    </div>
  );
}
