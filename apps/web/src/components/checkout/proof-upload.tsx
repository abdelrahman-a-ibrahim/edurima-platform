"use client";
/**
 * Optional screenshot of an InstaPay transfer (#152).
 *
 * The image goes straight from the browser to private storage with a signed
 * URL, then the API scans it before our team can open it. What is shown
 * follows the scan: checking, received, or "send another one".
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { PROOF_TYPES, proofProblem, type ProofType } from "@/lib/payment-proof";

type Props = {
  orderId: string;
  /** Scan status from the API; null when nothing was sent yet. */
  status: string | null;
  t: Pick<Dictionary, "instapay">;
};

export function ProofUpload({ orderId, status, t }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const path = { params: { path: { order_id: orderId } } };

  // Sign, upload, attach. Any failure leaves the order as it was.
  async function send(file: File): Promise<boolean> {
    const ticket = await withRefresh(() =>
      api.POST("/orders/{order_id}/payment-proof/upload", {
        ...path,
        body: { content_type: file.type as ProofType, size: file.size },
      }),
    );
    if (!ticket.data) return false;
    const { key, url, headers } = ticket.data;
    const uploaded = await fetch(url, { method: "PUT", headers, body: file });
    if (!uploaded.ok) return false;
    const attached = await withRefresh(() =>
      api.PUT("/orders/{order_id}/payment-proof", { ...path, body: { key } }),
    );
    return attached.response.ok;
  }

  async function choose(file: File) {
    setError(null);
    const problem = proofProblem(file);
    if (problem) {
      setError(problem === "type" ? t.instapay.proofBadType : t.instapay.proofTooBig);
      return;
    }
    setBusy(true);
    // fetch rejects when the network drops during the upload.
    const ok = await send(file).catch(() => false);
    setBusy(false);
    if (ok) router.refresh();
    else setError(t.instapay.proofFailed);
  }

  const rejected = status === "infected" || status === "invalid";
  const sent = status === "scanning" || status === "clean";

  return (
    <div className="border-stroke mt-4 flex flex-col gap-2 border-t pt-4">
      <p className="text-sm font-semibold">{t.instapay.proofLabel}</p>
      {sent && (
        <p role="status" className="text-sm">
          {status === "clean" ? `✓ ${t.instapay.proofReceived}` : t.instapay.proofChecking}
        </p>
      )}
      {rejected && !busy && <Alert tone="error">{t.instapay.proofRejected}</Alert>}
      {error && <Alert tone="error">{error}</Alert>}
      {busy ? (
        <p role="status" className="text-ink-muted text-sm">
          {t.instapay.proofUploading}
        </p>
      ) : (
        // A styled label opens the native file picker; the ring shows keyboard focus.
        <label className="border-ink hover:bg-surface-2 focus-within:ring-accent w-fit cursor-pointer rounded-full border-2 px-4 py-1.5 text-sm font-semibold focus-within:ring-2">
          {sent ? t.instapay.proofReplace : t.instapay.proofChoose}
          <input
            type="file"
            accept={PROOF_TYPES.join(",")}
            className="sr-only"
            onChange={(e) => {
              const file = e.target.files?.[0];
              // Allow choosing the same file again after an error.
              e.target.value = "";
              if (file) void choose(file);
            }}
          />
        </label>
      )}
      <p className="text-ink-muted text-xs">{t.instapay.proofHint}</p>
    </div>
  );
}
