import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { SolveSession } from "../src/solver/session";
import { isOptedOut } from "../src/view/junctions";

const fixture = (n: string) => JSON.parse(readFileSync(join(__dirname, "fixtures", `${n}.json`), "utf-8"));

function shapeOf(name: string) {
  const model = fixture(name).model;
  const s = new SolveSession();
  s.setModel(model);
  const f = s.tick(50);
  return { model, shape: f.shape! };
}

describe("isOptedOut", () => {
  it("flags the opted-out crossing, in either order", () => {
    const { model, shape } = shapeOf("crossing_optout");
    expect(shape.junctions.length).toBeGreaterThan(0);
    for (const j of shape.junctions) expect(isOptedOut(j.pairs, model.junction_optouts)).toBe(true);
    const [a, b] = model.junction_optouts[0].chains;
    expect(isOptedOut([[b, a]], model.junction_optouts)).toBe(true);
  });
  it("is false for a merged crossing and for empty pairs", () => {
    const { model, shape } = shapeOf("crossing");
    expect(shape.junctions.length).toBeGreaterThan(0);
    for (const j of shape.junctions) expect(isOptedOut(j.pairs, model.junction_optouts)).toBe(false);
    expect(isOptedOut([], [])).toBe(false);
  });
});
