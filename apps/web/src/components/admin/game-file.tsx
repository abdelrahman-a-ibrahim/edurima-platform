"use client";
/** The file of a game (#406): upload it, try it, and delete the game. */
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/forms/alert";
import { useAction } from "@/components/forms/use-action";
import { GamePlayer } from "@/components/games/game-player";
import { Button } from "@/components/ui/button";
import type { Locale } from "@/i18n/config";
import type { Dictionary } from "@/i18n/get-dictionary";
import { api, apiBaseUrl, withRefresh } from "@/lib/api/client";
import { errorMessage } from "@/lib/api/errors";
import { formatBytes } from "@/lib/format";
import { gameUrl } from "@/lib/games";

import type { AdminGame } from "./game-form";

const REASONS: Record<string, keyof Dictionary["adminGames"]> = {
  game_type: "errType",
  game_size: "errSize",
};

export function GameFile({
  game,
  locale,
  t,
}: {
  game: AdminGame;
  locale: Locale;
  t: Pick<Dictionary, "adminGames" | "games" | "errors">;
}) {
  const g = t.adminGames;
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const { busy, problem, run } = useAction();
  const [asking, setAsking] = useState(false);
  const one = { path: { game_id: game.id } };

  async function upload(file: File) {
    const sent = await run(() =>
      api.PUT("/admin/games/{game_id}/file", {
        params: { ...one, query: { name: file.name } },
        headers: { "Content-Type": "text/html" },
        // The file goes as it is; the types only know JSON and text.
        body: file as unknown as string,
        bodySerializer: (body) => body as unknown as string,
      }),
    );
    if (sent) router.refresh();
  }

  async function remove() {
    if (await run(() => api.DELETE("/admin/games/{game_id}", { params: one }))) {
      router.push(`/${locale}/admin/games`);
      router.refresh();
    }
  }

  const reason = problem?.reason ? REASONS[problem.reason] : undefined;
  return (
    <section className="border-stroke mt-10 flex flex-col gap-5 border-t-2 pt-8">
      <div>
        <h2 className="font-display text-xl font-bold">{g.fileTitle}</h2>
        <p className="text-ink-muted mt-1 max-w-2xl text-sm">{g.fileBody}</p>
      </div>
      {game.file_name && (
        <p className="text-sm">
          <bdi className="font-semibold">{game.file_name}</bdi>{" "}
          <span className="text-ink-muted">{formatBytes(game.file_bytes, locale)}</span>
        </p>
      )}
      {problem && <Alert tone="error">{reason ? g[reason] : errorMessage(t, problem)}</Alert>}
      <input
        ref={input}
        type="file"
        accept=".html,.htm,text/html"
        aria-label={g.fileTitle}
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const file = e.target.files?.[0];
          // The same file can be chosen again after it was changed.
          e.target.value = "";
          if (file) void upload(file);
        }}
      />
      <Button
        type="button"
        variant={game.file_name ? "secondary" : "primary"}
        disabled={busy}
        className="self-start"
        onClick={() => input.current?.click()}
      >
        {busy ? g.uploading : game.file_name ? g.replace : g.upload}
      </Button>
      {game.file_name && (
        <GamePlayer
          // A new file starts from the "Play" button again.
          key={game.version}
          src={gameUrl(`${apiBaseUrl()}/admin/games/${game.id}/play`, game.version, locale)}
          title={locale === "ar" ? game.title_ar : game.title_en}
          before={() => withRefresh(() => api.GET("/admin/games/{game_id}", { params: one }))}
          t={t.games}
        />
      )}
      <div className="border-stroke flex flex-wrap items-center gap-3 border-t-2 pt-6 text-sm">
        {asking ? (
          <>
            <span>{g.deleteConfirm}</span>
            <Button type="button" disabled={busy} onClick={remove}>
              {g.deleteYes}
            </Button>
            <Button type="button" variant="ghost" onClick={() => setAsking(false)}>
              {g.cancel}
            </Button>
          </>
        ) : (
          <Button
            type="button"
            variant="ghost"
            className="text-danger"
            onClick={() => setAsking(true)}
          >
            {g.delete}
          </Button>
        )}
      </div>
    </section>
  );
}
