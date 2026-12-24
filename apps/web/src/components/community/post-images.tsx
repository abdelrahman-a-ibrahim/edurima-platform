/** The images of a post (#360). The author also sees images that are not ready or were refused. */
import { AutoRefresh } from "@/components/auto-refresh";
import type { Dictionary } from "@/i18n/get-dictionary";
import type { PostImage } from "@/lib/community";
import { formatNumber, interpolate } from "@/lib/format";

type Props = { images: PostImage[]; locale: string; t: Dictionary["community"] };

export function PostImages({ images, locale, t }: Props) {
  if (images.length === 0) return null;
  return (
    <>
      <ul className="mt-5 grid gap-3 sm:grid-cols-2">
        {images.map((image, i) => (
          <li key={image.id} className="min-w-0">
            {image.url ? (
              <a
                href={image.url}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={interpolate(t.imageOpen, { n: formatNumber(i + 1, locale) })}
                className="border-stroke bg-surface-2 block overflow-hidden rounded-xl border"
              >
                {/* eslint-disable-next-line @next/next/no-img-element -- signed, short-lived address */}
                <img
                  src={image.url}
                  alt={image.alt}
                  width={image.width ?? undefined}
                  height={image.height ?? undefined}
                  className="max-h-96 w-full object-contain"
                />
              </a>
            ) : (
              <p
                role="status"
                className="border-stroke text-ink-muted grid h-full min-h-32 place-items-center rounded-xl border-2 border-dashed p-4 text-center text-sm"
              >
                {image.status === "rejected" ? t.imageRejected : t.imagePreparing}
              </p>
            )}
          </li>
        ))}
      </ul>
      {images.some((i) => i.status === "processing") && <AutoRefresh seconds={5} />}
    </>
  );
}
