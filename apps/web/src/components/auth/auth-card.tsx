/**
 * Layout for every auth page (login, sign-up, verify, reset): a chunky form
 * card beside a brand panel (blueprint grid, slogan, a few blocks), stacked on
 * small screens. The brand panel is decorative; the form carries all meaning.
 */
import type { ReactNode } from "react";

export function AuthCard({
  title,
  sideTitle,
  sideBody,
  children,
}: {
  title: string;
  sideTitle: string;
  sideBody: string;
  children: ReactNode;
}) {
  return (
    <section className="mx-auto grid w-full max-w-5xl gap-8 px-4 py-12 md:grid-cols-[1fr_1.1fr] md:py-20">
      {/* Brand panel. */}
      <div className="border-ink bg-accent relative hidden overflow-hidden rounded-3xl border-2 p-10 text-white shadow-[var(--shadow-chunky)] md:flex md:flex-col md:justify-end dark:bg-[#0b3fb8]">
        <div className="bg-blueprint absolute inset-0 opacity-40" aria-hidden="true" />
        <div className="absolute end-8 top-8 flex gap-2" aria-hidden="true">
          <span className="border-ink bg-sun size-12 rotate-6 rounded-xl border-2" />
          <span className="border-ink bg-teal mt-6 size-9 -rotate-6 rounded-lg border-2" />
          <span className="border-ink mt-2 size-7 rotate-12 rounded-md border-2 bg-white" />
        </div>
        <p className="font-display relative text-3xl leading-tight font-extrabold">{sideTitle}</p>
        <p className="relative mt-3 text-white/85">{sideBody}</p>
      </div>

      {/* Form card. */}
      <div className="border-ink bg-surface rounded-3xl border-2 p-8 shadow-[var(--shadow-chunky)] sm:p-10">
        <h1 className="font-display mb-6 text-3xl font-extrabold">{title}</h1>
        {children}
      </div>
    </section>
  );
}
