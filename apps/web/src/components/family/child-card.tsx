"use client";
/**
 * One child, for their guardian (#373): whether the account works, and what the
 * guardian can do. Each task opens in place, one at a time.
 */
import { useRouter } from "next/navigation";
import { type ReactNode, useState } from "react";

import { GuardianSwitch } from "@/components/points/guardian-switch";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button, buttonClass } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { cn } from "@/lib/cn";
import type { Child, FamilyRules } from "@/lib/family";
import { formatDateTime, formatNumber, interpolate } from "@/lib/format";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH } from "@/lib/password";
import { saveBlob } from "@/lib/save-blob";

import { Consent } from "./consent";
import type { FamilyText } from "./types";

type Task = "edit" | "password" | "consent" | "withdraw" | "delete";

export function ChildCard({
  child,
  locale,
  rules,
  today,
  onBoard,
  summary,
  t,
}: {
  child: Child;
  locale: Locale;
  rules: FamilyRules;
  today: string;
  /** Whether the guardian lets the child be on the weekly board; null while points are off. */
  onBoard: boolean | null;
  /** How the child is doing, rendered on the server (#378). */
  summary: ReactNode;
  t: FamilyText;
}) {
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [task, setTask] = useState<Task | null>(null);
  const [done, setDone] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState(child.full_name);
  const [birthDate, setBirthDate] = useState(child.birth_date);
  const [agreed, setAgreed] = useState(false);
  const f = t.family;
  const params = { params: { path: { child_id: child.id } } };

  /** Open a task (or close it), always starting clean. */
  function open(next: Task | null) {
    setTask(next === task ? null : next);
    setPassword("");
    setAgreed(false);
    setDone("");
    setName(child.full_name);
    setBirthDate(child.birth_date);
  }

  // Each task is one call; on success it closes and the list is read again.
  const calls = {
    edit: () =>
      api.PATCH("/family/children/{child_id}", {
        ...params,
        body: { full_name: name.trim(), birth_date: birthDate },
      }),
    password: () =>
      api.PUT("/family/children/{child_id}/password", {
        ...params,
        body: { new_password: password },
      }),
    consent: () =>
      api.PUT("/family/children/{child_id}/consent", {
        ...params,
        body: { version: rules.consent_version, locale },
      }),
    withdraw: () => api.DELETE("/family/children/{child_id}/consent", params),
    delete: () => api.POST("/family/children/{child_id}/delete", { ...params, body: { password } }),
  };
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!task || !(await run<unknown>(calls[task]))) return;
    open(null);
    setDone(f.done[task]);
    router.refresh();
  }

  // Everything we hold about the child, as a file.
  async function download() {
    const answer = await run(() =>
      api.GET("/family/children/{child_id}/export", { ...params, parseAs: "blob" }),
    );
    if (answer) saveBlob(answer.data as unknown as Blob, "edurima-child-data.json");
  }

  const ready = {
    edit: name.trim() !== "" && birthDate !== "",
    password: password.length >= PASSWORD_MIN_LENGTH,
    consent: agreed,
    withdraw: true,
    delete: password !== "",
  };
  // From 18 the student decides; a new password still helps when they forget theirs (#412).
  const tasks: Task[] = child.adult
    ? ["password"]
    : ["edit", "password", child.active ? "withdraw" : "consent", "delete"];

  return (
    <li className="border-stroke bg-surface flex flex-col gap-4 rounded-3xl border-2 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-display text-xl font-bold">
            <bdi>{child.full_name}</bdi>
          </h3>
          <p className="text-ink-muted text-sm">
            {interpolate(f.age, { n: formatNumber(child.age, locale) })}
            {" · "}
            {f.username}{" "}
            <bdi dir="ltr" className="text-ink font-mono">
              {child.username}
            </bdi>
          </p>
        </div>
        <span
          className={cn(
            "rounded-full border-2 px-3 py-1 text-sm font-semibold",
            child.active ? "border-success text-success" : "border-danger text-danger",
          )}
        >
          {child.active ? f.active : f.stopped}
        </span>
      </div>
      <p className="text-ink-muted text-sm">
        {child.adult
          ? f.adult
          : child.consent_at
            ? interpolate(f.agreedOn, {
                date: formatDateTime(child.consent_at, locale, "Africa/Cairo"),
              })
            : child.active
              ? f.noConsentNeeded
              : f.waiting}
      </p>

      {summary}
      {onBoard !== null && <GuardianSwitch childId={child.id} initial={onBoard} t={t} />}

      <div className="flex flex-wrap gap-2">
        {tasks.map((item) => (
          <button
            key={item}
            type="button"
            aria-expanded={task === item}
            onClick={() => open(item)}
            className={buttonClass("pill", item === "delete" ? "text-danger" : undefined)}
          >
            {f.tasks[item]}
          </button>
        ))}
        {!child.adult && (
          <button type="button" onClick={download} disabled={busy} className={buttonClass("pill")}>
            {f.download}
          </button>
        )}
      </div>

      {task && (
        <form method="post" onSubmit={submit} className="flex flex-col gap-4">
          {task === "edit" && (
            <>
              <Field
                label={f.name}
                maxLength={120}
                autoComplete="off"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
              <Field
                label={f.birthDate}
                type="date"
                max={today}
                autoComplete="off"
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
              />
            </>
          )}
          {task === "consent" && (
            <Consent locale={locale} checked={agreed} onChange={setAgreed} t={t} />
          )}
          {task === "withdraw" && <p className="text-sm">{f.withdrawBody}</p>}
          {task === "delete" && <p className="text-sm">{f.deleteBody}</p>}
          {(task === "password" || task === "delete") && (
            <Field
              label={task === "delete" ? f.yourPassword : f.newPassword}
              hint={task === "delete" ? undefined : f.passwordHint}
              type="password"
              reveal={{ show: f.show, hide: f.hide }}
              dir="ltr"
              autoComplete={task === "delete" ? "current-password" : "new-password"}
              maxLength={PASSWORD_MAX_LENGTH}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
          <Button
            type="submit"
            disabled={busy || !ready[task]}
            className={cn(
              "self-start",
              (task === "delete" || task === "withdraw") && "bg-danger text-white dark:text-white",
            )}
          >
            {f.confirm[task]}
          </Button>
        </form>
      )}
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      {done && <Alert tone="success">{done}</Alert>}
    </li>
  );
}
