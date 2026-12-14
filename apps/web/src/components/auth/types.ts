/** The dictionary slices auth components need (kept small: they ship to the browser). */
import type { Dictionary } from "@/i18n/get-dictionary";

export type AuthText = Pick<Dictionary, "auth" | "errors">;
