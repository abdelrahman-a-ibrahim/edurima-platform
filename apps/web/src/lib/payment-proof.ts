/**
 * Rules for payment screenshots (#152), checked before uploading so the
 * student hears about a wrong file at once. The API and storage check again.
 */
export const PROOF_TYPES = ["image/jpeg", "image/png", "image/webp"] as const;
export type ProofType = (typeof PROOF_TYPES)[number];

/** Same limit as the API's PAYMENT_PROOF_MAX_BYTES default. */
export const PROOF_MAX_BYTES = 8 * 1024 ** 2;

/** What is wrong with the file, or null when it can be uploaded. */
export function proofProblem(file: { type: string; size: number }): "type" | "size" | null {
  if (!(PROOF_TYPES as readonly string[]).includes(file.type) || file.size === 0) return "type";
  return file.size > PROOF_MAX_BYTES ? "size" : null;
}
