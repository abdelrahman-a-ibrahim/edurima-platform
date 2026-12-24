/**
 * Any address under /ar or /en that no page answers. Without this file Next
 * shows its own page, outside our layout.
 */
import { notFound } from "next/navigation";

export default function MissingPage(): never {
  notFound();
}
