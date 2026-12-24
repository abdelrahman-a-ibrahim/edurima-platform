"use client";
/**
 * "Your data" on the settings page (#159): the student's rights under Egypt's
 * Personal Data Protection Law, without writing to support.
 * - Download: everything we hold about them, as a JSON file.
 * - Delete: needs the password and an explicit tick, because it can't be undone.
 *   Purchase records stay (the law makes us keep them), with no name or email.
 */
import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { replaceWithFullLoad } from "@/lib/full-load";
import { PASSWORD_MAX_LENGTH } from "@/lib/password";
import { saveBlob } from "@/lib/save-blob";

export function PrivacySection({
  locale,
  hasPassword,
  canDelete,
  t,
}: {
  locale: Locale;
  /** False for accounts created with Google: deleting needs a password first (#82). */
  hasPassword: boolean;
  /** False for a child: the guardian deletes the account (#373). */
  canDelete: boolean;
  t: Pick<Dictionary, "settings" | "errors"> & { auth: Pick<Dictionary["auth"], "required"> };
}) {
  const schema = z.object({
    password: z.string().min(1, t.auth.required).max(PASSWORD_MAX_LENGTH),
    confirm: z.literal(true, { message: t.settings.deleteConfirmRequired }),
  });
  type Values = z.infer<typeof schema>;
  const [exporting, setExporting] = useState(false);
  const [exportFailed, setExportFailed] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
  });

  // Fetch the export as a file and hand it to the browser's download.
  async function download() {
    setExporting(true);
    setExportFailed(false);
    const { data, response } = await withRefresh(() => api.GET("/me/export", { parseAs: "blob" }));
    setExporting(false);
    if (!response.ok || !data) {
      setExportFailed(true);
      return;
    }
    const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "");
    saveBlob(data as Blob, name?.[1] ?? "edurima-my-data.json");
  }

  // Delete the account; the API clears the cookies, so leave for the home page.
  async function onDelete(values: Values) {
    setProblem(null);
    const { response, error } = await withRefresh(() =>
      api.POST("/me/delete", { body: { password: values.password } }),
    );
    if (response.ok) {
      replaceWithFullLoad(`/${locale}`);
    } else {
      setProblem((error as Problem) ?? {});
    }
  }

  return (
    <div className="border-stroke bg-surface flex flex-col gap-6 rounded-3xl border-2 p-6">
      <div>
        <h2 className="font-display text-2xl font-extrabold">{t.settings.dataTitle}</h2>
        <p className="text-ink-muted mt-1 text-sm">
          {t.settings.dataBody}{" "}
          <Link href={`/${locale}/legal/privacy`} className="text-accent underline">
            {t.settings.privacyLink}
          </Link>
          .
        </p>
      </div>

      {/* Right of access: a copy of everything, as a file. */}
      <div className="flex flex-col items-start gap-2">
        <Button type="button" variant="secondary" onClick={download} disabled={exporting}>
          {t.settings.exportButton}
        </Button>
        <p className="text-ink-muted text-sm">{t.settings.exportHint}</p>
        {exportFailed && <Alert tone="error">{t.errors.generic}</Alert>}
      </div>

      {!canDelete && <p className="text-ink-muted text-sm">{t.settings.managedDelete}</p>}
      {/* Right of erasure: password plus an explicit tick, since it can't be undone. */}
      {canDelete && (
        <form
          method="post"
          onSubmit={handleSubmit(onDelete)}
          noValidate
          className="border-danger/40 flex flex-col gap-4 rounded-2xl border-2 p-4"
        >
          <div>
            <h3 className="text-danger font-bold">{t.settings.deleteTitle}</h3>
            <p className="text-ink-muted mt-1 text-sm">{t.settings.deleteBody}</p>
          </div>
          <Field
            label={t.settings.deletePassword}
            type="password"
            reveal={{ show: t.settings.show, hide: t.settings.hide }}
            autoComplete="current-password"
            dir="ltr"
            error={formState.errors.password?.message}
            {...register("password")}
          />
          <div className="flex flex-col gap-1">
            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                className="accent-danger mt-0.5 size-4"
                {...register("confirm")}
              />
              <span>{t.settings.deleteConfirm}</span>
            </label>
            {formState.errors.confirm && (
              <p className="text-danger text-sm">{formState.errors.confirm.message}</p>
            )}
          </div>
          {!hasPassword && <Alert tone="error">{t.settings.noPasswordDelete}</Alert>}
          {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
          <Button
            type="submit"
            disabled={formState.isSubmitting || !hasPassword}
            className="bg-danger self-start text-white dark:text-white"
          >
            {t.settings.deleteButton}
          </Button>
        </form>
      )}
    </div>
  );
}
