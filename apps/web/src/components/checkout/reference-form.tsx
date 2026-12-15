"use client";
/**
 * InstaPay step 4 (#106): the student pastes the transaction reference from
 * their receipt so an admin can match the transfer. Once sent, shows a
 * "we're checking" note, with the option to send a corrected reference.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { interpolate } from "@/lib/format";

type Props = {
  orderId: string;
  /** Reference already sent for this order, if any. */
  current: string | null;
  t: Pick<Dictionary, "instapay" | "errors">;
};

export function ReferenceForm({ orderId, current, t }: Props) {
  const schema = z.object({
    reference: z.string().trim().min(3, t.instapay.refRequired).max(120),
  });
  type Values = z.infer<typeof schema>;

  const router = useRouter();
  const [editing, setEditing] = useState(current === null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { reference: current ?? "" },
  });

  // Save the reference, then reload the order from the server.
  async function onSubmit(values: Values) {
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.POST("/orders/{order_id}/payment-reference", {
        params: { path: { order_id: orderId } },
        body: { reference: values.reference },
      }),
    );
    if (response.ok) {
      setEditing(false);
      router.refresh();
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  // Already sent: confirmation with a way to correct it.
  if (!editing && current) {
    return (
      <Alert tone="success">
        <p className="font-semibold">{t.instapay.refSentTitle}</p>
        <p className="mt-1">{interpolate(t.instapay.refSentBody, { ref: current })}</p>
        <button
          type="button"
          onClick={() => setEditing(true)}
          className="mt-2 text-sm font-semibold underline"
        >
          {t.instapay.refEdit}
        </button>
      </Alert>
    );
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-3" noValidate>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <Field
        label={t.instapay.refLabel}
        hint={t.instapay.refHint}
        autoComplete="off"
        inputMode="text"
        dir="ltr"
        error={formState.errors.reference?.message}
        {...register("reference")}
      />
      <Button type="submit" disabled={formState.isSubmitting}>
        {t.instapay.refSubmit}
      </Button>
    </form>
  );
}
