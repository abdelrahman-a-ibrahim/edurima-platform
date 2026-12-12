/**
 * Home page placeholder.
 *
 * The real public pages (catalog, cohort pages) arrive with #12; bilingual
 * routing (/en, /ar) arrives with #83. This page only proves the app builds.
 */
export default function Home() {
  return (
    // Centered placeholder using Tailwind utility classes.
    <main className="flex flex-1 flex-col items-center justify-center gap-4 p-16 text-center">
      <h1 className="text-3xl font-semibold tracking-tight">Edurima</h1>
      <p className="text-lg text-zinc-600 dark:text-zinc-400">Understand. Build. Grow.</p>
    </main>
  );
}
