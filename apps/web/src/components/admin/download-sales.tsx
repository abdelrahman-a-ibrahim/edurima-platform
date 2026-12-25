"use client";
/** Downloads the sales file for the accountant (#436); the API writes it in the audit log. */
import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { saveBlob } from "@/lib/save-blob";

export function DownloadSales({
  from,
  to,
  locale,
  t,
}: {
  from: string;
  to: string;
  locale: Locale;
  t: Pick<Dictionary, "adminSales" | "errors">;
}) {
  const { busy, problem, run } = useAction();

  async function download() {
    let file: Blob | undefined;
    const ok = await run(async () => {
      const answer = await api.GET("/admin/sales.csv", {
        params: { query: { from, to, locale } },
        parseAs: "blob",
      });
      file = answer.data as Blob | undefined;
      return answer;
    });
    if (ok && file) saveBlob(file, `edurima-sales-${from}-${to}.csv`);
  }

  return (
    <div className="flex flex-col items-start gap-2">
      <Button type="button" onClick={download} disabled={busy}>
        {t.adminSales.download}
      </Button>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
