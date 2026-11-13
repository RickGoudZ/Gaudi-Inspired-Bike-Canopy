import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { discretise, solve } from "../src/solver";
import type { Model } from "../src/solver";
import { SolveSession } from "../src/solver/session";

const roof = (): Model => JSON.parse(readFileSync(join(__dirname, "fixtures", "roof.json"), "utf-8")).model;

function moved(m: Model): { model: Model; pos: Record<string, { x: number; y: number; z: number }> } {
  const model: Model = JSON.parse(JSON.stringify(m));
  const p = model.pillars.find((q) => q.id === "E4")!;
  p.x -= 0.3;
  return { model, pos: { E4: { x: p.x, y: p.y, z: p.z } } };
}

describe("roof timing", () => {
  it("warm re-solve after a 0.3 m pillar move, real network vs draft", () => {
    const model = roof();
    const net = discretise(model);
    const t0 = performance.now();
    const cold = solve(net, model.settings);
    const coldMs = performance.now() - t0;

    const { model: m2, pos } = moved(model);
    // Frozen topology, as a live drag does: only the pillar nodes move.
    const X0 = net.X0.slice();
    for (const chain of m2.chains) {
      const ids = net.chainNodes[chain.id];
      for (const [end, node] of [[chain.start, ids[0]], [chain.end, ids[ids.length - 1]]] as const) {
        if (!("pillar" in end) || end.pillar !== "E4") continue;
        X0[3 * node] = pos.E4.x;
        X0[3 * node + 1] = pos.E4.y;
        X0[3 * node + 2] = -pos.E4.z;
      }
    }
    const t1 = performance.now();
    cold.moveFixed(X0);
    while (!cold.status.done) cold.step(1000);
    const warmMs = performance.now() - t1;

    const s = new SolveSession();
    s.draftLinkLength = 0.5;
    s.setModel(model);
    let f = s.tick(1000);
    while (f.state === "settling" || f.state === "verifying") f = s.tick(1000);
    s.beginDrag();
    const t2 = performance.now();
    s.dragPillars(pos);
    f = s.tick(1000);
    while (!f.status!.done) f = s.tick(1000);
    const draftMs = performance.now() - t2;
    expect(f.draft).toBe(true);

    console.log(
      `roof cold ${coldMs.toFixed(0)} ms (${net.links.length / 2} links); warm real ${warmMs.toFixed(0)} ms (${cold.status.iterations} it); draft ${draftMs.toFixed(0)} ms (${f.status!.iterations} it)`,
    );
    expect(warmMs).toBeLessThan(3000);
    expect(draftMs * 2).toBeLessThanOrEqual(warmMs);
  }, 120000);
});
