"use client";
/**
 * A group's homework for its staff (#456): give a new one, change or delete one,
 * and see how many handed in. Used by the group's instructor and by admins.
 */
import Link from "next/link";
import { type FormEvent, useState } from "react";

import { TextArea } from "@/components/admin/textarea";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button, ButtonLink } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { formatDate, formatNumber, interpolate } from "@/lib/format";
import type { GroupHomework } from "@/lib/homework";

type Draft = { id: string; title: string; body: string; last_day: string; isNew: boolean };

export function GiveHomework({
  cohortId,
  initial,
  locale,
  t,
}: {
  cohortId: string;
  initial: GroupHomework[];
  locale: Locale;
  t: Pick<Dictionary, "homework" | "errors">;
}) {
  const h = t.homework;
  const n = (value: number) => formatNumber(value, locale);
  const { busy, problem, run } = useAction();
  const [list, setList] = useState(initial);
  // The homework in the form; null: the form is closed.
  const [draft, setDraft] = useState<Draft | null>(null);
  // "send", or the id of the homework to delete.
  const [asking, setAsking] = useState<string | null>(null);

  const change = (part: Partial<Draft>) => {
    setAsking(null);
    setDraft((d) => d && { ...d, ...part });
  };

  async function save() {
    if (!draft) return;
    const { id, title, body, last_day } = draft;
    const answer = await run(() =>
      // One id per homework: sending it twice is one homework.
      api.PUT("/cohorts/{cohort_id}/homework/{homework_id}", {
        params: { path: { cohort_id: cohortId, homework_id: id } },
        body: { title, body, last_day },
      }),
    );
    setAsking(null);
    if (!answer?.data) return;
    setList(answer.data);
    setDraft(null);
  }

  async function remove(id: string) {
    const answer = await run(() =>
      api.DELETE("/homework/{homework_id}", { params: { path: { homework_id: id } } }),
    );
    setAsking(null);
    if (answer?.data) setList(answer.data);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // A new one is an email to everybody: ask once more.
    if (draft?.isNew) setAsking("send");
    else void save();
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-ink-muted text-sm">{h.giveHint}</p>
      {draft ? (
        <form
          onSubmit={submit}
          className="border-stroke bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
        >
          <h3 className="font-semibold">{draft.isNew ? h.new : h.editing}</h3>
          <Field
            label={h.name}
            required
            minLength={3}
            maxLength={120}
            dir="auto"
            value={draft.title}
            onChange={(e) => change({ title: e.target.value })}
          />
          <TextArea
            label={h.body}
            required
            rows={6}
            maxLength={5000}
            dir="auto"
            value={draft.body}
            onChange={(e) => change({ body: e.target.value })}
          />
          <Field
            label={h.day}
            hint={h.dayHint}
            type="date"
            required
            value={draft.last_day}
            onChange={(e) => change({ last_day: e.target.value })}
          />
          {!draft.isNew && <p className="text-ink-muted text-sm">{h.saveHint}</p>}
          <div className="flex flex-wrap items-center gap-3">
            {asking === "send" ? (
              <>
                <p className="w-full font-semibold">{h.sendConfirm}</p>
                <Button type="button" disabled={busy} onClick={save}>
                  {h.sendYes}
                </Button>
              </>
            ) : (
              <Button type="submit" disabled={busy}>
                {draft.isNew ? h.send : h.save}
              </Button>
            )}
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => {
                setAsking(null);
                setDraft(null);
              }}
            >
              {h.cancel}
            </Button>
          </div>
        </form>
      ) : (
        <Button
          type="button"
          variant="secondary"
          className="self-start"
          onClick={() =>
            setDraft({ id: crypto.randomUUID(), title: "", body: "", last_day: "", isNew: true })
          }
        >
          {h.new}
        </Button>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}

      {list.length === 0 && <p className="text-ink-muted">{h.none}</p>}
      <ul className="flex flex-col gap-2">
        {list.map((x) => {
          const page = `/${locale}/teaching/${cohortId}/homework/${x.id}`;
          return (
            <li key={x.id} className="border-stroke bg-surface rounded-2xl border-2 p-4">
              <Link
                href={page}
                className="text-accent font-semibold [overflow-wrap:anywhere] underline"
              >
                <bdi>{x.title}</bdi>
              </Link>
              <p className="text-ink-muted text-sm">
                {interpolate(h.lastDay, { date: formatDate(x.last_day, locale, "UTC") })} ·{" "}
                {interpolate(h.counts, { done: n(x.handed_in), total: n(x.students) })}
              </p>
              {x.waiting > 0 && (
                <p className="mt-1 text-sm font-semibold">
                  {interpolate(h.waiting, { n: n(x.waiting) })}
                </p>
              )}
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {asking === x.id ? (
                  <>
                    <p className="w-full text-sm font-semibold">{h.deleteConfirm}</p>
                    <Button
                      type="button"
                      variant="pill"
                      disabled={busy}
                      onClick={() => remove(x.id)}
                    >
                      {h.deleteYes}
                    </Button>
                    <Button type="button" variant="pill" onClick={() => setAsking(null)}>
                      {h.cancel}
                    </Button>
                  </>
                ) : (
                  <>
                    <ButtonLink variant="pill" href={page}>
                      {h.read}
                    </ButtonLink>
                    <Button
                      type="button"
                      variant="pill"
                      aria-label={`${h.edit}: ${x.title}`}
                      onClick={() => {
                        setAsking(null);
                        setDraft({ ...x, isNew: false });
                      }}
                    >
                      {h.edit}
                    </Button>
                    {/* What students worked on stays. */}
                    {x.handed_in === 0 && (
                      <Button
                        type="button"
                        variant="pill"
                        aria-label={`${h.delete}: ${x.title}`}
                        onClick={() => setAsking(x.id)}
                      >
                        {h.delete}
                      </Button>
                    )}
                  </>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
