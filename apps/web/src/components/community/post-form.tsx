"use client";
/** Writes a new post, or changes one's own (#360). */
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Select } from "@/components/admin/select";
import { ActionButton } from "@/components/community/action-button";
import { CodeTextArea } from "@/components/community/code-textarea";
import { ImagePicker, type Picked } from "@/components/community/image-picker";
import { useAction } from "@/components/community/use-action";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import { Button } from "@/components/ui/button";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";

type Kind = "question" | "discussion";

type Props = {
  /** The spaces the member may write in; only for a new post. */
  spaces: { id: string; name: string }[];
  spaceId?: string;
  /** Set when changing a post; its space and type stay as they are. */
  post?: { id: string; title: string; body: string; images: Picked[] };
  locale: string;
  t: Pick<Dictionary, "community" | "errors">;
};

export function PostForm({ spaces, spaceId, post, locale, t }: Props) {
  const c = t.community;
  const router = useRouter();
  const { busy, problem, run } = useAction();
  const [space, setSpace] = useState(spaceId ?? spaces[0]?.id ?? "");
  const [kind, setKind] = useState<Kind>("question");
  const [title, setTitle] = useState(post?.title ?? "");
  const [body, setBody] = useState(post?.body ?? "");
  const [images, setImages] = useState<Picked[]>(post?.images ?? []);
  // Mistakes are shown after the first try, then follow the typing.
  const [tried, setTried] = useState(false);
  const shortTitle = title.trim().length < 5;
  const emptyBody = !body.trim();
  const uploading = images.some((i) => i.id === null);

  async function send(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (shortTitle || emptyBody || uploading) return;
    const text = {
      title,
      body,
      images: images.flatMap((i) => (i.id ? [{ id: i.id, alt: i.alt }] : [])),
    };
    let id = post?.id;
    if (post) {
      const path = { params: { path: { post_id: post.id } } };
      if (!(await run(() => api.PUT("/community/posts/{post_id}", { ...path, body: text }))))
        return;
    } else {
      const answer = await run(() =>
        api.POST("/community/posts", { body: { ...text, space_id: space, kind } }),
      );
      if (!answer?.data) return;
      id = answer.data.id;
    }
    router.push(`/${locale}/community/${id}`);
    router.refresh();
  }

  return (
    <form onSubmit={send} noValidate className="flex flex-col gap-6">
      {!post && (
        <>
          <Select label={c.space} value={space} onChange={(e) => setSpace(e.target.value)}>
            {spaces.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-semibold">{c.kind}</legend>
            {(["question", "discussion"] as const).map((value) => (
              <label key={value} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="kind"
                  value={value}
                  checked={kind === value}
                  onChange={() => setKind(value)}
                  className="accent-accent size-4"
                />
                {value === "question" ? c.kindQuestion : c.kindDiscussion}
              </label>
            ))}
          </fieldset>
        </>
      )}
      <Field
        label={c.titleLabel}
        hint={c.titleHint}
        error={tried && shortTitle ? c.tooShort : undefined}
        dir="auto"
        maxLength={150}
        value={title}
        onChange={(e) => setTitle(e.target.value)}
      />
      <CodeTextArea
        label={c.bodyLabel}
        hint={c.bodyHint}
        error={tried && emptyBody ? c.required : undefined}
        insertCode={c.insertCode}
        value={body}
        onText={setBody}
        rows={10}
        maxLength={10_000}
      />
      <ImagePicker images={images} onChange={setImages} locale={locale} t={t} />
      {problem && <Alert tone="error">{errorMessage(t, problem)}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={busy || uploading}>
          {busy ? c.saving : post ? c.save : c.publish}
        </Button>
        <ActionButton onClick={() => router.back()}>{c.cancel}</ActionButton>
      </div>
    </form>
  );
}
