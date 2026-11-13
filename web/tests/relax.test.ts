import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { discretise, remapPositions, runChecks, solve, tensionLimit, Relaxer } from "../src/solver";
import type { Model } from "../src/solver";

interface Fixture {
  name: string;
  model: Model;
  result: {
    X: number[][];
    converged: boolean;
    taut: string[];
    checks: {
      outside_site_nodes: number;
      warnings: string[];
      min_clearance: number | null;
      clearance_ok: boolean;
      taut_chains: string[];
    };
  };
}

const dir = join(__dirname, "fixtures");
const fixtures = readdirSync(dir)
  .filter((f) => f.endsWith(".json"))
  .map((f) => JSON.parse(readFileSync(join(dir, f), "utf-8")) as Fixture);
const byName = (n: string) => fixtures.find((f) => f.name === n)!;

function maxError(X: Float64Array, ref: number[][]): number {
  let worst = 0;
  ref.forEach((row, i) => {
    for (let a = 0; a < 3; a++) worst = Math.max(worst, Math.abs(X[3 * i + a] - row[a]));
  });
  return worst;
}

describe("parity", () => {
  for (const f of fixtures) {
    it(`parity ${f.name}`, () => {
      const net = discretise(f.model);
      const t0 = performance.now();
      const r = solve(net, f.model.settings);
      const ms = performance.now() - t0;
      const err = maxError(r.X, f.result.X);
      console.log(`${f.name}: max position error ${err.toExponential(3)} m, ${ms.toFixed(0)} ms, ${r.status.iterations} it`);
      expect(r.X.length).toBe(f.result.X.length * 3);
      expect(err).toBeLessThan(0.01);
      expect(r.status.taut).toEqual(f.result.taut);
      expect(r.status.converged).toBe(f.result.converged);
      const c = runChecks(f.model, net, r);
      expect(c.outsideSiteNodes).toBe(f.result.checks.outside_site_nodes);
      expect(c.warnings).toEqual(f.result.checks.warnings);
      expect(c.tautChains).toEqual(f.result.checks.taut_chains);
      expect(c.clearanceOk).toBe(f.result.checks.clearance_ok);
      if (f.result.checks.min_clearance === null) expect(c.minClearance).toBeNull();
      else expect(Math.abs(c.minClearance! - f.result.checks.min_clearance)).toBeLessThan(0.01);
    });
  }
});

describe("relax", () => {
  it("tensionLimit(1e-4) matches Python", () => {
    expect(Math.abs(tensionLimit(1e-4) - 10.2)).toBeLessThan(0.1);
    expect(tensionLimit(1e-4)).toBeCloseTo(1.0 / (8.0 * Math.sqrt((3.0 * 4.0 * 1e-4) / 8.0)), 9);
  });

  it("moveFixed then step converges to the same shape as a cold solve", () => {
    const f = byName("single");
    const net = discretise(f.model);
    const warm = solve(net, f.model.settings);
    const moved: Model = JSON.parse(JSON.stringify(f.model));
    const p2 = moved.pillars.find((p) => p.id === "P2")!;
    p2.x = 5.5;
    p2.y = 0;
    p2.z = 0;
    moved.chains[0].slack_ratio = (moved.chains[0].slack_ratio * 5) / 5.5; // same chain length, same link count
    const net2 = discretise(moved);
    expect(net2.links.length).toBe(net.links.length);
    const cold = solve(net2, moved.settings);
    warm.moveFixed(net2.X0);
    while (!warm.status.done) warm.step(1000);
    expect(warm.status.iterations).toBeLessThan(cold.status.iterations);
    expect(warm.status.converged).toBe(true);
    let worst = 0;
    for (let q = 0; q < cold.X.length; q++) worst = Math.max(worst, Math.abs(cold.X[q] - warm.X[q]));
    expect(worst).toBeLessThan(0.01);
  });

  it("moveFixed resets the iteration budget", () => {
    const f = byName("single");
    const model: Model = JSON.parse(JSON.stringify(f.model));
    model.settings.max_iterations = 2000;
    const net = discretise(model);
    const r = solve(net, model.settings);
    expect(r.status.converged).toBe(true);
    for (const x of [5.02, 5.04, 5.06]) {
      const X0 = net.X0.slice();
      for (let i = 0; i < net.fixed.length; i++) if (net.fixed[i] && X0[3 * i] > 1) X0[3 * i] = x;
      r.moveFixed(X0);
      expect(r.status.iterations).toBe(0);
      while (!r.status.done) r.step(1000);
      expect(r.status.outOfIterations).toBe(false);
      expect(r.status.converged).toBe(true);
    }
  });

  it("warm start after adding a weight takes fewer than half the iterations of a cold solve", () => {
    const f = byName("single");
    const model: Model = JSON.parse(JSON.stringify(f.model));
    model.settings.link_length = 0.25;
    model.pillars = [
      { id: "P1", x: 0, y: 0, z: 0 },
      { id: "P2", x: 20, y: 0, z: 0 },
    ];
    model.chains = [{ id: "C1", start: { pillar: "P1" }, end: { pillar: "P2" }, slack_ratio: model.chains[0].slack_ratio }];
    model.point_weights = [];
    model.junction_optouts = [];
    const net = discretise(model);
    const cold = solve(net, model.settings);
    model.point_weights = [{ id: "W1", chain: "C1", at: 0.5, magnitude: 1 }];
    const net2 = discretise(model);
    const fresh = solve(net2, model.settings);
    const warm = solve(net2, model.settings, remapPositions(net2, net, cold.X), cold.tension);
    console.log(`warm ${warm.status.iterations} vs fresh ${fresh.status.iterations}`);
    expect(warm.status.converged).toBe(true);
    expect(warm.status.iterations).toBeLessThan(fresh.status.iterations / 2);
    let worst = 0;
    for (let q = 0; q < fresh.X.length; q++) worst = Math.max(worst, Math.abs(fresh.X[q] - warm.X[q]));
    expect(worst).toBeLessThan(0.02);
  });

  it("step runs in chunks and can be abandoned", () => {
    const f = byName("single");
    const r = new Relaxer(discretise(f.model), f.model.settings);
    expect(r.step(10).iterations).toBe(10);
    expect(r.status.done).toBe(false);
  });

  it("roof solves in under 10 s in Node", () => {
    const f = byName("roof");
    const net = discretise(f.model);
    const t0 = performance.now();
    solve(net, f.model.settings);
    const s = (performance.now() - t0) / 1000;
    console.log(`roof solve: ${s.toFixed(2)} s`);
    expect(s).toBeLessThan(10);
  }, 60000);
});
