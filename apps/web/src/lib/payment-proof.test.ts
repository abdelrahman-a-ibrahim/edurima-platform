/** Which files a student may send as proof of payment (#152). */
import { describe, expect, it } from "vitest";

import { PROOF_MAX_BYTES, proofProblem } from "./payment-proof";

describe("proofProblem", () => {
  it("accepts phone screenshots up to the limit", () => {
    expect(proofProblem({ type: "image/png", size: 300_000 })).toBeNull();
    expect(proofProblem({ type: "image/jpeg", size: PROOF_MAX_BYTES })).toBeNull();
  });
  it("refuses other types, empty files and files over the limit", () => {
    expect(proofProblem({ type: "application/pdf", size: 10 })).toBe("type");
    expect(proofProblem({ type: "image/svg+xml", size: 10 })).toBe("type");
    expect(proofProblem({ type: "image/png", size: 0 })).toBe("type");
    expect(proofProblem({ type: "image/png", size: PROOF_MAX_BYTES + 1 })).toBe("size");
  });
});
