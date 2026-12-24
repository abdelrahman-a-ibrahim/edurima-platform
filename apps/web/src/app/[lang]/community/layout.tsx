/** Everything under /community: private pages, and nothing at all while the feature is off (#360). */
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { isAvailable } from "@/config/features";

/** Members only, so never indexed. */
export const metadata: Metadata = { robots: { index: false } };

export default function CommunityLayout({ children }: LayoutProps<"/[lang]/community">) {
  if (!isAvailable("community")) notFound();
  return children;
}
