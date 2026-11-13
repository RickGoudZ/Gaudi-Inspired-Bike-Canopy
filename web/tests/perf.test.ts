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

const median = (xs: number[]): number => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];

// Slow (about 30 s): runs on CI, or locally with PERF=1.
const run = process.env.PERF || process.env.CI ? describe : describe.skip;

run("roof timing", () => {
  it("warm re-solve after a 0.3 m pillar move, real network vs draft", () => {
    const model = roof();
    const net = discretise(model);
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

    // Median of 3 runs for each timing, to ride out noisy CI machines.
    const colds: number[] = [], warms: number[] = [], drafts: number[] = [];
    let warmIt = 0, draftIt = 0, draftFlag = false;
    for (let run = 0; run < 3; run++) {
      const t0 = performance.now();
      const cold = solve(net, model.settings);
      colds.push(performance.now() - t0);

      const t1 = performance.now();
      cold.moveFixed(X0);
      while (!cold.status.done) cold.step(1000);
      warms.push(performance.now() - t1);
      warmIt = cold.status.iterations;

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
      drafts.push(performance.now() - t2);
      draftIt = f.status!.iterations;
      draftFlag = f.draft === true;
    }
    expect(draftFlag).toBe(true);
    const coldMs = median(colds), warmMs = median(warms), draftMs = median(drafts);

    console.log(
      `roof cold ${coldMs.toFixed(0)} ms (${net.links.length / 2} links); warm real ${warmMs.toFixed(0)} ms (${warmIt} it); draft ${draftMs.toFixed(0)} ms (${draftIt} it); medians of 3`,
    );
    if (process.env.CI) {
      // Shared runners are noisy: only require the draft to be faster, and log the ratio.
      console.log(`draft/warm ratio ${(draftMs / warmMs).toFixed(2)}`);
      expect(draftMs).toBeLessThan(warmMs);
    } else {
      expect(warmMs).toBeLessThan(3000); // absolute bound is for local machines only
      expect(draftMs * 1.5).toBeLessThanOrEqual(warmMs);
    }
  }, 300000);
});
