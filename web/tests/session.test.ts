import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { discretise, newModel, solve, inverted, validate, ModelError } from "../src/solver";
import type { Model } from "../src/solver";
import { SolveSession } from "../src/solver/session";
import type { Frame } from "../src/solver/session";
import { MAX_LINKS, estimateLinks } from "../src/solver/session";

const fixture = (n: string) => JSON.parse(readFileSync(join(__dirname, "fixtures", `${n}.json`), "utf-8"));
const single = (): Model => fixture("single").model;

function settle(s: SolveSession): Frame {
  let f = s.tick(50);
  for (let i = 0; i < 2000 && (f.state === "settling" || f.state === "verifying"); i++) f = s.tick(50);
  return f;
}
const finite = (X: Float64Array) => Array.from(X).every(Number.isFinite);

describe("SolveSession", () => {
  it("empty model is idle", () => {
    const s = new SolveSession();
    s.setModel(newModel());
    const f = s.tick(50);
    expect(f.state).toBe("idle");
    expect(f.shape).toBeNull();
  });

  it("single settles to converged and matches fixture", () => {
    const fx = fixture("single");
    const s = new SolveSession();
    s.setModel(fx.model);
    const f = settle(s);
    expect(f.state).toBe("converged");
    expect(f.checks).not.toBeNull();
    const X = f.shape!.X;
    fx.result.X.forEach((row: number[], i: number) => {
      for (let a = 0; a < 3; a++) {
        // fixture is in the hanging frame, the frame shape in the roof frame
        const expected = a === 2 ? -row[a] : row[a];
        expect(Math.abs(X[3 * i + a] - expected)).toBeLessThan(0.01);
      }
    });
  });

  it("taut fixture ends taut", () => {
    const s = new SolveSession();
    s.setModel(fixture("taut").model);
    const f = settle(s);
    expect(f.state).toBe("taut");
    expect(f.shape!.taut).toEqual(["C1"]);
  });

  it("drag keeps link count", () => {
    const m = single();
    const s = new SolveSession();
    s.draftLinkLength = null; // these cases check the frozen real network
    s.setModel(m);
    const before = settle(s).shape!.chainNodes.C1.length;
    s.beginDrag();
    s.dragPillars({ P2: { x: 6, y: 0, z: 0 } });
    const f = settle(s);
    expect(f.shape!.chainNodes.C1.length).toBe(before);
    expect(["taut", "converged"]).toContain(f.state);
    expect(finite(f.shape!.X)).toBe(true);
  });

  it("zero-length span does not produce NaN", () => {
    const s = new SolveSession();
    s.draftLinkLength = null; // these cases check the frozen real network
    s.setModel(single());
    settle(s);
    s.beginDrag();
    s.dragPillars({ P2: { x: 0, y: 0, z: 0 } });
    const f = settle(s);
    expect(finite(f.shape!.X)).toBe(true);
    // The chain simply hangs folded from one point: the solver reports it converged, not taut.
    expect(["taut", "converged"]).toContain(f.state);
  });

  it("draft drag uses a coarser network, flags frames, and release gives the exact cold result", () => {
    const m = single();
    const s = new SolveSession();
    s.setModel(m);
    const real = settle(s).shape!.chainNodes.C1.length;
    s.beginDrag();
    s.dragPillars({ P2: { x: 5.5, y: 0.5, z: 0 } });
    const d = settle(s);
    expect(d.draft).toBe(true);
    expect(d.shape!.chainNodes.C1.length).toBeLessThan(real);
    expect(finite(d.shape!.X)).toBe(true);
    const m2: Model = { ...m, pillars: m.pillars.map((p) => (p.id === "P2" ? { ...p, x: 5.5, y: 0.5 } : p)) };
    s.endDrag(m2);
    const f = settle(s);
    expect(f.draft).toBeUndefined();
    const refNet = discretise(m2);
    expect(f.shape!.chainNodes.C1.length).toBe(refNet.chainNodes.C1.length);
    const ref = inverted(solve(refNet, m2.settings).X);
    for (let i = 0; i < ref.length; i++) expect(Math.abs(f.shape!.X[i] - ref[i])).toBeLessThan(1e-6);
  });

  it("draft is skipped when it is not coarser than the model", () => {
    const m = single();
    const s = new SolveSession();
    s.draftLinkLength = m.settings.link_length;
    s.setModel(m);
    settle(s);
    s.beginDrag();
    s.dragPillars({ P2: { x: 5.5, y: 0.5, z: 0 } });
    expect(settle(s).draft).toBeUndefined();
  });

  it("final result is cold", () => {
    const m = single();
    const s = new SolveSession();
    s.setModel(m);
    settle(s);
    s.beginDrag();
    s.dragPillars({ P2: { x: 5.5, y: 0.5, z: 0 } });
    settle(s);
    const m2: Model = { ...m, pillars: m.pillars.map((p) => (p.id === "P2" ? { ...p, x: 5.5, y: 0.5 } : p)) };
    s.endDrag(m2);
    const f = settle(s);
    const ref = inverted(solve(discretise(m2), m2.settings).X);
    expect(ref.length).toBe(f.shape!.X.length);
    for (let i = 0; i < ref.length; i++) expect(Math.abs(f.shape!.X[i] - ref[i])).toBeLessThan(1e-6);
  });

  it("invalid model reports invalid and keeps the previous shape", () => {
    const m = single();
    const s = new SolveSession();
    s.setModel(m);
    settle(s);
    const bad: Model = { ...m, pillars: m.pillars.map((p) => (p.id === "P2" ? { ...p, x: 0 } : p)) };
    let message = "";
    try { validate(bad); discretise(bad); } catch (e) { message = (e as ModelError).message; }
    s.setModel(bad);
    const f = s.tick(50);
    expect(f.state).toBe("invalid");
    expect(f.error).toBe(message);
    expect(f.shape).not.toBeNull();
  });

  it("junctions list crossings", () => {
    const s = new SolveSession();
    s.setModel(fixture("crossing").model);
    const f = settle(s);
    expect(f.shape!.junctions.length).toBeGreaterThan(0);
    expect(f.shape!.junctions[0].pairs.length).toBeGreaterThan(0);
  });
});

describe("link cap", () => {
  const dense = (): Model => {
    const m = single();
    m.settings.link_length = 0.0001; // about 57500 links
    return m;
  };
  it("a fresh session reports invalid and never allocates the network", () => {
    const m = dense();
    expect(estimateLinks(m)).toBeGreaterThan(MAX_LINKS);
    const s = new SolveSession();
    s.setModel(m);
    const f = s.tick(50);
    expect(f).toMatchObject({ state: "invalid", shape: null });
    expect(f.error).toMatch(/^Model too dense: about \d+ links \(limit 20000\)\. Increase the link length\.$/);
    const inner = s as unknown as { net: unknown; relaxer: unknown };
    expect(inner.net).toBeNull();
    expect(inner.relaxer).toBeNull();
  });
  it("keeps the previous shape when a later model is too dense", () => {
    const s = new SolveSession();
    s.setModel(single());
    const good = settle(s);
    expect(good.state).toBe("converged");
    s.setModel(dense());
    const f = s.tick(50);
    expect(f.state).toBe("invalid");
    expect(f.shape).not.toBeNull();
  });
  it("the estimate matches the real link count", () => {
    for (const n of ["single", "crossing", "three_way", "anchored_rib"]) {
      const m = fixture(n).model as Model;
      expect(estimateLinks(m)).toBe(discretise(m).links.length / 2);
    }
  });
});
