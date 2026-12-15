"use client";
/**
 * Small "Copy" button for values people must type into another app (InstaPay
 * address, amount, reference code). Shows "Copied" for 2 seconds and
 * announces it to screen readers.
 */
import { useState } from "react";

import { CheckIcon } from "@/components/icons";
import { buttonClass } from "@/components/ui/button";

export function CopyButton({
  value,
  label,
  copyText,
  copiedText,
}: {
  value: string;
  /** Accessible name, e.g. "Copy Exact amount". */
  label: string;
  copyText: string;
  copiedText: string;
}) {
  const [copied, setCopied] = useState(false);

  // Copy, then show the confirmation briefly.
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard blocked (old browser or permissions): the value stays selectable.
    }
  }

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={label}
      className={buttonClass("pill", "h-9 shrink-0 gap-1.5 px-3 text-sm")}
    >
      {copied && <CheckIcon aria-hidden />}
      <span aria-live="polite">{copied ? copiedText : copyText}</span>
    </button>
  );
}
