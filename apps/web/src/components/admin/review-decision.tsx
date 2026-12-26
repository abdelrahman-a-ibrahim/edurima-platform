"use client";
/**
 * Publish a review or hide it with a reason (#458). The text can't be changed
 * here: it belongs to the student.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { AdminReview } from "@/lib/reviews";

import { Select } from "./select";

type Reason = NonNullable<AdminReview["hidden_reason"]>;
const REASONS: Reason[] = ["abuse", "private", "off_topic", "fake"];

export function ReviewDecision({
  review,
  t,
}: {
  review: AdminReview;
  t: Pick<Dictionary, "adminReviews" | "reviews" | "errors">;
}) {
  const a = t.adminReviews;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [hiding, setHiding] = useState(false);
  const [reason, setReason] = useState<Reason | "">("");

  async function decide(status: "published" | "hidden") {
    const answer = await run(() =>
      api.PUT("/admin/reviews/{review_id}/decision", {
        params: { path: { review_id: review.id } },
        body: {
          status,
          reason: status === "hidden" ? reason || null : null,
          // The text on this page: a newer one needs its own look.
          seen: review.updated_at,
        },
      }),
    );
    if (answer) setHiding(false);
    router.refresh();
  }

  return (
    <div className="flex flex-col gap-3">
      {hiding ? (
        <div className="flex flex-col gap-3">
          <Select
            label={a.why}
            value={reason}
            onChange={(e) => setReason(e.target.value as Reason | "")}
          >
            <option value="">{a.choose}</option>
            {REASONS.map((x) => (
              <option key={x} value={x}>
                {t.reviews.reasons[x]}
              </option>
            ))}
          </Select>
          <p className="text-ink-muted text-sm">{a.whyHint}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="pill"
              disabled={busy || !reason}
              onClick={() => decide("hidden")}
            >
              {a.hideYes}
            </Button>
            <Button type="button" variant="pill" disabled={busy} onClick={() => setHiding(false)}>
              {t.reviews.cancel}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {review.status !== "published" && (
            <Button type="button" disabled={busy} onClick={() => decide("published")}>
              {a.publish}
            </Button>
          )}
          {review.status !== "hidden" && (
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => setHiding(true)}
            >
              {a.hide}
            </Button>
          )}
        </div>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
