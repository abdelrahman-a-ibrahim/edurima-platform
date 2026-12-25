"use client";
/** Projects with one organisation (#385): stage, dates, notes and files. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { useAction } from "@/components/forms/use-action";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { AdminProject } from "@/lib/admin";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { PROJECT_STAGES } from "@/lib/projects";

import { type FileCalls, FileList, type StoredFile } from "../file-list";
import { Select } from "../select";
import { TextArea } from "../textarea";
import { ProjectStatus } from "./project-status";

type Text = Pick<Dictionary, "adminProjects" | "adminFiles" | "errors">;

/** Add a project, or change one. */
function ProjectForm({
  organisationId,
  project,
  onDone,
  onCancel,
  t,
}: {
  organisationId: string;
  project?: AdminProject;
  onDone: () => void;
  onCancel: () => void;
  t: Text;
}) {
  const p = t.adminProjects;
  const { busy, problem, run } = useAction();
  const [form, setForm] = useState({
    title: project?.title ?? "",
    stage: project?.stage ?? PROJECT_STAGES[0],
    starts_on: project?.starts_on ?? "",
    due_on: project?.due_on ?? "",
    notes: project?.notes ?? "",
  });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });
  const wrongDates = !!form.starts_on && !!form.due_on && form.due_on < form.starts_on;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    // An empty date means that we don't know it yet.
    const body = { ...form, starts_on: form.starts_on || null, due_on: form.due_on || null };
    const answer = await run(() =>
      project
        ? api.PUT("/admin/projects/{project_id}", {
            params: { path: { project_id: project.id } },
            body,
          })
        : api.POST("/admin/organisations/{organisation_id}/projects", {
            params: { path: { organisation_id: organisationId } },
            body,
          }),
    );
    if (answer) onDone();
  }

  return (
    <form
      onSubmit={submit}
      className="border-ink bg-surface flex flex-col gap-4 rounded-2xl border-2 p-5"
    >
      <Field
        label={p.name}
        hint={p.nameHint}
        required
        maxLength={160}
        value={form.title}
        onChange={set("title")}
      />
      <div className="grid gap-4 sm:grid-cols-3">
        <Select label={p.stage} value={form.stage} onChange={set("stage")}>
          {PROJECT_STAGES.map((s) => (
            <option key={s} value={s}>
              {p.stages[s]}
            </option>
          ))}
        </Select>
        <Field label={p.startsOn} type="date" value={form.starts_on} onChange={set("starts_on")} />
        <Field
          label={p.dueOn}
          type="date"
          value={form.due_on}
          onChange={set("due_on")}
          error={wrongDates ? p.datesWrong : undefined}
        />
      </div>
      <TextArea
        label={p.notes}
        hint={p.notesHint}
        rows={5}
        maxLength={10000}
        value={form.notes}
        onChange={set("notes")}
      />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex gap-3">
        <Button type="submit" disabled={busy || wrongDates || !form.title.trim()}>
          {p.save}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          {p.cancel}
        </Button>
      </div>
    </form>
  );
}

/** The files of a project; they change without closing the form next to them. */
function ProjectFiles({ project, locale, t }: { project: AdminProject; locale: Locale; t: Text }) {
  const router = useRouter();
  const [files, setFiles] = useState<StoredFile[]>(project.files);
  const params = { path: { project_id: project.id } };
  /** These calls answer with the whole project; the list needs its files. */
  const filesOf = <T extends { data?: AdminProject }>(answer: T) => ({
    ...answer,
    data: answer.data?.files,
  });
  const one = (id: string) => ({ params: { path: { file_id: id } } });
  const calls: FileCalls = {
    sign: (body) => api.POST("/admin/projects/{project_id}/files/upload", { params, body }),
    attach: async (body) =>
      filesOf(await api.POST("/admin/projects/{project_id}/files", { params, body })),
    remove: async (id) => filesOf(await api.DELETE("/admin/project-files/{file_id}", one(id))),
    address: (id) => api.GET("/admin/project-files/{file_id}/download", one(id)),
  };
  return (
    <FileList
      title={t.adminProjects.files}
      files={files}
      onChange={(next) => {
        setFiles(next);
        // The page's own copy too: opening the form removes this list for a while.
        router.refresh();
      }}
      calls={calls}
      locale={locale}
      t={t}
    />
  );
}

export function Projects({
  organisationId,
  projects,
  locale,
  t,
}: {
  organisationId: string;
  projects: AdminProject[];
  locale: Locale;
  t: Text;
}) {
  const p = t.adminProjects;
  const router = useRouter();
  // The project whose form is open, "new" for the empty form.
  const [open, setOpen] = useState<string | null>(null);
  const form = (project?: AdminProject) => (
    <ProjectForm
      organisationId={organisationId}
      project={project}
      onDone={() => {
        setOpen(null);
        router.refresh();
      }}
      onCancel={() => setOpen(null)}
      t={t}
    />
  );
  return (
    <section id="projects" className="mt-10 scroll-mt-24">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="font-display text-2xl font-extrabold">{p.title}</h2>
          <p className="text-ink-muted mt-1 max-w-2xl text-sm">{p.body}</p>
        </div>
        {open !== "new" && <Button onClick={() => setOpen("new")}>{p.add}</Button>}
      </div>
      {open === "new" && <div className="mt-5">{form()}</div>}
      {projects.length === 0 && open !== "new" && (
        <p className="border-stroke text-ink-muted mt-5 rounded-2xl border-2 border-dashed p-8 text-center">
          {p.none}
        </p>
      )}
      <ul className="mt-5 flex flex-col gap-4">
        {projects.map((project) => (
          <li key={project.id}>
            {open === project.id ? (
              form(project)
            ) : (
              <article className="border-stroke bg-surface rounded-2xl border-2 p-5">
                <h3 className="font-display text-lg font-bold">
                  <bdi>{project.title}</bdi>
                </h3>
                <ProjectStatus project={project} locale={locale} t={p} />
                {project.notes && (
                  <p className="mt-3 text-sm break-words whitespace-pre-line" dir="auto">
                    {project.notes}
                  </p>
                )}
                <ProjectFiles project={project} locale={locale} t={t} />
                <Button
                  variant="secondary"
                  className="mt-4"
                  aria-label={`${p.edit}: ${project.title}`}
                  onClick={() => setOpen(project.id)}
                >
                  {p.edit}
                </Button>
              </article>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
