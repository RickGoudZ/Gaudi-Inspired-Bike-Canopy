// Pointer, wheel and key gestures. No DOM and no three.js: events are plain objects, so Node can test it.
import type { SolverClient } from "../solverClient";
import type { Model } from "../solver/types";
import type { View } from "../view/scene";
import { keepLengthOnRelease } from "./commands";
import type { Store } from "./store";

export type ViewLike = Pick<View, "pick" | "groundPoint" | "setOrbitEnabled"> & {
  viewNameAt?(x: number, y: number): "plan" | "3d" | null;
  setRubberBand?(from: [number, number, number] | null, to?: [number, number, number]): void;
};
export type SolverLike = Pick<SolverClient, "beginDrag" | "drag" | "endDrag">;

export interface GestureEvent {
  type: string;
  clientX?: number;
  clientY?: number;
  button?: number;
  shiftKey?: boolean;
  ctrlKey?: boolean;
  metaKey?: boolean;
  key?: string;
  deltaY?: number;
  timeStamp?: number;
  target?: unknown;
  preventDefault?: () => void;
}

type State =
  | { kind: "idle" }
  | { kind: "draggingPillar"; id: string; startModel: Model; startX: number; startY: number; startZ: number; downX: number; downY: number; grabDX: number; grabDY: number; begun: boolean }
  | { kind: "drawingChain"; from: string }
  | { kind: "draggingChainEnd"; chain: string; end: "start" | "end" }
  | { kind: "draggingCrown"; chain: string; downY: number; startSlack: number }
  | { kind: "draggingWeight"; id: string; chain: string }
  | { kind: "panning" };

const CLICK_PX = 4;
const CLICK_MS = 300;
const GRID = 0.5;
const Z_PER_PX = 0.02;
const SLACK_PER_PX = 0.002;
const WHEEL_SLACK = 0.005;
const END_TOL = 0.05;

/** Which end of a chain a pick position `at` (0..1) refers to, within tolerance. */
export function endForAt(at: number): "start" | "end" | null {
  if (at <= END_TOL) return "start";
  if (at >= 1 - END_TOL) return "end";
  return null;
}

export class Gestures {
  private snapOn = true;
  private snapListeners = new Set<(on: boolean) => void>();
  get snap(): boolean {
    return this.snapOn;
  }
  set snap(v: boolean) {
    if (v === this.snapOn) return;
    this.snapOn = v;
    for (const cb of [...this.snapListeners]) cb(v);
  }
  onSnapChange(cb: (on: boolean) => void): () => void {
    this.snapListeners.add(cb);
    return () => void this.snapListeners.delete(cb);
  }
  state: State = { kind: "idle" };
  private down: { x: number; y: number; t: number; plan: boolean; junction: [string, string][] | null } | null = null;
  private weightArmed = false;
  get active(): boolean {
    return this.state.kind !== "idle";
  }
  /** True from pillar pointerdown until the release is settled; main.ts skips setModel meanwhile (the drag session owns the solver). */
  pillarDragging = false;

  constructor(private view: ViewLike, private store: Store, private solver: SolverLike) {}

  /** The toolbar calls this on pointerdown of its weight button; the next pointerup over a chain drops a weight. */
  startWeightDrag(): void {
    this.weightArmed = true;
    this.view.setOrbitEnabled(false);
  }

  handle(e: GestureEvent): void {
    switch (e.type) {
      case "pointerdown": return this.onDown(e);
      case "pointermove": return this.onMove(e);
      case "pointerup": return this.onUp(e);
      case "pointercancel":
      case "lostpointercapture": return this.cancel();
      case "wheel": return this.onWheel(e);
      case "keydown": return this.onKey(e);
    }
  }

  private snapV(v: number): number {
    return this.snap ? Math.round(v / GRID) * GRID : v;
  }

  private get model(): Model {
    return this.store.model;
  }

  private onDown(e: GestureEvent): void {
    if ((e.button ?? 0) !== 0 || this.weightArmed) return;
    this.cancel(); // a stale gesture (lost pointerup) must never swallow a new press
    const ctrl = !!(e.ctrlKey || e.metaKey);
    const x = e.clientX ?? 0, y = e.clientY ?? 0;
    const hit = this.view.pick(x, y);
    this.down = {
      x, y, t: e.timeStamp ?? Date.now(),
      plan: (this.view.viewNameAt?.(x, y) ?? "plan") === "plan",
      junction: hit?.kind === "junction" ? hit.pairs : null,
    };
    if (!hit) {
      this.store.select([]);
      return;
    }
    if (hit.kind === "pillar") {
      this.store.select([hit.id]);
      if (ctrl) {
        this.state = { kind: "drawingChain", from: hit.id };
        this.view.setOrbitEnabled(false);
        return;
      }
      const p = this.model.pillars.find((q) => q.id === hit.id)!;
      const g0 = this.view.groundPoint(x, y);
      this.state = {
        kind: "draggingPillar", id: p.id, startModel: this.model, startX: p.x, startY: p.y, startZ: p.z,
        downX: x, downY: y, grabDX: g0 ? p.x - g0.x : 0, grabDY: g0 ? p.y - g0.y : 0, begun: false,
      };
      this.store.beginGesture();
      this.view.setOrbitEnabled(false);
    } else if (hit.kind === "chain") {
      this.store.select([hit.id]);
      const end = endForAt(hit.at);
      if (ctrl && end) {
        const c = this.model.chains.find((q) => q.id === hit.id);
        if (c && "chain" in c[end]) {
          this.state = { kind: "draggingChainEnd", chain: c.id, end };
          this.view.setOrbitEnabled(false);
        }
      }
    } else if (hit.kind === "junction" && ctrl) {
      for (const [a, b] of hit.pairs) {
        for (const [id, other] of [[a, b], [b, a]]) {
          const c = this.model.chains.find((q) => q.id === id);
          if (!c) continue;
          for (const end of ["end", "start"] as const) {
            const anc = c[end];
            if ("chain" in anc && anc.chain === other) {
              this.state = { kind: "draggingChainEnd", chain: id, end };
              this.down = null;
              this.view.setOrbitEnabled(false);
              return;
            }
          }
        }
      }
    } else if (hit.kind === "crown") {
      this.store.select([hit.chain]);
      const c = this.model.chains.find((q) => q.id === hit.chain);
      if (!c) return;
      this.state = { kind: "draggingCrown", chain: c.id, downY: y, startSlack: c.slack_ratio };
      this.store.beginGesture();
      this.view.setOrbitEnabled(false);
    } else if (hit.kind === "weight") {
      this.store.select([hit.id]);
      const w = this.model.point_weights.find((q) => q.id === hit.id);
      if (!w) return;
      this.state = { kind: "draggingWeight", id: w.id, chain: w.chain };
      this.store.beginGesture();
      this.view.setOrbitEnabled(false);
    }
  }

  private onMove(e: GestureEvent): void {
    const x = e.clientX ?? 0, y = e.clientY ?? 0;
    const s = this.state;
    switch (s.kind) {
      case "draggingPillar": {
        const cur = this.model.pillars.find((p) => p.id === s.id)!;
        if (!s.begun) {
          if (Math.hypot(x - s.downX, y - s.downY) <= CLICK_PX) return; // a wobble while clicking is not a drag
          s.begun = true;
          this.pillarDragging = true;
          this.solver.beginDrag();
        }
        let nx: number, ny: number, nz: number;
        if (e.shiftKey) {
          nx = cur.x;
          ny = cur.y;
          nz = Math.max(0, s.startZ + (s.downY - y) * Z_PER_PX);
        } else {
          const g = this.view.groundPoint(x, y);
          if (!g) return;
          nx = this.snapV(g.x + s.grabDX); // the pillar keeps its offset from where it was grabbed
          ny = this.snapV(g.y + s.grabDY);
          nz = cur.z;
        }
        if (this.model.pillars.some((p) => p.id !== s.id && p.x === nx && p.y === ny && p.z === nz)) {
          this.store.setError("Two pillars cannot share a spot");
          return;
        }
        if (this.store.apply({ type: "movePillar", id: s.id, x: nx, y: ny, z: nz })) {
          this.solver.drag({ [s.id]: { x: nx, y: ny, z: nz } });
        }
        return;
      }
      case "drawingChain": {
        const p = this.model.pillars.find((q) => q.id === s.from);
        const g = this.view.groundPoint(x, y);
        if (p && g) this.view.setRubberBand?.([p.x, p.y, p.z], [g.x, g.y, 0]);
        return;
      }
      case "draggingCrown": {
        const slack = Math.max(1, s.startSlack + (s.downY - y) * SLACK_PER_PX);
        this.store.apply({ type: "setSlack", chain: s.chain, slack });
        return;
      }
      case "draggingWeight": {
        const hit = this.view.pick(x, y);
        if (hit?.kind === "chain" && hit.id === s.chain) this.store.apply({ type: "moveWeight", id: s.id, at: hit.at });
        return;
      }
    }
  }

  private onUp(e: GestureEvent): void {
    const x = e.clientX ?? 0, y = e.clientY ?? 0;
    const s = this.state;
    this.state = { kind: "idle" };
    const down = this.down;
    this.down = null;

    if (this.weightArmed) {
      this.weightArmed = false;
      const hit = this.view.pick(x, y);
      if (hit?.kind === "chain") this.store.apply({ type: "addWeight", chain: hit.id, at: hit.at });
      this.view.setOrbitEnabled(true);
      return;
    }

    switch (s.kind) {
      case "draggingPillar":
        this.releasePillar(s);
        return;
      case "drawingChain": {
        this.view.setRubberBand?.(null);
        const hit = this.view.pick(x, y);
        if (hit?.kind === "pillar" && hit.id !== s.from) {
          this.store.apply({ type: "addChain", start: { pillar: s.from }, end: { pillar: hit.id } });
        } else if (hit?.kind === "chain") {
          this.store.apply({ type: "addChain", start: { pillar: s.from }, end: { chain: hit.id, at: hit.at } });
        }
        this.view.setOrbitEnabled(true);
        return;
      }
      case "draggingChainEnd": {
        const hit = this.view.pick(x, y);
        const own = this.model.chains.find((q) => q.id === s.chain);
        const otherAnchor = own ? own[s.end === "start" ? "end" : "start"] : null;
        if (hit?.kind === "chain" && hit.id === s.chain) {
          this.store.setError(`Chain ${s.chain} cannot hang on itself`);
        } else if (hit?.kind === "chain" && otherAnchor && "chain" in otherAnchor && otherAnchor.chain === hit.id) {
          this.store.setError(`Chain ${s.chain} already hangs on ${hit.id} at its other end`);
        } else if (hit?.kind === "pillar") {
          this.store.apply({ type: "setAnchor", chain: s.chain, end: s.end, anchor: { pillar: hit.id } });
        } else if (hit?.kind === "chain" && hit.id !== s.chain) {
          this.store.apply({ type: "setAnchor", chain: s.chain, end: s.end, anchor: { chain: hit.id, at: hit.at } });
        }
        this.view.setOrbitEnabled(true);
        return;
      }
      case "draggingCrown":
      case "draggingWeight":
        this.store.endGesture();
        this.view.setOrbitEnabled(true);
        return;
    }

    // A click: pointerdown and pointerup close together in space and time.
    if (!down) return;
    const near = Math.hypot(x - down.x, y - down.y) <= CLICK_PX && (e.timeStamp ?? Date.now()) - down.t <= CLICK_MS;
    if (!near) return;
    if (down.junction) {
      this.store.apply({ type: "toggleOptout", pairs: down.junction });
    } else if (down.plan && !this.view.pick(x, y)) {
      const g = this.view.groundPoint(x, y);
      if (g) this.store.apply({ type: "addPillar", x: this.snapV(g.x), y: this.snapV(g.y) });
    }
  }

  private releasePillar(s: Extract<State, { kind: "draggingPillar" }>): void {
    const startModel = s.startModel;
    if (!s.begun) {
      this.store.endGesture();
      this.view.setOrbitEnabled(true);
      return;
    }
    let failure: string | null = null;
    try {
      const fixed = keepLengthOnRelease(startModel, this.model);
      for (const c of fixed.chains) {
        const cur = this.model.chains.find((q) => q.id === c.id);
        if (!cur || cur.slack_ratio === c.slack_ratio) continue;
        if (!this.store.apply({ type: "setSlack", chain: c.id, slack: c.slack_ratio })) {
          failure = c.slack_ratio < 1
            ? `Chain ${c.id} is too short to reach; drag back or add slack first`
            : (this.store.error ?? `Chain ${c.id} cannot be adjusted`);
          break;
        }
      }
    } catch (err) {
      failure = err instanceof Error ? err.message : String(err);
    }
    if (failure !== null) {
      this.store.apply({ type: "movePillar", id: s.id, x: s.startX, y: s.startY, z: s.startZ });
      for (const c of startModel.chains) {
        const cur = this.model.chains.find((q) => q.id === c.id);
        if (cur && cur.slack_ratio !== c.slack_ratio) this.store.apply({ type: "setSlack", chain: c.id, slack: c.slack_ratio });
      }
      this.store.setError(failure);
    }
    this.store.endGesture();
    this.pillarDragging = false;
    this.solver.endDrag(this.model);
    this.view.setOrbitEnabled(true);
  }

  private onWheel(e: GestureEvent): void {
    if (this.state.kind !== "idle") return;
    const hit = this.view.pick(e.clientX ?? 0, e.clientY ?? 0);
    if (!hit) return;
    const dir = (e.deltaY ?? 0) < 0 ? 1 : -1;
    if (hit.kind === "chain" || hit.kind === "crown") {
      const id = hit.kind === "chain" ? hit.id : hit.chain;
      const c = this.model.chains.find((q) => q.id === id);
      if (!c) return;
      e.preventDefault?.();
      const slack = Math.max(1, Math.round((c.slack_ratio + dir * WHEEL_SLACK) * 1e6) / 1e6);
      if (slack !== c.slack_ratio) this.store.apply({ type: "setSlack", chain: id, slack });
    } else if (hit.kind === "weight") {
      const w = this.model.point_weights.find((q) => q.id === hit.id);
      if (!w) return;
      e.preventDefault?.();
      const magnitude = Math.max(1, w.magnitude + dir);
      if (magnitude !== w.magnitude) this.store.apply({ type: "setWeight", id: w.id, magnitude });
    }
  }

  /** End whatever gesture is running, like a release (pillar drags revert to the start). */
  cancel(): void {
    const s = this.state;
    this.state = { kind: "idle" };
    this.down = null;
    const armed = this.weightArmed;
    this.weightArmed = false;
    switch (s.kind) {
      case "draggingPillar":
        this.store.apply({ type: "movePillar", id: s.id, x: s.startX, y: s.startY, z: s.startZ });
        this.store.endGesture();
        if (s.begun) {
          this.pillarDragging = false;
          this.solver.endDrag(this.model);
        }
        this.view.setOrbitEnabled(true);
        return;
      case "drawingChain":
        this.view.setRubberBand?.(null);
        this.view.setOrbitEnabled(true);
        return;
      case "draggingChainEnd":
        this.view.setOrbitEnabled(true);
        return;
      case "draggingCrown":
      case "draggingWeight":
        this.store.endGesture();
        this.view.setOrbitEnabled(true);
        return;
    }
    if (armed) this.view.setOrbitEnabled(true);
  }

  private onKey(e: GestureEvent): void {
    if (this.state.kind !== "idle") return;
    const tag = (e.target as { tagName?: string } | null | undefined)?.tagName?.toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    const key = e.key ?? "";
    const mod = e.ctrlKey || e.metaKey;
    const lower = key.toLowerCase();
    if (mod && lower === "z") {
      e.preventDefault?.();
      if (e.shiftKey) this.store.redo(); else this.store.undo();
    } else if (mod && lower === "y") {
      e.preventDefault?.();
      this.store.redo();
    } else if (!mod && (key === "Delete" || key === "Backspace")) {
      if (this.store.selection.length === 0) return;
      e.preventDefault?.();
      this.store.apply({ type: "delete", ids: [...this.store.selection] });
    } else if (!mod && lower === "g") {
      this.snap = !this.snap;
    }
  }
}
