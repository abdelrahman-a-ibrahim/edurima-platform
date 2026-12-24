"use client";
/**
 * Creates a community space, or changes one (#361). The address and the course
 * are fixed once the space exists: posts written for one course must never open
 * to another one's students.
 */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminSpace } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

import { Select } from "../select";

type Texts = Pick<Dictionary, "adminCommunity" | "errors">;

type Props = {
  /** The space to change; none creates a new one. */
  space?: AdminSpace;
  /** Courses that have no space yet (only for a new space). */
  courses?: { id: string; name: string }[];
  /** Order number offered for a new space. */
  nextPosition?: number;
  onDone?: () => void;
  t: Texts;
};

/** The form's starting values. */
function initial(space: AdminSpace | undefined, nextPosition: number) {
  return {
    title_en: space?.title_en ?? "",
    title_ar: space?.title_ar ?? "",
    description_en: space?.description_en ?? "",
    description_ar: space?.description_ar ?? "",
    slug: space?.slug ?? "",
    course: space?.course_id ?? "",
    staff: space?.staff_posts_only ?? false,
    position: String(space?.position ?? nextPosition),
  };
}

export function SpaceForm({ space, courses = [], nextPosition = 0, onDone, t }: Props) {
  const c = t.adminCommunity;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [v, setV] = useState(() => initial(space, nextPosition));
  const [created, setCreated] = useState(false);
  const set =
    (key: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setV((old) => ({ ...old, [key]: e.target.value }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    setCreated(false);
    const fields = {
      title_en: v.title_en,
      title_ar: v.title_ar,
      description_en: v.description_en,
      description_ar: v.description_ar,
      staff_posts_only: v.staff,
      position: Number(v.position),
    };
    const answer = space
      ? await run(() =>
          api.PATCH("/admin/community/spaces/{space_id}", {
            params: { path: { space_id: space.id } },
            body: { ...fields, archived: space.archived },
          }),
        )
      : await run(() =>
          api.POST("/admin/community/spaces", {
            body: { ...fields, slug: v.slug, course_id: v.course || null },
          }),
        );
    if (!answer) return;
    // A new space leaves an empty form behind, ready for the next one.
    if (!space) {
      setV(initial(undefined, Number(v.position) + 1));
      setCreated(true);
    }
    onDone?.();
    router.refresh();
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field
          label={c.titleEn}
          dir="ltr"
          required
          minLength={2}
          maxLength={80}
          value={v.title_en}
          onChange={set("title_en")}
        />
        <Field
          label={c.titleAr}
          dir="rtl"
          required
          minLength={2}
          maxLength={80}
          value={v.title_ar}
          onChange={set("title_ar")}
        />
        <Field
          label={c.descriptionEn}
          dir="ltr"
          maxLength={300}
          value={v.description_en}
          onChange={set("description_en")}
        />
        <Field
          label={c.descriptionAr}
          dir="rtl"
          maxLength={300}
          value={v.description_ar}
          onChange={set("description_ar")}
        />
        {!space && (
          <>
            <Field
              label={c.slug}
              hint={c.slugHint}
              dir="ltr"
              required
              minLength={2}
              maxLength={80}
              pattern="[a-z0-9]+(-[a-z0-9]+)*"
              title={c.slugHint}
              value={v.slug}
              onChange={set("slug")}
            />
            <div className="flex flex-col gap-1.5">
              <Select label={c.course} value={v.course} onChange={set("course")}>
                <option value="">{c.everyone}</option>
                {courses.map((course) => (
                  <option key={course.id} value={course.id}>
                    {course.name}
                  </option>
                ))}
              </Select>
              <p className="text-ink-muted text-xs">{c.courseHint}</p>
            </div>
          </>
        )}
        <Field
          label={c.position}
          type="number"
          inputMode="numeric"
          required
          min={0}
          max={1000}
          value={v.position}
          onChange={set("position")}
        />
      </div>
      <label className="flex items-center gap-2 text-sm font-semibold">
        <input
          type="checkbox"
          checked={v.staff}
          onChange={(e) => setV((old) => ({ ...old, staff: e.target.checked }))}
          className="accent-accent size-5"
        />
        {c.staffOnly}
      </label>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {created && <Alert tone="success">{c.created}</Alert>}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={busy}>
          {space ? c.save : c.create}
        </Button>
        {space && (
          <Button type="button" variant="ghost" onClick={onDone}>
            {c.cancel}
          </Button>
        )}
      </div>
    </form>
  );
}

/** Edit, close or open again: the controls under one space. */
export function SpaceControls({ space, t }: { space: AdminSpace; t: Texts }) {
  const c = t.adminCommunity;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [editing, setEditing] = useState(false);

  // Closing hides the space and its posts from members, so it asks first.
  async function toggle() {
    if (!space.archived && !window.confirm(c.confirmClose)) return;
    const { title_en, title_ar, description_en, description_ar, staff_posts_only, position } =
      space;
    const answer = await run(() =>
      api.PATCH("/admin/community/spaces/{space_id}", {
        params: { path: { space_id: space.id } },
        body: {
          title_en,
          title_ar,
          description_en,
          description_ar,
          staff_posts_only,
          position,
          archived: !space.archived,
        },
      }),
    );
    if (answer) router.refresh();
  }

  if (editing) return <SpaceForm space={space} t={t} onDone={() => setEditing(false)} />;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap gap-2">
        <Button variant="ghost" onClick={() => setEditing(true)}>
          {c.edit}
        </Button>
        <Button variant="ghost" disabled={busy} onClick={toggle}>
          {space.archived ? c.reopen : c.close}
        </Button>
      </div>
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
    </div>
  );
}
