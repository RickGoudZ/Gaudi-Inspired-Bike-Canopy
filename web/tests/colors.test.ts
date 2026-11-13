import { describe, expect, it } from "vitest";
import { forceColor } from "../src/view/colors";

describe("forceColor", () => {
  it("is grey for zero or negative tension", () => {
    expect(forceColor(0, 5)).toEqual([0.6, 0.6, 0.6]);
    expect(forceColor(-1, 5)).toEqual([0.6, 0.6, 0.6]);
  });
  it("ramps from blue to red and clamps", () => {
    const lo = forceColor(1e-9, 5);
    expect(lo[0]).toBeCloseTo(0.2);
    expect(lo[2]).toBeCloseTo(1);
    expect(forceColor(5, 5)).toEqual([1, 0.2, 0.2]);
    expect(forceColor(50, 5)).toEqual([1, 0.2, 0.2]);
  });
  it("is monotonic in red, falling in blue", () => {
    let prev = forceColor(0.01, 1);
    for (let t = 0.1; t <= 1; t += 0.1) {
      const c = forceColor(t, 1);
      expect(c[0]).toBeGreaterThanOrEqual(prev[0]);
      expect(c[2]).toBeLessThanOrEqual(prev[2]);
      prev = c;
    }
  });
});
