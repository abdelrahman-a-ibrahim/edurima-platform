"use client";
/** Where an instructor writes their public profile, in both languages (#466). */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";

type Text = components["schemas"]["ProfileText"];
type Kind = components["schemas"]["Link"]["kind"];
const KINDS: Kind[] = ["linkedin", "github", "youtube", "website"];

export function ProfileForm({
  text,
  t,
}: {
  /** What was written before. */
  text: Text | null;
  t: Pick<Dictionary, "instructors" | "errors">;
}) {
  const i = t.instructors;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [saved, setSaved] = useState(false);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaved(false);
    const form = new FormData(event.currentTarget);
    const get = (name: string) => String(form.get(name) ?? "").trim();
    const answer = await run(() =>
      api.PUT("/instructor/profile", {
        body: {
          name_en: get("name_en"),
          name_ar: get("name_ar"),
          headline_en: get("headline_en"),
          headline_ar: get("headline_ar"),
          bio_en: get("bio_en"),
          bio_ar: get("bio_ar"),
          links: KINDS.flatMap((kind) => (get(kind) ? [{ kind, url: get(kind) }] : [])),
        },
      }),
    );
    if (answer) {
      setSaved(true);
      router.refresh();
    }
  }

  const bio = (name: "bio_en" | "bio_ar", label: string, dir: "ltr" | "rtl") => (
    <label className="flex flex-col gap-1.5">
      <span className="text-sm font-semibold">{label}</span>
      <textarea
        name={name}
        dir={dir}
        rows={7}
        required
        minLength={20}
        maxLength={3000}
        defaultValue={text?.[name]}
        className="border-stroke bg-surface focus:border-ink rounded-xl border-2 p-3"
      />
    </label>
  );
  return (
    <form onSubmit={save} className="flex flex-col gap-6">
      <div className="grid gap-5 md:grid-cols-2">
        {(["en", "ar"] as const).map((l) => {
          const dir = l === "ar" ? "rtl" : "ltr";
          return (
            <fieldset key={l} className="flex min-w-0 flex-col gap-4">
              <legend className="font-display mb-3 text-lg font-bold">{i.inLanguage[l]}</legend>
              <Field
                label={i.name}
                name={`name_${l}`}
                dir={dir}
                required
                minLength={2}
                maxLength={80}
                defaultValue={text?.[`name_${l}`]}
              />
              <Field
                label={i.headline}
                hint={i.headlineHint}
                name={`headline_${l}`}
                dir={dir}
                required
                minLength={5}
                maxLength={140}
                defaultValue={text?.[`headline_${l}`]}
              />
              {bio(`bio_${l}`, i.bio, dir)}
            </fieldset>
          );
        })}
      </div>
      <fieldset className="flex flex-col gap-4">
        <legend className="font-display mb-1 text-lg font-bold">{i.linksTitle}</legend>
        <p className="text-ink-muted text-sm">{i.linksHint}</p>
        <div className="grid gap-4 md:grid-cols-2">
          {KINDS.map((kind) => (
            <Field
              key={kind}
              label={i.links[kind]}
              name={kind}
              type="url"
              dir="ltr"
              maxLength={300}
              pattern="https://.+"
              placeholder="https://"
              defaultValue={text?.links?.find((x) => x.kind === kind)?.url}
            />
          ))}
        </div>
      </fieldset>
      {problem && (
        <Alert tone="error">
          {problem.code === "validation_error" ? i.checkFields : errorMessage(t, problem)}
        </Alert>
      )}
      {saved && <Alert tone="success">{i.saved}</Alert>}
      <Button type="submit" className="self-start" disabled={busy}>
        {i.save}
      </Button>
    </form>
  );
}
