"use client";
/** A box to paste a list of people into, or to fill from a CSV file (#382). */
import { TextArea } from "@/components/admin/textarea";
import type { Dictionary } from "@/i18n/get-dictionary";
import { interpolate } from "@/lib/format";

/** Larger files aren't lists of people. */
const MAX_BYTES = 500_000;

export function ListInput({
  label,
  hint,
  example,
  value,
  wrong,
  onChange,
  t,
}: {
  label: string;
  hint: string;
  example: string;
  value: string;
  /** Numbers of lines that couldn't be read. */
  wrong: number[];
  onChange: (text: string) => void;
  t: Dictionary["organisation"];
}) {
  return (
    <div className="flex flex-col gap-2">
      <TextArea
        label={label}
        hint={hint}
        error={
          wrong.length
            ? interpolate(t.wrongLines, { list: wrong.slice(0, 10).join(" · ") })
            : undefined
        }
        rows={5}
        // Empty, "auto" would mean left to right, also for an Arabic example.
        dir={value ? "auto" : undefined}
        placeholder={example}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
      <label className="text-accent cursor-pointer self-start text-sm font-semibold underline focus-within:outline-2">
        {t.fromFile}
        <input
          type="file"
          accept=".csv,text/csv,text/plain"
          className="sr-only"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            // The same file can be chosen again after a correction.
            e.target.value = "";
            if (file && file.size <= MAX_BYTES) onChange(await file.text());
          }}
        />
      </label>
    </div>
  );
}
