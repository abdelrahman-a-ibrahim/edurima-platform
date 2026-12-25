/** The dictionary slices the family components need (they ship to the browser). */
import type { Dictionary } from "@/i18n/get-dictionary";

export type FamilyText = Pick<Dictionary, "family" | "points" | "errors">;
