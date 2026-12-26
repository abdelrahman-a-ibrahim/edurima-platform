"use client";
/**
 * The photo of the instructor's own profile (#466). The file goes straight to
 * private storage; the server checks it and draws a clean copy, which takes a few
 * seconds. Until then the page asks again, and nothing of it is public.
 */
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button, buttonClass } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { IMAGE_TYPES, imageProblem } from "@/lib/community-view";
import { putFile } from "@/lib/put-file";

import { Portrait } from "./portrait";

/** How often to look whether the photo is checked. */
const ASK_EVERY_MS = 3000;

export function ProfilePhoto({
  profile,
  name,
  t,
}: {
  profile: components["schemas"]["MyProfileOut"];
  name: string;
  t: Pick<Dictionary, "instructors" | "community" | "errors">;
}) {
  const i = t.instructors;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const checking = profile.photo_status === "processing";

  // The worker needs a moment.
  useEffect(() => {
    if (!checking) return;
    const timer = setInterval(() => router.refresh(), ASK_EVERY_MS);
    return () => clearInterval(timer);
  }, [checking, router]);

  async function choose(file: File | undefined) {
    if (!file) return;
    const wrong = imageProblem(file);
    if (wrong) return setError(wrong === "type" ? t.community.imageType : t.community.imageSize);
    setError(null);
    setSending(true);
    const ticket = await run(() =>
      api.POST("/instructor/profile/photo", {
        body: { content_type: file.type, size: file.size },
      }),
    );
    if (ticket?.data) {
      if (await putFile(ticket.data.url, ticket.data.headers, file, () => {})) {
        await run(() => api.POST("/instructor/profile/photo/uploaded"));
      } else setError(t.community.imageFailed);
    }
    setSending(false);
    router.refresh();
  }

  async function remove() {
    if (await run(() => api.DELETE("/instructor/profile/photo"))) router.refresh();
  }

  const working = busy || sending;
  return (
    <section className="flex flex-col gap-4">
      <h2 className="font-display text-xl font-bold">{i.photo}</h2>
      <div className="flex flex-wrap items-center gap-5">
        <Portrait url={profile.photo_url} name={name} className="size-28 text-4xl" />
        <div className="flex flex-1 basis-60 flex-col items-start gap-3">
          <p className="text-ink-muted text-sm">{i.photoHint}</p>
          <div className="flex flex-wrap gap-2">
            {/* The input itself stays reachable with the keyboard. */}
            <label
              className={buttonClass(
                "secondary",
                "focus-within:outline-accent cursor-pointer focus-within:outline-3 focus-within:outline-offset-2",
              )}
            >
              {i.photoChoose}
              <input
                type="file"
                accept={IMAGE_TYPES.join(",")}
                className="sr-only"
                disabled={working}
                onChange={(e) => {
                  void choose(e.target.files?.[0]);
                  // The same file can be chosen again after a failure.
                  e.target.value = "";
                }}
              />
            </label>
            {profile.photo_status !== "none" && (
              <Button type="button" variant="ghost" disabled={working} onClick={remove}>
                {i.photoRemove}
              </Button>
            )}
          </div>
          <p role="status" className="text-sm font-semibold">
            {sending ? i.photoSending : checking ? i.photoChecking : ""}
          </p>
        </div>
      </div>
      {profile.photo_status === "rejected" && <Alert tone="error">{i.photoRejected}</Alert>}
      {(error || problem) && (
        <Alert tone="error">{error ?? errorMessage(t, problem ?? undefined)}</Alert>
      )}
    </section>
  );
}
