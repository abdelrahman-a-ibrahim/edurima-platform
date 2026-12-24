"use client";
/**
 * "Make a recorded version" of a live course (#403): a draft with the same texts,
 * ages and curriculum, opened at once so the admin can add its lessons.
 */
import { useRouter } from "next/navigation";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

export function RecordedCopy({
  courseId,
  locale,
  t,
}: {
  courseId: string;
  locale: Locale;
  t: Pick<Dictionary, "adminCourses" | "errors">;
}) {
  const c = t.adminCourses;
  const router = useRouter();
  const { busy, problem, run } = useAction();

  async function make() {
    const answer = await run(() =>
      api.POST("/admin/courses/{course_id}/recorded-copy", {
        params: { path: { course_id: courseId } },
      }),
    );
    if (answer?.data) router.push(`/${locale}/admin/courses/${answer.data.id}`);
  }

  return (
    <section className="border-stroke mt-10 flex flex-col items-start gap-3 border-t-2 pt-8">
      <h2 className="font-display text-xl font-bold">{c.recordedCopyTitle}</h2>
      <p className="text-ink-muted text-sm">{c.recordedCopyBody}</p>
      {problem && (
        <Alert tone="error">
          {problem.reason === "copy_exists" ? c.errCopyExists : errorMessage(t, problem)}
        </Alert>
      )}
      <Button type="button" variant="secondary" disabled={busy} onClick={make}>
        {c.recordedCopyMake}
      </Button>
    </section>
  );
}
