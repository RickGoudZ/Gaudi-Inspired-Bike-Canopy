// Live solve session: owns the network and relaxer, DOM-free so it runs in Node tests and in the worker.
import { discretise, linkCount } from "./discretise";
import type { Network } from "./discretise";
import { ModelError, chainOrder, validate } from "./model";
import { Relaxer, inverted, remapPositions } from "./relax";
import type { Status } from "./relax";
import { runChecks } from "./checks";
import type { Checks } from "./checks";
import type { Model, Shape } from "./types";

export type SessionState = "idle" | "settling" | "verifying" | "converged" | "taut" | "not_converged" | "invalid";

export interface Frame {
  state: SessionState;
  shape: Shape | null;
  status: Status | null;
  checks: Checks | null;
  error?: string;
  /** True while the shape comes from the coarse draft network of a drag. */
  draft?: boolean;
}

export type PillarPositions = Record<string, { x: number; y: number; z: number }>;

const CHUNK = 20; // iterations between clock checks
export const MAX_LINKS = 20000;

type V3 = [number, number, number];

/** Link count discretise() would produce, from straight anchor-to-anchor spans (no allocation). Call after validate(). */
export function estimateLinks(m: Model): number {
  const L = m.settings.link_length;
  const pillars = new Map<string, V3>(m.pillars.map((p) => [p.id, [p.x, p.y, p.z]]));
  const ends = new Map<string, [V3, V3]>();
  let total = 0;
  const at = (a: Model["chains"][number]["start"]): V3 => {
    if ("pillar" in a) return pillars.get(a.pillar)!;
    const [p, q] = ends.get(a.chain)!;
    return [p[0] + (q[0] - p[0]) * a.at, p[1] + (q[1] - p[1]) * a.at, p[2] + (q[2] - p[2]) * a.at];
  };
  for (const c of chainOrder(m)) {
    const a = at(c.start), b = at(c.end);
    ends.set(c.id, [a, b]);
    total += linkCount(c.slack_ratio, Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), L);
  }
  return total;
}

function checkDensity(m: Model): void {
  const n = estimateLinks(m);
  if (!(n <= MAX_LINKS)) {
    throw new ModelError(`Model too dense: about ${Number.isFinite(n) ? n : "infinite"} links (limit ${MAX_LINKS}). Increase the link length.`);
  }
}

export class SolveSession {
  private model: Model | null = null;
  private net: Network | null = null;
  private relaxer: Relaxer | null = null;
  private cold: Relaxer | null = null;
  private coldNet: Network | null = null;
  private state: SessionState = "idle";
  private error: string | undefined;
  private checks: Checks | null = null;
  private shape: Shape | null = null;
  private draftNet: Network | null = null;
  private draftRelaxer: Relaxer | null = null;

  /** Link length (m) of the coarse network solved while dragging; null solves the real model. */
  draftLinkLength: number | null = 0.5;

  setModel(m: Model): void {
    this.draftNet = null;
    this.draftRelaxer = null;
    this.cold = null;
    this.coldNet = null;
    try {
      validate(m);
      if (m.chains.length === 0) {
        this.model = m;
        this.net = null;
        this.relaxer = null;
        this.shape = null;
        this.checks = null;
        this.error = undefined;
        this.state = "idle";
        return;
      }
      checkDensity(m);
      const net = discretise(m);
      let X: Float64Array | undefined;
      let tension: Float64Array | undefined;
      if (this.net && this.relaxer) {
        X = remapPositions(net, this.net, this.relaxer.X);
        if (this.relaxer.tension.length === net.links.length / 2) tension = this.relaxer.tension;
      }
      this.relaxer = new Relaxer(net, m.settings, X, tension);
      this.net = net;
      this.model = m;
      this.checks = null;
      this.error = undefined;
      this.state = "settling";
    } catch (e) {
      if (!(e instanceof ModelError)) throw e;
      this.error = e.message;
      this.state = "invalid";
    }
  }

  /** Freeze the network: later drags only move pillar nodes. */
  beginDrag(): void {
    this.cancelVerify();
    this.draftNet = null;
    this.draftRelaxer = null;
    const L = this.draftLinkLength;
    if (L === null || !this.model || !this.net || !this.relaxer || L <= this.model.settings.link_length) return;
    // Same slack, about half the links: the live preview settles much faster.
    const dm: Model = { ...this.model, settings: { ...this.model.settings, link_length: L } };
    try {
      checkDensity(dm);
      const net = discretise(dm);
      this.draftRelaxer = new Relaxer(net, dm.settings, remapPositions(net, this.net, this.relaxer.X));
      this.draftNet = net;
      this.state = "settling";
    } catch (e) {
      if (!(e instanceof ModelError)) throw e;
      this.error = e.message;
      this.state = "invalid";
    }
  }

  dragPillars(pos: PillarPositions): void {
    if (!this.model || !this.net || !this.relaxer) return;
    this.cancelVerify();
    const draft = this.draftNet !== null && this.draftRelaxer !== null;
    const net = draft ? this.draftNet! : this.net;
    const X0 = net.X0.slice();
    for (const chain of this.model.chains) {
      const ids = net.chainNodes[chain.id];
      for (const [end, node] of [[chain.start, ids[0]], [chain.end, ids[ids.length - 1]]] as const) {
        if (!("pillar" in end)) continue;
        const p = pos[end.pillar];
        if (!p) continue;
        X0[3 * node] = p.x;
        X0[3 * node + 1] = p.y;
        X0[3 * node + 2] = -p.z;
      }
    }
    // net.X0 doubles as the fixed positions the cold solve starts from.
    if (draft) this.draftNet = { ...net, X0 };
    else this.net = { ...net, X0 };
    this.model = {
      ...this.model,
      pillars: this.model.pillars.map((p) => (pos[p.id] ? { ...p, ...pos[p.id] } : p)),
    };
    (draft ? this.draftRelaxer! : this.relaxer).moveFixed(X0);
    this.checks = null;
    this.state = "settling";
  }

  endDrag(m: Model): void {
    // Warm-start the real network from the draft shape.
    if (this.draftNet && this.draftRelaxer) {
      this.net = this.draftNet;
      this.relaxer = this.draftRelaxer;
    }
    this.setModel(m);
  }

  tick(budgetMs: number): Frame {
    const end = performance.now() + budgetMs;
    if (this.draftRelaxer && this.draftNet) {
      const d = this.draftRelaxer;
      while (!d.status.done && performance.now() < end) d.step(CHUNK);
      return this.frame();
    }
    while (this.relaxer && this.net && this.model && (this.state === "settling" || this.state === "verifying")) {
      if (this.state === "settling") {
        this.relaxer.step(CHUNK);
        if (this.relaxer.status.done) {
          // Warm results are not trusted: verify with a cold solve of the same network.
          this.coldNet = { ...this.net, X0: this.net.X0.slice() };
          this.cold = new Relaxer(this.coldNet, this.model.settings);
          this.state = "verifying";
        }
      } else if (this.cold) {
        this.cold.step(CHUNK);
        if (this.cold.status.done) this.finish();
      }
      if (performance.now() >= end) break;
    }
    return this.frame();
  }

  private cancelVerify(): void {
    this.cold = null;
    this.coldNet = null;
    if (this.state === "verifying" || this.state === "converged" || this.state === "taut" || this.state === "not_converged") {
      this.state = "settling";
    }
  }

  private finish(): void {
    const cold = this.cold!;
    const s = cold.status;
    this.relaxer = cold;
    this.net = this.coldNet!;
    this.cold = null;
    this.coldNet = null;
    this.state = s.outOfIterations ? "not_converged" : s.taut.length > 0 ? "taut" : s.converged ? "converged" : "not_converged";
    this.checks = runChecks(this.model!, this.net, cold);
  }

  private frame(): Frame {
    const draft = this.draftRelaxer !== null && this.draftNet !== null;
    const relaxer = draft ? this.draftRelaxer : this.relaxer;
    const net = draft ? this.draftNet : this.net;
    if (relaxer && net && this.model && this.state !== "idle") this.shape = this.buildShape(net, relaxer);
    const f: Frame = {
      state: this.state,
      shape: this.shape,
      status: relaxer && this.state !== "idle" ? { ...relaxer.status, taut: [...relaxer.status.taut] } : null,
      checks: this.checks,
    };
    if (draft) f.draft = true;
    if (this.error !== undefined && this.state === "invalid") f.error = this.error;
    return f;
  }

  private buildShape(net: Network, r: Relaxer): Shape {
    const groups = new Map<number, [string, string][]>();
    for (const e of net.report) {
      if (e.kind !== "junction" || e.blocked !== undefined) continue;
      const chains = e.chains as [string, string];
      const nodes = e.nodes as [number, number];
      const node = net.chainNodes[chains[0]][nodes[0]];
      const list = groups.get(node) ?? [];
      list.push([chains[0], chains[1]]);
      groups.set(node, list);
    }
    return {
      X: inverted(r.X),
      links: net.links,
      chainNodes: net.chainNodes,
      tension: r.tension.slice(),
      taut: [...r.status.taut],
      junctions: [...groups].map(([node, pairs]) => ({ node, pairs })),
    };
  }
}
