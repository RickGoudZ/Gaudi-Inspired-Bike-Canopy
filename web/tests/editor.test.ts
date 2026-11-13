import { describe, expect, it } from "vitest";
import { Store } from "../src/editor/store";
import { keepLengthOnRelease } from "../src/editor/commands";
import { autosave, restore } from "../src/editor/persist";
import { linkCount } from "../src/solver/discretise";
import { dumps, newModel } from "../src/solver/model";

function twoPillars(): Store {
  const s = new Store();
  s.apply({ type: "addPillar", x: 0, y: 0 });
  s.apply({ type: "addPillar", x: 5, y: 0 });
  return s;
}

function mem(initial: Record<string, string> = {}) {
  const data = { ...initial };
  return { data, getItem: (k: string) => data[k] ?? null, setItem: (k: string, v: string) => void (data[k] = v) };
}

describe("ids", () => {
  it("addPillar ids are P1, P2 and reuse no deleted id while undo can restore it", () => {
    const s = twoPillars();
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P1", "P2"]);
    s.apply({ type: "delete", ids: ["P2"] });
    s.apply({ type: "addPillar", x: 9, y: 9 });
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P1", "P3"]);
    s.undo();
    s.undo();
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P1", "P2"]);
  });
});

describe("gesture", () => {
  it("one gesture is one undo step", () => {
    const s = twoPillars();
    s.beginGesture();
    for (let i = 1; i <= 10; i++) s.apply({ type: "movePillar", id: "P1", x: i, y: i, z: 0 });
    s.endGesture();
    expect(s.model.pillars[0].x).toBe(10);
    s.undo();
    expect(s.model.pillars[0]).toMatchObject({ x: 0, y: 0 });
  });

  it("a gesture that changes nothing pushes no undo entry", () => {
    const s = twoPillars();
    s.beginGesture();
    s.endGesture();
    s.undo();
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P1"]);
  });

  it("a refused apply during a gesture keeps the last valid model", () => {
    const s = twoPillars();
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    s.beginGesture();
    s.apply({ type: "movePillar", id: "P2", x: 3, y: 0, z: 0 });
    expect(s.apply({ type: "movePillar", id: "P2", x: 0, y: 0, z: 0 })).toBe(false);
    expect(s.model.pillars[1].x).toBe(3);
    s.endGesture();
    s.undo();
    expect(s.model.pillars[1].x).toBe(5);
  });
});

describe("undo, redo and gestures", () => {
  it("undo during an open gesture closes it as its own step", () => {
    const s = twoPillars();
    s.beginGesture();
    s.apply({ type: "movePillar", id: "P1", x: 1, y: 1, z: 0 });
    s.apply({ type: "movePillar", id: "P1", x: 2, y: 2, z: 0 });
    s.undo();
    expect(s.model.pillars[0]).toMatchObject({ x: 0, y: 0 });
    s.endGesture(); // stale endGesture must not push anything
    s.undo();
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P1"]);
    s.redo();
    expect(s.model.pillars).toHaveLength(2);
    expect(s.model.pillars[0]).toMatchObject({ x: 0, y: 0 });
    s.redo(); // the closed gesture is its own redoable step
    expect(s.model.pillars[0]).toMatchObject({ x: 2, y: 2 });
  });

  it("redo is cleared by a new change", () => {
    const s = twoPillars();
    s.undo();
    s.apply({ type: "addPillar", x: 7, y: 7 });
    s.redo();
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P1", "P3"]);
  });

  it("committed models are frozen", () => {
    const s = twoPillars();
    expect(() => {
      s.model.pillars[0].x = 99;
    }).toThrow();
    expect(s.model.pillars[0].x).toBe(0);
    s.undo();
    expect(() => s.redo()).not.toThrow();
  });

  it("command anchors are copied on the way in", () => {
    const s = twoPillars();
    const anchor = { pillar: "P1" };
    s.apply({ type: "addChain", start: anchor, end: { pillar: "P2" } });
    s.apply({ type: "addChain", start: anchor, end: { pillar: "P2" } });
    anchor.pillar = "P2";
    expect(s.model.chains.map((c) => c.start)).toEqual([{ pillar: "P1" }, { pillar: "P1" }]);
  });
});

describe("keepLengthOnRelease", () => {
  it("keeps link count", () => {
    const s = twoPillars();
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    const before = structuredClone(s.model);
    const n = linkCount(before.chains[0].slack_ratio, 5, 0.25);
    const after = structuredClone(before);
    after.pillars[1].x = 6;
    const kept = keepLengthOnRelease(before, after);
    expect(linkCount(kept.chains[0].slack_ratio, 6, 0.25)).toBe(n);
  });

  it("holds over many random spans, including anchored chains", () => {
    const L = 0.25;
    for (let i = 0; i < 300; i++) {
      const s = twoPillars();
      s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" }, slack: 1.1 });
      const before = structuredClone(s.model);
      const n = linkCount(1.1, 5, L);
      const after = structuredClone(before);
      const span = 0.5 + Math.random() * (n * L - 0.5);
      after.pillars[1].x = span;
      const kept = keepLengthOnRelease(before, after);
      expect(linkCount(kept.chains[0].slack_ratio, span, L)).toBe(n);
    }
    // anchored chain: host span changes, so the child's span does too
    const s = twoPillars();
    s.apply({ type: "addPillar", x: 2.5, y: 4 });
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C1", at: 0.5 } });
    const before = structuredClone(s.model);
    const n2 = linkCount(before.chains[1].slack_ratio, 4, L);
    const after = structuredClone(before);
    after.pillars[1].x = 4;
    after.pillars[2].x = 2;
    const kept = keepLengthOnRelease(before, after);
    expect(linkCount(kept.chains[1].slack_ratio, 4, L)).toBe(n2);
  });

  it("throws when a span becomes zero", () => {
    const s = twoPillars();
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    const after = structuredClone(s.model);
    after.pillars[1].x = 0;
    expect(() => keepLengthOnRelease(s.model, after)).toThrow("Chain 'C1' has coinciding anchors");
  });
});

describe("refusal", () => {
  it("release that makes anchors coincide is rejected", () => {
    const s = twoPillars();
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    const snapshot = JSON.stringify(s.model);
    expect(s.apply({ type: "movePillar", id: "P2", x: 0, y: 0, z: 0 })).toBe(false);
    expect(JSON.stringify(s.model)).toBe(snapshot);
    expect(s.error).toMatch(/coinciding anchors/);
    expect(s.apply({ type: "movePillar", id: "P2", x: 4, y: 0, z: 0 })).toBe(true);
    expect(s.error).toBeNull();
  });
});

describe("delete", () => {
  function chained(): Store {
    const s = twoPillars();
    s.apply({ type: "addPillar", x: 2.5, y: 4 });
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C1", at: 0.5 } });
    s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C2", at: 0.5 } });
    s.apply({ type: "addWeight", chain: "C1", at: 0.3 });
    s.apply({ type: "addWeight", chain: "C3", at: 0.5 });
    s.apply({ type: "toggleOptout", pairs: [["C1", "C2"]] });
    return s;
  }

  it("delete chain cascades to anchored chains and weights, one undo restores all", () => {
    const s = chained();
    const before = JSON.stringify(s.model);
    s.selection = ["C1", "C3", "W1"];
    s.apply({ type: "delete", ids: ["C1"] });
    expect(s.model.chains).toEqual([]);
    expect(s.model.point_weights).toEqual([]);
    expect(s.model.junction_optouts).toEqual([]);
    expect(s.selection).toEqual([]);
    s.undo();
    expect(JSON.stringify(s.model)).toBe(before);
  });

  it("two-level cascade removes the whole hanging tree, one undo restores it", () => {
    const s = twoPillars();
    s.apply({ type: "addPillar", x: 2.5, y: 4 });
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C1", at: 0.5 } });
    s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C2", at: 0.5 } });
    s.apply({ type: "addWeight", chain: "C3", at: 0.5 });
    const before = JSON.stringify(s.model);
    s.apply({ type: "delete", ids: ["C1"] });
    expect(s.model.chains).toEqual([]);
    expect(s.model.point_weights).toEqual([]);
    s.undo();
    expect(JSON.stringify(s.model)).toBe(before);
  });

  it("delete pillar deletes its chains, undo restores", () => {
    const s = chained();
    const before = JSON.stringify(s.model);
    s.apply({ type: "delete", ids: ["P1"] });
    expect(s.model.pillars.map((p) => p.id)).toEqual(["P2", "P3"]);
    expect(s.model.chains).toEqual([]);
    s.undo();
    expect(JSON.stringify(s.model)).toBe(before);
  });

  it("toggleOptout toggles a junction on and off", () => {
    const s = chained();
    s.apply({ type: "toggleOptout", pairs: [["C2", "C1"]] });
    expect(s.model.junction_optouts).toEqual([]);
  });
});

describe("open / save / new", () => {
  it("open rejects bad file and keeps model", () => {
    const s = twoPillars();
    const snapshot = JSON.stringify(s.model);
    const good = JSON.parse(dumps(newModel()));
    for (const bad of ["not json", JSON.stringify({ ...good, format: "x" }), JSON.stringify({ ...good, version: 2 })]) {
      expect(s.open(bad)).toBe(false);
      expect(s.error).toBeTruthy();
      expect(JSON.stringify(s.model)).toBe(snapshot);
    }
  });

  it("save then open round trips", () => {
    const s = twoPillars();
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    const text = s.save();
    const t = new Store();
    t.apply({ type: "addPillar", x: 1, y: 1 });
    expect(t.open(text)).toBe(true);
    expect(t.error).toBeNull();
    expect(t.save()).toBe(text);
  });

  it("open is undoable and clears redo", () => {
    const text = twoPillars().save();
    const t = new Store();
    t.apply({ type: "addPillar", x: 1, y: 1 });
    t.apply({ type: "addPillar", x: 2, y: 2 });
    t.undo(); // leaves something on the redo stack
    const before = t.save();
    expect(t.open(text)).toBe(true);
    t.redo();
    expect(t.save()).toBe(text); // redo was cleared
    t.undo();
    expect(t.save()).toBe(before);
    t.redo();
    expect(t.save()).toBe(text);
  });

  it("newModel is undoable", () => {
    const s = twoPillars();
    s.newModel();
    expect(s.model.pillars).toEqual([]);
    s.undo();
    expect(s.model.pillars).toHaveLength(2);
  });

  it("notifies subscribers and unsubscribes", () => {
    const s = new Store();
    let calls = 0;
    const off = s.subscribe(() => calls++);
    s.apply({ type: "addPillar", x: 0, y: 0 });
    off();
    s.apply({ type: "addPillar", x: 1, y: 0 });
    expect(calls).toBe(1);
  });

  it("undo is capped at 200", () => {
    const s = new Store();
    for (let i = 0; i < 250; i++) s.apply({ type: "addPillar", x: i, y: 0 });
    for (let i = 0; i < 300; i++) s.undo();
    expect(s.model.pillars).toHaveLength(50);
  });
});

describe("persist", () => {
  it("round trips through storage", () => {
    const st = mem();
    const s = twoPillars();
    autosave(s.model, st);
    expect(restore(st)).toEqual(s.model);
  });

  it("corrupt autosave starts empty", () => {
    expect(restore(mem({ "gaudi-builder.model": "{" }))).toEqual(newModel());
    const throwing = {
      getItem: (): string | null => {
        throw new Error("denied");
      },
      setItem: (): void => {
        throw new Error("denied");
      },
    };
    expect(restore(throwing)).toEqual(newModel());
    expect(() => autosave(newModel(), throwing)).not.toThrow();
    expect(restore(mem())).toEqual(newModel());
  });
});

describe("refusal notifies", () => {
  it("a refused apply calls subscribers with error set", () => {
    const s = twoPillars();
    s.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
    let calls = 0;
    s.subscribe(() => calls++);
    expect(s.apply({ type: "movePillar", id: "P2", x: 0, y: 0, z: 0 })).toBe(false);
    expect(calls).toBe(1);
    expect(s.error).toBeTruthy();
  });
  it("a refused open calls subscribers with error set", () => {
    const s = new Store();
    let calls = 0;
    s.subscribe(() => calls++);
    expect(s.open("not json")).toBe(false);
    expect(calls).toBe(1);
    expect(s.error).toBeTruthy();
  });
});
