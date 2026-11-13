// Live solve session: owns the network and relaxer, DOM-free so it runs in Node tests and in the worker.
import { discretise } from "./discretise";
import type { Network } from "./discretise";
import { ModelError, validate } from "./model";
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
}

export type PillarPositions = Record<string, { x: number; y: number; z: number }>;

const CHUNK = 20; // iterations between clock checks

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

  setModel(m: Model): void {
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
  }

  dragPillars(pos: PillarPositions): void {
    if (!this.model || !this.net || !this.relaxer) return;
    this.cancelVerify();
    const net = this.net;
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
    this.net = { ...net, X0 };
    this.model = {
      ...this.model,
      pillars: this.model.pillars.map((p) => (pos[p.id] ? { ...p, ...pos[p.id] } : p)),
    };
    this.relaxer.moveFixed(X0);
    this.checks = null;
    this.state = "settling";
  }

  endDrag(m: Model): void {
    this.setModel(m);
  }

  tick(budgetMs: number): Frame {
    const end = performance.now() + budgetMs;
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
    if (this.relaxer && this.net && this.model && this.state !== "idle") this.shape = this.buildShape();
    const f: Frame = {
      state: this.state,
      shape: this.shape,
      status: this.relaxer && this.state !== "idle" ? { ...this.relaxer.status, taut: [...this.relaxer.status.taut] } : null,
      checks: this.checks,
    };
    if (this.error !== undefined && this.state === "invalid") f.error = this.error;
    return f;
  }

  private buildShape(): Shape {
    const net = this.net!;
    const r = this.relaxer!;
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
