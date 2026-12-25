"use client";
/** Opens the browser's print window, where the certificate can be saved as a PDF (#425). */
import { Button } from "@/components/ui/button";

export function PrintButton({ label }: { label: string }) {
  return (
    <Button type="button" onClick={() => window.print()}>
      {label}
    </Button>
  );
}
