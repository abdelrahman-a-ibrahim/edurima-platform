"use client";
/**
 * Add or edit a game (#406): its texts, who it is for, and whether visitors see
 * it. The file is uploaded on the game's own page, below this form.
 */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import type { components } from "@/lib/api/schema";
import { formatNumber } from "@/lib/format";

import { Select } from "./select";
import { TextArea } from "./textarea";

export type AdminGame = components["schemas"]["AdminGameOut"];
type Body = Required<components["schemas"]["GameIn"]>;
type Text = Pick<Dictionary, "adminGames" | "errors">;

const AGES = [9, 10, 11, 12, 13, 14, 15, 16, 17];
const EMPTY: Body = {
  slug: "",
  subject: "programming",
  age_min: 9,
  age_max: 11,
  secondary: false,
  position: 0,
  title_en: "",
  title_ar: "",
  summary_en: "",
  summary_ar: "",
  how_en: "",
  how_ar: "",
  published: false,
};

/** Rules the API applies, in this page's words. */
const REASONS: Record<string, keyof Dictionary["adminGames"]> = {
  slug_taken: "errSlugTaken",
  missing_file: "errMissingFile",
  missing_summary: "errMissingSummary",
};

export function GameForm({ game, locale, t }: { game?: AdminGame; locale: Locale; t: Text }) {
  const g = t.adminGames;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [saved, setSaved] = useState(false);
  const [v, setV] = useState<Body>(() =>
    game
      ? (Object.fromEntries(
          Object.keys(EMPTY).map((k) => [k, game[k as keyof AdminGame]]),
        ) as unknown as Body)
      : EMPTY,
  );
  const put = (changes: Partial<Body>) => {
    setSaved(false);
    setV((old) => ({ ...old, ...changes }));
  };
  const slugOk = /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(v.slug) && v.slug.length >= 3;
  const agesOk = v.age_min <= v.age_max;
  const missing =
    !slugOk || !agesOk || v.title_en.trim().length < 2 || v.title_ar.trim().length < 2;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (missing) return;
    setSaved(false);
    const answer = await run(() =>
      game
        ? api.PUT("/admin/games/{game_id}", { params: { path: { game_id: game.id } }, body: v })
        : api.POST("/admin/games", { body: v }),
    );
    if (!answer?.data) return;
    if (!game) return router.push(`/${locale}/admin/games/${answer.data.id}`);
    setSaved(true);
    router.refresh();
  }

  const reason = problem?.reason ? REASONS[problem.reason] : undefined;
  const age = (key: "age_min" | "age_max", label: string) => (
    <Select
      label={label}
      value={String(v[key])}
      onChange={(e) => put({ [key]: Number(e.target.value) })}
    >
      {AGES.map((n) => (
        <option key={n} value={n}>
          {formatNumber(n, locale)}
        </option>
      ))}
    </Select>
  );
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={g.titleEn}
          dir="ltr"
          maxLength={160}
          value={v.title_en}
          onChange={(e) => put({ title_en: e.target.value })}
        />
        <Field
          label={g.titleAr}
          dir="rtl"
          maxLength={160}
          value={v.title_ar}
          onChange={(e) => put({ title_ar: e.target.value })}
        />
      </div>
      <Field
        label={g.slug}
        hint={g.slugHint}
        dir="ltr"
        autoCapitalize="none"
        value={v.slug}
        onChange={(e) => put({ slug: e.target.value })}
        error={v.slug && !slugOk ? g.slugHint : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-4">
        <Select
          label={g.subject}
          value={v.subject}
          onChange={(e) => put({ subject: e.target.value as Body["subject"] })}
        >
          <option value="programming">{g.programming}</option>
          <option value="ai">{g.ai}</option>
        </Select>
        {age("age_min", g.ageMin)}
        {age("age_max", g.ageMax)}
        <Field
          label={g.position}
          hint={g.positionHint}
          type="number"
          min={0}
          max={1000}
          value={String(v.position)}
          onChange={(e) => put({ position: Number(e.target.value) })}
        />
      </div>
      {!agesOk && <Alert tone="error">{g.errAges}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextArea
          label={g.summaryEn}
          dir="ltr"
          rows={2}
          maxLength={300}
          value={v.summary_en}
          onChange={(e) => put({ summary_en: e.target.value })}
        />
        <TextArea
          label={g.summaryAr}
          dir="rtl"
          rows={2}
          maxLength={300}
          value={v.summary_ar}
          onChange={(e) => put({ summary_ar: e.target.value })}
        />
        <TextArea
          label={g.howEn}
          dir="ltr"
          rows={5}
          maxLength={2000}
          value={v.how_en}
          onChange={(e) => put({ how_en: e.target.value })}
        />
        <TextArea
          label={g.howAr}
          dir="rtl"
          rows={5}
          maxLength={2000}
          value={v.how_ar}
          onChange={(e) => put({ how_ar: e.target.value })}
        />
      </div>
      <label className="flex items-center gap-3 text-sm">
        <input
          type="checkbox"
          className="accent-accent size-4"
          checked={v.secondary}
          onChange={(e) => put({ secondary: e.target.checked })}
        />
        {g.secondary}
      </label>
      {/* A new game has no file yet, so it can't be shown to anyone. */}
      {game && (
        <label className="flex items-center gap-3 text-sm font-semibold">
          <input
            type="checkbox"
            className="accent-accent size-4"
            checked={v.published}
            onChange={(e) => put({ published: e.target.checked })}
          />
          {g.publish}
        </label>
      )}
      {problem && <Alert tone="error">{reason ? g[reason] : errorMessage(t, problem)}</Alert>}
      {saved && <Alert tone="success">{g.saved}</Alert>}
      <Button type="submit" disabled={busy || missing} className="self-start">
        {game ? g.save : g.create}
      </Button>
    </form>
  );
}
