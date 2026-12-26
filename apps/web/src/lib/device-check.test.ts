/** Decisions of the device check (#467). */
import { describe, expect, it } from "vitest";

import { connectionResult, deviceProblem, HEARD_AT, loudness, median } from "./device-check";

describe("deviceProblem", () => {
  it.each([
    ["NotAllowedError", "denied"],
    ["NotFoundError", "missing"],
    ["OverconstrainedError", "missing"],
    ["NotReadableError", "busy"],
    ["SomethingNew", "other"],
  ])("%s means %s", (name, problem) => {
    expect(deviceProblem(new DOMException("x", name))).toBe(problem);
  });

  it("notices a browser without devices", () => {
    // What calling a function of `undefined` throws.
    expect(deviceProblem(new TypeError("undefined"))).toBe("unsupported");
    expect(deviceProblem("text")).toBe("other");
  });
});

describe("loudness", () => {
  const tone = (volume: number) =>
    Float32Array.from({ length: 1024 }, (_, i) => volume * Math.sin(i / 5));

  it("is 0 for silence and stays within 0 to 100", () => {
    expect(loudness(new Float32Array(1024))).toBe(0);
    expect(loudness(tone(0.0001))).toBe(0);
    expect(loudness(Float32Array.from([1, -1, 1]))).toBe(100);
  });

  it("tells a voice from a quiet room", () => {
    expect(loudness(tone(0.1))).toBeGreaterThan(HEARD_AT);
    expect(loudness(tone(0.005))).toBeLessThan(HEARD_AT);
  });
});

describe("connectionResult", () => {
  it("separates slow, blocked and unreachable", () => {
    expect(connectionResult([40, 60, 900], true)).toBe("good");
    expect(connectionResult([500, 600, 40], true)).toBe("slow");
    // Web pages open, but the network cuts permanent connections.
    expect(connectionResult([40], false)).toBe("blocked");
    expect(connectionResult([], true)).toBe("unreachable");
  });

  it("takes the middle one", () => expect(median([900, 10, 50])).toBe(50));
});
