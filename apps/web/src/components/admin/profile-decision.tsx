"use client";
/** Publish an instructor's profile, or take it off the site (#466). */
import { useRouter } from "next/navigation";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

export function ProfileDecision({
  profile,
  t,
}: {
  profile: components["schemas"]["AdminProfileOut"];
  t: Pick<Dictionary, "adminInstructors" | "errors">;
}) {
  const a = t.adminInstructors;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const params = { path: { profile_id: profile.id } };

  async function decide(action: "publish" | "take-down") {
    await run(() =>
      action === "publish"
        ? // The version on this page: a newer one needs its own look.
          api.POST("/admin/instructor-profiles/{profile_id}/publish", {
            params,
            body: { seen: profile.version },
          })
        : api.POST("/admin/instructor-profiles/{profile_id}/take-down", { params }),
    );
    router.refresh();
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        {(profile.waiting || !profile.published) && (
          <Button type="button" disabled={busy} onClick={() => decide("publish")}>
            {a.publish}
          </Button>
        )}
        {(profile.waiting || profile.published) && (
          <Button
            type="button"
            variant="ghost"
            className="text-danger"
            disabled={busy}
            onClick={() => decide("take-down")}
          >
            {profile.published ? a.takeDown : a.refuse}
          </Button>
        )}
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
