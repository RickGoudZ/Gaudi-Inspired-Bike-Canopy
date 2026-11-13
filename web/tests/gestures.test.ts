import { describe, expect, it } from "vitest";
import { Gestures, endForAt, type GestureEvent, type SolverLike, type ViewLike } from "../src/editor/gestures";
import { Store } from "../src/editor/store";
import type { Hit } from "../src/view/scene";

// Screen px = metres * 10 in the fake plan view.
function rig(setup?: (s: Store) => void) {
  const store = new Store();
  store.apply({ type: "addPillar", x: 0, y: 0, z: 3 });
  store.apply({ type: "addPillar", x: 5, y: 0, z: 3 });
  store.apply({ type: "addChain", start: { pillar: "P1" }, end: { pillar: "P2" } });
  setup?.(store);
  const calls: string[] = [];
  let hitFn: (x: number, y: number) => Hit | null = () => null;
  const view: ViewLike = {
    pick: (x, y) => hitFn(x, y),
    groundPoint: (x, y) => ({ x: x / 10, y: y / 10 }),
    setOrbitEnabled: (on) => void calls.push(`orbit:${on}`),
    setRubberBand: (f) => void calls.push(f ? "band" : "band:off"),
  };
  const solver: SolverLike = {
    beginDrag: () => void calls.push("begin"),
    drag: (p) => void calls.push(`drag:${JSON.stringify(p)}`),
    endDrag: () => void calls.push("end"),
  };
  const g = new Gestures(view, store, solver);
  const ev = (type: string, x = 0, y = 0, extra: Partial<GestureEvent> = {}): void =>
    g.handle({ type, clientX: x, clientY: y, button: 0, timeStamp: 0, ...extra });
  return { store, g, calls, ev, setHit: (f: typeof hitFn) => (hitFn = f) };
}

/** Undoes everything; returns how many undo steps there were. */
const undoCount = (s: Store): number => {
  let n = 0;
  for (let i = 0; i < 500; i++) {
    const m = s.model;
    s.undo();
    if (s.model === m) break;
    n++;
  }
  return n;
};

describe("pillar drag", () => {
  it("moves in x,y grid-snapped, keeps chain length on release, one undo step", () => {
    const r = rig((s) => s.apply({ type: "setSlack", chain: "C1", slack: 1.5 }));
    const base = r.store.model.chains[0].slack_ratio;
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointermove", 62, 3); // 6.2, 0.3 -> 6.0, 0.5
    expect(r.store.model.pillars[1]).toMatchObject({ x: 6, y: 0.5, z: 3 });
    r.ev("pointerup", 62, 3);
    expect(r.calls.slice(0, 2)).toEqual(["orbit:false", "begin"]);
    expect(r.calls.some((c) => c.startsWith("drag:"))).toBe(true);
    expect(r.calls.slice(-2)).toEqual(["end", "orbit:true"]);
    const c = r.store.model.chains[0];
    expect(c.slack_ratio).toBeLessThan(base); // span grew, link count kept
    expect(c.slack_ratio).toBeGreaterThanOrEqual(1);
    expect(r.store.model.pillars[0].x).toBe(0);
    expect(r.store.error).toBeNull();
    expect(r.store.selection).toEqual(["P2"]);
    expect(undoCount(r.store)).toBe(5); // 2 pillars + chain + slack + the whole drag
  });

  it("refused release returns pillar to start and shows the banner", () => {
    const r = rig();
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointermove", 200, 0); // 20 m: way beyond the chain
    expect(r.store.model.pillars[1].x).toBe(20);
    r.ev("pointerup", 200, 0);
    expect(r.store.model.pillars[1]).toMatchObject({ x: 5, y: 0, z: 3 });
    expect(r.store.error).toBe("Chain C1 is too short to reach; drag back or add slack first");
    expect(r.calls.slice(-2)).toEqual(["end", "orbit:true"]);
    expect(undoCount(r.store)).toBe(3); // nothing from the failed drag
  });

  it("a 1 px wobble neither moves the pillar nor starts a solver drag", () => {
    const r = rig();
    const before = r.store.model;
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointermove", 51, 0);
    r.ev("pointermove", 50, 1, { shiftKey: true });
    expect(r.store.model).toBe(before);
    expect(r.calls).not.toContain("begin");
    r.ev("pointerup", 51, 0);
    expect(r.store.model.pillars[1]).toMatchObject({ x: 5, y: 0, z: 3 });
    expect(r.calls.some((c) => c === "begin" || c.startsWith("drag:"))).toBe(false);
  });

  it("a 10 px move keeps the grab offset; snap applies to the pillar, not the cursor", () => {
    const r = rig();
    r.setHit((x) => (x >= 48 && x <= 52 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 52, 0); // grabbed 0.2 m right of the centre (pillar at 5.0)
    r.ev("pointermove", 62, 0); // cursor 6.2, pillar 6.0
    expect(r.store.model.pillars[1].x).toBe(6);
    r.ev("pointermove", 64, 0); // cursor 6.4 -> pillar 6.2 -> 6.0 (snapping the raw cursor would give 6.5)
    expect(r.store.model.pillars[1].x).toBe(6);
    expect(r.calls).toContain("begin");
    r.ev("pointerup", 64, 0);
  });

  it("shift drag changes z only, 1 px = 0.02 m, clamped at 0", () => {
    const r = rig();
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 100);
    r.ev("pointermove", 90, 50, { shiftKey: true });
    expect(r.store.model.pillars[1]).toMatchObject({ x: 5, y: 0, z: 4 });
    r.ev("pointermove", 90, 400, { shiftKey: true });
    expect(r.store.model.pillars[1].z).toBe(0);
    r.ev("pointerup", 90, 400);
  });
});

describe("drawing chains", () => {
  it("ctrl-drag pillar to pillar adds a chain", () => {
    const r = rig((s) => s.apply({ type: "addPillar", x: 0, y: 5, z: 3 }));
    r.setHit((x) => (x === 0 ? { kind: "pillar", id: "P1" } : x === 99 ? { kind: "pillar", id: "P3" } : null));
    r.ev("pointerdown", 0, 0, { ctrlKey: true });
    r.ev("pointermove", 30, 30);
    expect(r.calls).toContain("band");
    r.ev("pointerup", 99, 0);
    expect(r.store.model.chains).toHaveLength(2);
    expect(r.store.model.chains[1]).toMatchObject({ start: { pillar: "P1" }, end: { pillar: "P3" } });
    expect(r.store.model.pillars[0]).toMatchObject({ x: 0, y: 0 });
    expect(r.calls).toContain("band:off");
  });

  it("ctrl-drag onto a chain anchors on it; empty space cancels", () => {
    const r = rig((s) => s.apply({ type: "addPillar", x: 2, y: 5, z: 3 }));
    r.setHit((x) => (x === 99 ? { kind: "pillar", id: "P3" } : x === 25 ? { kind: "chain", id: "C1", at: 0.5 } : null));
    r.ev("pointerdown", 99, 0, { ctrlKey: true });
    r.ev("pointerup", 25, 0);
    expect(r.store.model.chains[1].end).toEqual({ chain: "C1", at: 0.5 });
    r.ev("pointerdown", 99, 0, { ctrlKey: true });
    r.ev("pointerup", 77, 77);
    expect(r.store.model.chains).toHaveLength(2);
  });
});

describe("chain end re-anchor", () => {
  it("ctrl-drag from a chain end anchored on a chain re-anchors", () => {
    const r = rig((s) => {
      s.apply({ type: "addPillar", x: 2, y: 5, z: 3 });
      s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C1", at: 0.5 } });
    });
    r.setHit((x) => (x === 1 ? { kind: "chain", id: "C2", at: 1 } : x === 40 ? { kind: "chain", id: "C1", at: 0.8 } : null));
    r.ev("pointerdown", 1, 0, { ctrlKey: true });
    r.ev("pointerup", 40, 0);
    expect(r.store.model.chains[1].end).toEqual({ chain: "C1", at: 0.8 });
  });

  it("plain drag on a chain does nothing", () => {
    const r = rig();
    r.setHit((x) => (x === 1 ? { kind: "chain", id: "C1", at: 1 } : null));
    const before = r.store.model;
    r.ev("pointerdown", 1, 0);
    r.ev("pointermove", 40, 0);
    r.ev("pointerup", 40, 0);
    expect(r.store.model).toBe(before);
    expect(r.store.selection).toEqual(["C1"]);
  });
});

describe("crown, weights, wheel", () => {
  it("crown drag sets slack live in one undo step, min 1, no solver drag", () => {
    const r = rig();
    r.setHit((x) => (x === 25 ? { kind: "crown", chain: "C1" } : null));
    const s0 = r.store.model.chains[0].slack_ratio;
    r.ev("pointerdown", 25, 100);
    r.ev("pointermove", 25, 50);
    expect(r.store.model.chains[0].slack_ratio).toBeCloseTo(s0 + 0.1, 9);
    r.ev("pointermove", 25, 900);
    expect(r.store.model.chains[0].slack_ratio).toBe(1);
    r.ev("pointerup", 25, 900);
    expect(r.calls).not.toContain("begin");
    expect(undoCount(r.store)).toBe(4);
  });

  it("toolbar weight drag adds a weight on the chain", () => {
    const r = rig();
    r.setHit((x) => (x === 25 ? { kind: "chain", id: "C1", at: 0.5 } : null));
    r.g.startWeightDrag();
    r.ev("pointerup", 25, 0);
    expect(r.store.model.point_weights).toMatchObject([{ chain: "C1", at: 0.5 }]);
    r.ev("pointerup", 25, 0);
    expect(r.store.model.point_weights).toHaveLength(1);
  });

  it("drag weight moves it", () => {
    const r = rig((s) => s.apply({ type: "addWeight", chain: "C1", at: 0.5 }));
    r.setHit((x) => (x === 25 ? { kind: "weight", id: "W1" } : x === 40 ? { kind: "chain", id: "C1", at: 0.75 } : null));
    r.ev("pointerdown", 25, 0);
    r.ev("pointermove", 40, 0);
    r.ev("pointerup", 40, 0);
    expect(r.store.model.point_weights[0].at).toBe(0.75);
  });

  it("wheel over chain: slack +-0.005 per undo step; weight magnitude +-1 min 1; else not handled", () => {
    const r = rig((s) => s.apply({ type: "addWeight", chain: "C1", at: 0.5, magnitude: 1 }));
    let prevented = 0;
    const wheel = (x: number, deltaY: number) => r.ev("wheel", x, 0, { deltaY, preventDefault: () => void prevented++ });
    r.setHit((x) => (x === 25 ? { kind: "chain", id: "C1", at: 0.5 } : x === 30 ? { kind: "weight", id: "W1" } : null));
    const s0 = r.store.model.chains[0].slack_ratio;
    wheel(25, -100);
    wheel(25, -100);
    expect(r.store.model.chains[0].slack_ratio).toBeCloseTo(s0 + 0.01, 9);
    wheel(25, 100);
    expect(r.store.model.chains[0].slack_ratio).toBeCloseTo(s0 + 0.005, 9);
    wheel(30, -100);
    expect(r.store.model.point_weights[0].magnitude).toBe(2);
    wheel(30, 100);
    wheel(30, 100); // already 1: clamped, still handled
    expect(r.store.model.point_weights[0].magnitude).toBe(1);
    expect(prevented).toBe(6);
    wheel(99, 100);
    expect(prevented).toBe(6);
    expect(undoCount(r.store)).toBe(3 + 1 + 3 + 2); // 3 setup + weight + 3 slack + 2 magnitude
  });
});

describe("clicks, selection, keys", () => {
  it("click empty ground adds a snapped pillar; a pan or slow press does not", () => {
    const r = rig();
    r.ev("pointerdown", 123, 77, { timeStamp: 0 });
    r.ev("pointerup", 124, 77, { timeStamp: 100 });
    expect(r.store.model.pillars[2]).toMatchObject({ x: 12.5, y: 7.5, z: 0 });
    r.ev("pointerdown", 10, 10, { timeStamp: 0 });
    r.ev("pointerup", 30, 10, { timeStamp: 50 });
    r.ev("pointerdown", 10, 10, { timeStamp: 0 });
    r.ev("pointerup", 10, 10, { timeStamp: 500 });
    expect(r.store.model.pillars).toHaveLength(3);
  });

  it("G toggles snap; 3d empty click does nothing", () => {
    const r = rig();
    r.ev("keydown", 0, 0, { key: "g" });
    expect(r.g.snap).toBe(false);
    r.ev("pointerdown", 123, 77);
    r.ev("pointerup", 123, 77);
    expect(r.store.model.pillars[2]).toMatchObject({ x: 12.3, y: 7.7 });
    const store = new Store();
    const g = new Gestures(
      { pick: () => null, groundPoint: () => ({ x: 1, y: 1 }), setOrbitEnabled() {}, viewNameAt: () => "3d" },
      store, { beginDrag() {}, drag() {}, endDrag() {} },
    );
    g.handle({ type: "pointerdown", button: 0, clientX: 1, clientY: 1 });
    g.handle({ type: "pointerup", button: 0, clientX: 1, clientY: 1 });
    expect(store.model.pillars).toHaveLength(0);
  });

  it("clicking a junction toggles its opt-out", () => {
    const r = rig((s) => {
      s.apply({ type: "addPillar", x: 2, y: 5, z: 3 });
      s.apply({ type: "addChain", start: { pillar: "P3" }, end: { pillar: "P2" } });
    });
    r.setHit(() => ({ kind: "junction", pairs: [["C1", "C2"]] }));
    r.ev("pointerdown", 5, 5);
    r.ev("pointerup", 5, 5);
    expect(r.store.model.junction_optouts).toHaveLength(1);
  });

  it("Delete removes the selection; undo/redo keys; inputs are ignored", () => {
    const r = rig();
    r.setHit((x) => (x === 0 ? { kind: "pillar", id: "P1" } : null));
    r.ev("pointerdown", 0, 0);
    r.ev("pointerup", 0, 0);
    expect(r.store.selection).toEqual(["P1"]);
    r.ev("keydown", 0, 0, { key: "Delete", target: { tagName: "INPUT" } });
    expect(r.store.model.pillars).toHaveLength(2);
    r.ev("keydown", 0, 0, { key: "Delete" });
    expect(r.store.model.pillars.map((p) => p.id)).toEqual(["P2"]);
    expect(r.store.model.chains).toHaveLength(0);
    r.ev("keydown", 0, 0, { key: "z", ctrlKey: true });
    expect(r.store.model.pillars).toHaveLength(2);
    r.ev("keydown", 0, 0, { key: "Z", ctrlKey: true, shiftKey: true });
    expect(r.store.model.pillars).toHaveLength(1);
    r.ev("keydown", 0, 0, { key: "z", ctrlKey: true });
    r.ev("keydown", 0, 0, { key: "y", ctrlKey: true });
    expect(r.store.model.pillars).toHaveLength(1);
  });
});

describe("store additions", () => {
  it("setError and select notify without undo entries", () => {
    const s = new Store();
    s.apply({ type: "addPillar", x: 0, y: 0 });
    let n = 0;
    s.subscribe(() => n++);
    s.setError("boom");
    expect(s.error).toBe("boom");
    s.select(["P1", "nope"]);
    expect(s.selection).toEqual(["P1"]);
    expect(n).toBe(2);
    s.undo();
    expect(s.model.pillars).toHaveLength(0);
  });
});

describe("review fixes", () => {
  it("a stale gesture never hijacks a new press (ids not P1/P2, history holds old ids)", () => {
    const r = rig();
    r.setHit((x) => (x === 0 ? { kind: "pillar", id: "P1" } : null));
    r.ev("pointerdown", 0, 0, { ctrlKey: true }); // pointerup is lost
    r.store.newModel();
    r.store.apply({ type: "addPillar", x: 2, y: 20, z: 3 });
    r.store.apply({ type: "addPillar", x: 12, y: 20, z: 3 });
    expect(r.store.model.pillars.map((p) => p.id)).toEqual(["P3", "P4"]);
    r.setHit((x) => (x === 20 ? { kind: "pillar", id: "P3" } : x === 120 ? { kind: "pillar", id: "P4" } : null));
    r.ev("pointerdown", 20, 200, { ctrlKey: true });
    r.ev("pointermove", 60, 200);
    r.ev("pointerup", 120, 200);
    expect(r.store.error).toBeNull();
    expect(r.store.model.chains).toMatchObject([{ start: { pillar: "P3" }, end: { pillar: "P4" } }]);
  });

  it("metaKey also draws a chain", () => {
    const r = rig((s) => s.apply({ type: "addPillar", x: 0, y: 5, z: 3 }));
    r.setHit((x) => (x === 0 ? { kind: "pillar", id: "P1" } : x === 99 ? { kind: "pillar", id: "P3" } : null));
    r.ev("pointerdown", 0, 0, { metaKey: true });
    r.ev("pointerup", 99, 0);
    expect(r.store.model.chains).toHaveLength(2);
  });

  it("cancel reverts a pillar drag and restores everything", () => {
    const r = rig();
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointermove", 80, 0);
    r.g.handle({ type: "pointercancel" });
    expect(r.store.model.pillars[1]).toMatchObject({ x: 5, y: 0, z: 3 });
    expect(r.calls.slice(-2)).toEqual(["end", "orbit:true"]);
    expect(r.g.pillarDragging).toBe(false);
    expect(r.g.active).toBe(false);
    expect(undoCount(r.store)).toBe(3);
  });

  it("cancel ends chain drawing, crown, weight, chain-end and armed weight drags", () => {
    const r = rig((s) => {
      s.apply({ type: "addWeight", chain: "C1", at: 0.5 });
    });
    r.setHit((x) => (x === 0 ? { kind: "pillar", id: "P1" } : x === 25 ? { kind: "crown", chain: "C1" } : x === 30 ? { kind: "weight", id: "W1" } : null));
    r.ev("pointerdown", 0, 0, { ctrlKey: true });
    r.ev("pointermove", 10, 10);
    r.g.handle({ type: "lostpointercapture" });
    expect(r.calls.slice(-2)).toEqual(["band:off", "orbit:true"]);
    r.ev("pointerdown", 25, 100);
    r.ev("pointermove", 25, 50);
    r.g.cancel();
    expect(r.g.active).toBe(false);
    r.ev("pointerdown", 30, 0);
    r.g.cancel();
    expect(r.g.active).toBe(false);
    r.g.startWeightDrag();
    r.g.cancel();
    r.setHit((x) => (x === 25 ? { kind: "chain", id: "C1", at: 0.5 } : null));
    r.ev("pointerup", 25, 0); // no longer armed
    expect(r.store.model.point_weights).toHaveLength(1);
    expect(r.calls.at(-1)).toBe("orbit:true");
  });

  it("end tolerance helper", () => {
    expect(endForAt(0)).toBe("start");
    expect(endForAt(0.05)).toBe("start");
    expect(endForAt(0.06)).toBeNull();
    expect(endForAt(0.94)).toBeNull();
    expect(endForAt(0.95)).toBe("end");
    expect(endForAt(1)).toBe("end");
  });

  function hung() {
    return rig((s) => {
      s.apply({ type: "addPillar", x: 2, y: 5, z: 3 });
      s.apply({ type: "addChain", start: { pillar: "P3" }, end: { chain: "C1", at: 0.5 } });
    });
  }

  it("re-anchor starts from near-end picks and from the junction marker", () => {
    const r = hung();
    r.setHit((x) => (x === 1 ? { kind: "chain", id: "C2", at: 0.97 } : x === 40 ? { kind: "chain", id: "C1", at: 0.8 } : null));
    r.ev("pointerdown", 1, 0, { ctrlKey: true });
    r.ev("pointerup", 40, 0);
    expect(r.store.model.chains[1].end).toEqual({ chain: "C1", at: 0.8 });
    const j = hung();
    j.setHit((x) => (x === 2 ? { kind: "junction", pairs: [["C2", "C1"]] } : x === 40 ? { kind: "chain", id: "C1", at: 0.3 } : null));
    j.ev("pointerdown", 2, 0, { ctrlKey: true });
    j.ev("pointerup", 40, 0);
    expect(j.store.model.chains[1].end).toEqual({ chain: "C1", at: 0.3 });
    expect(j.store.model.junction_optouts).toHaveLength(0);
  });

  it("re-anchor onto itself or the other end's chain is refused with a message", () => {
    const r = hung();
    r.setHit((x) => (x === 1 ? { kind: "chain", id: "C2", at: 1 } : x === 40 ? { kind: "chain", id: "C2", at: 0.5 } : null));
    r.ev("pointerdown", 1, 0, { ctrlKey: true });
    r.ev("pointerup", 40, 0);
    expect(r.store.error).toBe("Chain C2 cannot hang on itself");
    const q = rig((s) => {
      s.apply({ type: "addChain", start: { pillar: "P1" }, end: { chain: "C1", at: 0.5 } });
    });
    q.setHit((x) => (x === 1 ? { kind: "chain", id: "C2", at: 1 } : x === 40 ? { kind: "chain", id: "C1", at: 0.2 } : null));
    q.ev("pointerdown", 1, 0, { ctrlKey: true });
    q.ev("pointerup", 40, 0);
    expect(q.store.model.chains[1].end).toEqual({ chain: "C1", at: 0.2 }); // start is a pillar: fine
  });

  it("keys are ignored mid-gesture", () => {
    const r = rig();
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointermove", 60, 0);
    r.ev("keydown", 0, 0, { key: "Delete" });
    r.ev("keydown", 0, 0, { key: "z", ctrlKey: true });
    expect(r.store.model.pillars).toHaveLength(2);
    expect(r.store.model.pillars[1].x).toBe(6);
    r.g.cancel();
  });

  it("a plain click on a pillar does not touch the solver", () => {
    const r = rig();
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointerup", 50, 0);
    expect(r.calls).toEqual(["orbit:false", "orbit:true"]);
    expect(r.store.selection).toEqual(["P2"]);
  });

  it("refuses to move a pillar onto another pillar", () => {
    const r = rig();
    r.setHit((x) => (x === 50 ? { kind: "pillar", id: "P2" } : null));
    r.ev("pointerdown", 50, 0);
    r.ev("pointermove", 0, 0);
    expect(r.store.model.pillars[1].x).toBe(5);
    expect(r.store.error).toBe("Two pillars cannot share a spot");
    r.g.cancel();
  });
});
