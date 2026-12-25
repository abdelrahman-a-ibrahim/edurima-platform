/** Addresses of game files (#406). */
import { expect, it } from "vitest";

import { gameUrl } from "./games";

it("tells the game its language and changes with every new file", () => {
  const first = gameUrl("https://api.edurima.com/games/robot/play", "a1", "ar");
  expect(first).toBe("https://api.edurima.com/games/robot/play?lang=ar&v=a1");
  expect(gameUrl("https://api.edurima.com/games/robot/play", "a2", "ar")).not.toBe(first);
});
