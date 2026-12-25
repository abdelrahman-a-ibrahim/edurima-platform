"use client";
/**
 * Places an admin gives, moves and ends for one person (#434). Each form asks for
 * the reason, which stays in the audit log. A paid place ends only with a refund.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminCohort, AdminCourse, PersonDetail } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { formatNumber, interpolate } from "@/lib/format";

import { Select } from "./select";

type Texts = Pick<Dictionary, "adminPlaces" | "errors">;
type Group = Pick<
  AdminCohort,
  | "id"
  | "course_id"
  | "course_title_en"
  | "course_title_ar"
  | "name_en"
  | "name_ar"
  | "seat_limit"
  | "seats_taken"
>;
type Course = Pick<AdminCourse, "id" | "title_en" | "title_ar">;

/** A form with a reason, a button that does it and one that closes the form. */
function ReasonForm({
  title,
  body,
  yes,
  children,
  busy,
  onSubmit,
  onCancel,
  a,
}: {
  title: string;
  body: string;
  yes: string;
  children?: ReactNode;
  busy: boolean;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
  a: Texts["adminPlaces"];
}) {
  const [reason, setReason] = useState("");
  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(reason);
  }
  return (
    <form
      onSubmit={submit}
      className="border-ink bg-sun/15 mt-3 flex flex-col gap-3 rounded-2xl border-2 p-4"
    >
      <h3 className="font-semibold">{title}</h3>
      <p className="text-sm">{body}</p>
      {children}
      <Field
        label={a.reason}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        minLength={3}
        maxLength={300}
        required
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {yes}
        </Button>
        <Button type="button" variant="ghost" disabled={busy} onClick={onCancel}>
          {a.cancel}
        </Button>
      </div>
    </form>
  );
}

/** "31 January group (4 seats left)". */
function groupLabel(g: Group, locale: Locale, a: Texts["adminPlaces"]): string {
  const left = formatNumber(g.seat_limit - g.seats_taken, locale);
  return `${locale === "ar" ? g.name_ar : g.name_en} (${interpolate(a.seatsLeft, { n: left })})`;
}

/** Move or end one open place. */
export function PlaceActions({
  userId,
  place,
  groups,
  locale,
  t,
}: {
  userId: string;
  place: PersonDetail["places"][number];
  /** Other groups of the same course with a free seat. */
  groups: Group[];
  locale: Locale;
  t: Texts;
}) {
  const a = t.adminPlaces;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [asking, setAsking] = useState<"move" | "end" | null>(null);
  const [to, setTo] = useState("");
  const params = { path: { user_id: userId } };
  const target = groups.some((g) => g.id === to) ? to : (groups[0]?.id ?? "");

  async function act(call: Parameters<typeof run>[0]) {
    if (!(await run(call))) return;
    setAsking(null);
    router.refresh();
  }
  const move = (reason: string) =>
    act(() =>
      api.POST("/admin/people/{user_id}/places/move", {
        params,
        body: { from_cohort_id: place.item_id, to_cohort_id: target, reason },
      }),
    );
  const end = (reason: string) =>
    act(() =>
      api.POST("/admin/people/{user_id}/places/end", {
        params,
        body: {
          ...(place.kind === "cohort"
            ? { cohort_id: place.item_id }
            : { course_id: place.item_id }),
          reason,
        },
      }),
    );

  const canMove = place.kind === "cohort" && groups.length > 0;
  if (!canMove && place.ordered) return null;
  return (
    <div>
      {!asking && (
        <div className="mt-2 flex flex-wrap gap-2">
          {canMove && (
            <Button type="button" variant="pill" onClick={() => setAsking("move")}>
              {a.move}
            </Button>
          )}
          {!place.ordered && (
            <Button type="button" variant="pill" onClick={() => setAsking("end")}>
              {a.end}
            </Button>
          )}
        </div>
      )}
      {asking === "move" && (
        <ReasonForm
          title={a.move}
          body={a.moveBody}
          yes={a.moveYes}
          busy={busy}
          onSubmit={move}
          onCancel={() => setAsking(null)}
          a={a}
        >
          <Select label={a.newGroup} value={target} onChange={(e) => setTo(e.target.value)}>
            {groups.map((g) => (
              <option key={g.id} value={g.id}>
                {groupLabel(g, locale, a)}
              </option>
            ))}
          </Select>
        </ReasonForm>
      )}
      {asking === "end" && (
        <ReasonForm
          title={a.end}
          body={a.endBody}
          yes={a.endYes}
          busy={busy}
          onSubmit={end}
          onCancel={() => setAsking(null)}
          a={a}
        />
      )}
      {problem && (
        <div className="mt-2">
          <Alert tone="error">{errorMessage(t, problem)}</Alert>
        </div>
      )}
    </div>
  );
}

/** Give a free place in a group or a recorded course. */
export function GivePlace({
  userId,
  groups,
  courses,
  locale,
  t,
}: {
  userId: string;
  /** Groups with a free seat that they aren't in. */
  groups: Group[];
  /** Recorded courses they don't have. */
  courses: Course[];
  locale: Locale;
  t: Texts;
}) {
  const a = t.adminPlaces;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [open, setOpen] = useState(false);
  const [chosen, setChosen] = useState("");
  const ar = locale === "ar";
  // "cohort:<id>" or "course:<id>".
  const values = [...groups.map((g) => `cohort:${g.id}`), ...courses.map((c) => `course:${c.id}`)];
  const value = values.includes(chosen) ? chosen : (values[0] ?? "");

  async function give(reason: string) {
    const [kind, id] = value.split(":") as [string, string];
    const answer = await run(() =>
      api.POST("/admin/people/{user_id}/places", {
        params: { path: { user_id: userId } },
        body: { ...(kind === "cohort" ? { cohort_id: id } : { course_id: id }), reason },
      }),
    );
    if (!answer) return;
    setOpen(false);
    router.refresh();
  }

  if (values.length === 0) return <p className="text-ink-muted mt-4 text-sm">{a.nothing}</p>;
  return (
    <div className="mt-4">
      {!open && (
        <Button type="button" variant="secondary" onClick={() => setOpen(true)}>
          {a.give}
        </Button>
      )}
      {open && (
        <ReasonForm
          title={a.give}
          body={a.giveBody}
          yes={a.giveYes}
          busy={busy}
          onSubmit={give}
          onCancel={() => setOpen(false)}
          a={a}
        >
          <Select label={a.where} value={value} onChange={(e) => setChosen(e.target.value)}>
            {groups.length > 0 && (
              <optgroup label={a.groups}>
                {groups.map((g) => (
                  <option key={g.id} value={`cohort:${g.id}`}>
                    {`${ar ? g.course_title_ar : g.course_title_en}: ${groupLabel(g, locale, a)}`}
                  </option>
                ))}
              </optgroup>
            )}
            {courses.length > 0 && (
              <optgroup label={a.recorded}>
                {courses.map((c) => (
                  <option key={c.id} value={`course:${c.id}`}>
                    {ar ? c.title_ar : c.title_en}
                  </option>
                ))}
              </optgroup>
            )}
          </Select>
        </ReasonForm>
      )}
      {problem && (
        <div className="mt-2">
          <Alert tone="error">{errorMessage(t, problem)}</Alert>
        </div>
      )}
    </div>
  );
}
