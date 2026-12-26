"use client";
/** Approve an application to teach, or reject it with a reason (#476). */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";
import type { AdminApplication } from "@/lib/instructors";

import { TextArea } from "./textarea";

export function ApplicationDecision({
  application,
  t,
}: {
  application: Pick<AdminApplication, "id" | "full_name">;
  t: Pick<Dictionary, "adminInstructors" | "errors">;
}) {
  const a = t.adminInstructors;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [step, setStep] = useState<"approve" | "reject" | null>(null);
  const [reason, setReason] = useState("");
  const params = { path: { application_id: application.id } };
  const name = { name: application.full_name };

  async function decide(event: FormEvent) {
    event.preventDefault();
    await run<unknown>(() =>
      step === "approve"
        ? api.POST("/admin/instructor-applications/{application_id}/approve", { params })
        : api.POST("/admin/instructor-applications/{application_id}/reject", {
            params,
            body: { reason },
          }),
    );
    // Also after a refusal of the API: somebody else may have decided meanwhile.
    router.refresh();
  }

  return (
    <div className="flex flex-col gap-3">
      {step === null ? (
        <div className="flex flex-wrap gap-2">
          <Button type="button" onClick={() => setStep("approve")}>
            {a.approve}
          </Button>
          <Button type="button" variant="secondary" onClick={() => setStep("reject")}>
            {a.reject}
          </Button>
        </div>
      ) : (
        <form onSubmit={decide} className="flex flex-col gap-3">
          {step === "approve" ? (
            <p className="text-sm font-semibold">{interpolate(a.approveConfirm, name)}</p>
          ) : (
            <TextArea
              label={a.reason}
              hint={interpolate(a.reasonHint, name)}
              required
              minLength={3}
              maxLength={1000}
              rows={4}
              dir="auto"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              type="submit"
              disabled={busy || (step === "reject" && reason.trim().length < 3)}
            >
              {step === "approve" ? a.approveYes : a.rejectYes}
            </Button>
            <Button type="button" variant="ghost" disabled={busy} onClick={() => setStep(null)}>
              {a.cancel}
            </Button>
          </div>
        </form>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
