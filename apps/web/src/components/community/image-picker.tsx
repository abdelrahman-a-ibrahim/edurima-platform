"use client";
/**
 * Chooses up to four images for a post (#360). Each goes straight to private
 * storage with a signed URL as soon as it is chosen; the post then names them.
 */
import { useEffect, useRef, useState } from "react";

import { ActionButton } from "@/components/community/action-button";
import { Alert } from "@/components/forms/alert";
import { Field } from "@/components/forms/field";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, withRefresh } from "@/lib/api/client";
import { errorMessage, type Problem } from "@/lib/api/errors";
import { IMAGE_TYPES, imageProblem, MAX_IMAGES } from "@/lib/community-view";
import { formatNumber, interpolate } from "@/lib/format";
import { putFile } from "@/lib/put-file";

/** An image of the post being written. */
export type Picked = {
  /** Stable while uploading, when there is no id yet. */
  key: string;
  /** From the API, once uploaded. */
  id: string | null;
  preview: string | null;
  alt: string;
  percent: number;
};

type Props = {
  images: Picked[];
  /** Same as a state setter: uploads finish in any order. */
  onChange: (change: (images: Picked[]) => Picked[]) => void;
  locale: string;
  t: Pick<Dictionary, "community" | "errors">;
};

export function ImagePicker({ images, onChange, locale, t }: Props) {
  const c = t.community;
  const [error, setError] = useState<string | null>(null);

  // Previews of chosen files live in memory until the form closes.
  const previews = useRef<string[]>([]);
  useEffect(() => {
    const urls = previews.current;
    return () => urls.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  const change = (key: string, values: Partial<Picked>) =>
    onChange((all) => all.map((i) => (i.key === key ? { ...i, ...values } : i)));

  /** Ask for a URL and send the file; returns the image's id. Throws the message to show. */
  async function upload(file: File, key: string): Promise<string> {
    const ticket = await withRefresh(() =>
      api.POST("/community/images", { body: { content_type: file.type, size: file.size } }),
    );
    if (!ticket.data) throw new Error(errorMessage(t, ticket.error as Problem | undefined));
    const { id, url, headers } = ticket.data;
    if (!(await putFile(url, headers, file, (percent) => change(key, { percent })))) {
      throw new Error(c.imageFailed);
    }
    return id;
  }

  async function add(files: File[]) {
    setError(null);
    for (const file of files.slice(0, MAX_IMAGES - images.length)) {
      const problem = imageProblem(file);
      if (problem) {
        setError(problem === "type" ? c.imageType : c.imageSize);
        continue;
      }
      const key = crypto.randomUUID();
      const preview = URL.createObjectURL(file);
      previews.current.push(preview);
      onChange((all) => [...all, { key, id: null, preview, alt: "", percent: 0 }]);
      try {
        change(key, { id: await upload(file, key) });
      } catch (reason) {
        // Our own message, or the browser's when the network drops.
        const ours = reason instanceof Error && !(reason instanceof TypeError);
        setError(ours ? reason.message : c.imageFailed);
        onChange((all) => all.filter((i) => i.key !== key));
      }
    }
  }

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="mb-1 text-sm font-semibold">{c.images}</legend>
      <p className="text-ink-muted text-xs">{c.imagesHint}</p>
      {images.length > 0 && (
        <ul className="flex flex-col gap-3">
          {images.map((image, i) => (
            <li
              key={image.key}
              className="border-stroke flex flex-wrap items-start gap-3 rounded-xl border-2 p-3"
            >
              {image.preview ? (
                // eslint-disable-next-line @next/next/no-img-element -- a local or signed address
                <img src={image.preview} alt="" className="size-20 rounded-lg object-cover" />
              ) : (
                <span className="bg-surface-2 size-20 rounded-lg" aria-hidden />
              )}
              <div className="min-w-48 flex-1">
                {image.id === null ? (
                  <p role="status" className="text-ink-muted text-sm">
                    {interpolate(c.imageUploading, {
                      percent: formatNumber(image.percent, locale),
                    })}
                  </p>
                ) : (
                  <Field
                    label={c.imageAlt}
                    hint={c.imageAltHint}
                    dir="auto"
                    maxLength={200}
                    value={image.alt}
                    onChange={(e) => change(image.key, { alt: e.target.value })}
                  />
                )}
              </div>
              <ActionButton
                danger
                onClick={() => onChange((all) => all.filter((x) => x.key !== image.key))}
              >
                {interpolate(c.removeImage, { n: formatNumber(i + 1, locale) })}
              </ActionButton>
            </li>
          ))}
        </ul>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      {images.length < MAX_IMAGES && (
        // A styled label opens the native file picker; the ring shows keyboard focus.
        <label className="border-ink hover:bg-surface-2 focus-within:ring-accent w-fit cursor-pointer rounded-full border-2 px-4 py-1.5 text-sm font-semibold focus-within:ring-2">
          {c.addImage}
          <input
            type="file"
            multiple
            accept={IMAGE_TYPES.join(",")}
            className="sr-only"
            onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              // Allow choosing the same file again after an error.
              e.target.value = "";
              void add(files);
            }}
          />
        </label>
      )}
    </fieldset>
  );
}
