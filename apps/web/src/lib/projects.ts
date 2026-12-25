/** Stages of a project with an organisation (#385), in the order it goes through them. */
import type { components } from "./api/schema";

export const PROJECT_STAGES = [
  "planning",
  "work",
  "review",
  "delivered",
  "stopped",
] as const satisfies readonly components["schemas"]["ProjectOut"]["stage"][];
