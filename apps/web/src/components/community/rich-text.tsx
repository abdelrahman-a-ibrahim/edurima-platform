/**
 * Shows a member's text: paragraphs, code blocks and links (#360). It builds
 * React elements from parsed data, so whatever people type is never HTML.
 */
import { parseText } from "@/lib/community-text";

export function RichText({ text }: { text: string }) {
  return (
    <div className="flex flex-col gap-3 break-words">
      {parseText(text).map((block, i) =>
        block.type === "code" ? (
          // Code is always left to right; long lines scroll inside the box (also by keyboard).
          <pre
            key={i}
            dir="ltr"
            tabIndex={0}
            className="border-stroke bg-surface-2 overflow-x-auto rounded-xl border p-4 text-start font-mono text-sm leading-relaxed"
          >
            <code>{block.text}</code>
          </pre>
        ) : (
          // Each paragraph takes the direction of its own language.
          <p key={i} dir="auto" className="whitespace-pre-line">
            {block.parts.map((part, j) => {
              if (part.type === "code") {
                return (
                  <code
                    key={j}
                    dir="ltr"
                    className="bg-surface-2 rounded px-1.5 py-0.5 font-mono text-[0.9em]"
                  >
                    {part.text}
                  </code>
                );
              }
              if (part.type === "link") {
                return (
                  // Links by members earn no search ranking and learn nothing about the page.
                  <a
                    key={j}
                    href={part.text}
                    target="_blank"
                    rel="nofollow ugc noopener noreferrer"
                    dir="ltr"
                    className="text-accent break-all underline"
                  >
                    {part.text}
                  </a>
                );
              }
              return part.text;
            })}
          </p>
        ),
      )}
    </div>
  );
}
