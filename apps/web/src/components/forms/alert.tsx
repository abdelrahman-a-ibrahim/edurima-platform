/** Inline message box for form-level errors and confirmations (announced to screen readers). */
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export function Alert({ tone, children }: { tone: "error" | "success"; children: ReactNode }) {
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn(
        "rounded-lg border px-4 py-3 text-sm",
        tone === "error" ? "border-danger text-danger" : "border-teal text-ink",
      )}
    >
      {children}
    </div>
  );
}
