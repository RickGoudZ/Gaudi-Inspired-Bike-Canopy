// model -> Network: real-chain nodes and links (DESIGN 4.3). Port of solver/discretise.py.
// Inputs stay z-up; X0 is the hanging frame (pillar z flipped).
import { ModelError, chainOrder } from "./model";
import type { Anchor, Model } from "./types";

export interface ReportEntry {
  kind: "chain" | "weight" | "anchor" | "junction" | "warning";
  message: string;
  [k: string]: unknown;
}

export interface Network {
  X0: Float64Array; // N*3, hanging frame
  fixed: Uint8Array; // N, pillar nodes
  load: Float64Array; // N, in link weights
  links: Int32Array; // M*2
  rest: Float64Array; // M, all equal to link_length
  nodeOwner: [string, number][][];
  linkOwner: string[];
  chainNodes: Record<string, Int32Array>;
  report: ReportEntry[];
}

type V3 = [number, number, number];

/** floor(x + .5), not round(): Python's round() goes to even and would not match. */
export function snap(at: number, n: number): number {
  return Math.floor(at * n + 0.5);
}

/** Python uses snap(slack * span / L, 1) here, i.e. floor(x + .5), not round(). */
export function linkCount(slack: number, span: number, linkLength: number): number {
  return Math.max(1, snap((slack * span) / linkLength, 1));
}

const norm = (v: V3): number => Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);

/** Union-find over raw chain nodes, refusing merges the structure cannot have. */
class Nodes {
  parent: number[] = [];
  pos: V3[] = [];
  pillar: (V3 | null)[] = [];
  members: Map<string, number>[] = [];

  add(pos: V3, chain: string, index: number): number {
    this.parent.push(this.parent.length);
    this.pos.push([pos[0], pos[1], pos[2]]);
    this.pillar.push(null);
    this.members.push(new Map([[chain, index]]));
    return this.parent.length - 1;
  }

  find(i: number): number {
    while (this.parent[i] !== i) {
      this.parent[i] = this.parent[this.parent[i]];
      i = this.parent[i];
    }
    return i;
  }

  /** Why roots a and b cannot merge, or null. */
  blocked(a: number, b: number): string | null {
    if (this.pillar[a] !== null && this.pillar[b] !== null) return "it would join two different pillars";
    for (const [chain, index] of this.members[a]) {
      const other = this.members[b].get(chain);
      if (other !== undefined && other !== index) {
        return `it would join two nodes of chain '${chain}' and shorten it`;
      }
    }
    return null;
  }

  merge(a: number, b: number, position?: V3): void {
    this.parent[b] = a;
    for (const [k, v] of this.members[b]) this.members[a].set(k, v);
    if (this.pillar[a] === null) this.pillar[a] = this.pillar[b];
    if (position !== undefined) this.pos[a] = position;
    const p = this.pillar[a];
    if (p !== null) this.pos[a] = [p[0], p[1], p[2]]; // a pillar never moves
  }
}

/** Fractions (t, u) where two straight lines cross in plan, or null. */
function planCrossing(a0: V3, a1: V3, b0: V3, b1: V3): [number, number] | null {
  const ax = a1[0] - a0[0], ay = a1[1] - a0[1];
  const bx = b1[0] - b0[0], by = b1[1] - b0[1];
  const denominator = ax * by - ay * bx;
  if (Math.abs(denominator) < 1e-12) return null;
  const dx = b0[0] - a0[0], dy = b0[1] - a0[1];
  const t = (dx * by - dy * bx) / denominator;
  const u = (dx * ay - dy * ax) / denominator;
  return t >= 0 && t <= 1 && u >= 0 && u <= 1 ? [t, u] : null;
}

export function discretise(m: Model): Network {
  const L = m.settings.link_length;
  const pillars = new Map<string, V3>(m.pillars.map((p) => [p.id, [p.x, p.y, -p.z]]));
  const report: ReportEntry[] = [];
  const warn = (message: string): void => {
    report.push({ kind: "warning", message });
  };

  const nodes = new Nodes();
  const raw = new Map<string, number[]>();
  const ends = new Map<string, [V3, V3]>();
  const counts = new Map<string, number>();
  const pillarNodes = new Map<string, number>();

  const anchorPosition = (anchor: Anchor): V3 => {
    if ("pillar" in anchor) return pillars.get(anchor.pillar)!;
    const host = raw.get(anchor.chain)!;
    const node = snap(anchor.at, counts.get(anchor.chain)!);
    const p = nodes.pos[nodes.find(host[node])];
    return [p[0], p[1], p[2]];
  };

  for (const chain of chainOrder(m)) {
    const cid = chain.id;
    const a = anchorPosition(chain.start);
    const b = anchorPosition(chain.end);
    const d: V3 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    const span = norm(d);
    if (span < 1e-9) throw new ModelError(`Chain '${cid}' has coinciding anchors after snapping to nodes`);
    const n = linkCount(chain.slack_ratio, span, L);
    counts.set(cid, n);
    ends.set(cid, [a, b]);
    const ids: number[] = [];
    for (let k = 0; k <= n; k++) {
      ids.push(nodes.add([a[0] + (d[0] * k) / n, a[1] + (d[1] * k) / n, a[2] + (d[2] * k) / n], cid, k));
    }
    raw.set(cid, ids);
    report.push({
      kind: "chain", message: "", chain: cid, links: n,
      requested_slack: chain.slack_ratio, actual_slack: (n * L) / span,
    });

    for (const end of ["start", "end"] as const) {
      const node = end === "start" ? ids[0] : ids[ids.length - 1];
      const anchor = chain[end];
      if ("pillar" in anchor) {
        const pid = anchor.pillar;
        if (!pillarNodes.has(pid)) {
          pillarNodes.set(pid, node);
          nodes.pillar[node] = pillars.get(pid)!;
        } else {
          nodes.merge(nodes.find(pillarNodes.get(pid)!), nodes.find(node));
        }
      } else {
        const hostCount = counts.get(anchor.chain)!;
        const index = snap(anchor.at, hostCount);
        const host = nodes.find(raw.get(anchor.chain)![index]);
        nodes.merge(host, nodes.find(node));
        report.push({
          kind: "anchor", message: "", chain: cid, end, host: anchor.chain, node: index, at: index / hostCount,
        });
      }
    }
  }

  // Junctions, in model order so the result does not depend on anything else.
  const pairKey = (x: string, y: string): string => [x, y].sort().join("\u0000");
  const optouts = new Set(m.junction_optouts.map((o) => pairKey(o.chains[0], o.chains[1])));
  const junctionRoots = new Set<number>();
  for (let x = 0; x < m.chains.length; x++) {
    for (let y = x + 1; y < m.chains.length; y++) {
      const id1 = m.chains[x].id, id2 = m.chains[y].id;
      const [a0, a1] = ends.get(id1)!;
      const [b0, b1] = ends.get(id2)!;
      const hit = planCrossing(a0, a1, b0, b1);
      if (hit === null) continue;
      const i = snap(hit[0], counts.get(id1)!);
      const j = snap(hit[1], counts.get(id2)!);
      const a = nodes.find(raw.get(id1)![i]);
      const b = nodes.find(raw.get(id2)![j]);
      if (a === b) continue; // they already meet here: a shared pillar or an anchor
      const entry: ReportEntry = {
        kind: "junction", message: "", chains: [id1, id2], nodes: [i, j], opted_out: false, merged: false,
      };
      report.push(entry);
      if (optouts.has(pairKey(id1, id2))) {
        entry.opted_out = true;
        continue;
      }
      const reason = nodes.blocked(a, b);
      if (reason) {
        warn(`Crossing of ${id1} and ${id2} was not merged: ${reason}`);
        entry.blocked = reason;
        continue;
      }
      if (junctionRoots.has(a) || junctionRoots.has(b)) {
        warn(`Crossing of ${id1} and ${id2} merged into an existing junction`);
        entry.merged = true;
      }
      if (nodes.pillar[a] !== null || nodes.pillar[b] !== null) {
        warn(`Crossing of ${id1} and ${id2} snapped onto a pillar, so the chain is held there`);
      }
      const pa = nodes.pos[a], pb = nodes.pos[b];
      nodes.merge(a, b, [(pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2]);
      junctionRoots.delete(b);
      junctionRoots.add(a);
    }
  }

  // Compact the union-find into final arrays.
  const indexOf = new Map<number, number>();
  for (const ids of raw.values()) {
    for (const r of ids) {
      const root = nodes.find(r);
      if (!indexOf.has(root)) indexOf.set(root, indexOf.size);
    }
  }
  const N = indexOf.size;
  const X0 = new Float64Array(N * 3);
  const fixed = new Uint8Array(N);
  const load = new Float64Array(N);
  const nodeOwner: [string, number][][] = Array.from({ length: N }, () => []);
  for (const [root, i] of indexOf) {
    X0.set(nodes.pos[root], i * 3);
    fixed[i] = nodes.pillar[root] !== null ? 1 : 0;
  }

  const chainNodes: Record<string, Int32Array> = {};
  const links: number[] = [];
  const linkOwner: string[] = [];
  for (const c of m.chains) {
    const ids = Int32Array.from(raw.get(c.id)!, (r) => indexOf.get(nodes.find(r))!);
    chainNodes[c.id] = ids;
    ids.forEach((i, k) => nodeOwner[i].push([c.id, k]));
    for (let k = 0; k + 1 < ids.length; k++) {
      links.push(ids[k], ids[k + 1]);
      linkOwner.push(c.id);
      load[ids[k]] += 0.5;
      load[ids[k + 1]] += 0.5;
    }
  }

  for (const w of m.point_weights) {
    const count = counts.get(w.chain)!;
    const k = snap(w.at, count);
    const i = chainNodes[w.chain][k];
    report.push({ kind: "weight", message: "", id: w.id, chain: w.chain, node: k, at: k / count });
    if (fixed[i]) warn(`Weight ${w.id} snapped onto a pillar and has no effect`);
    else load[i] += w.magnitude;
  }

  return {
    X0, fixed, load, links: Int32Array.from(links), rest: new Float64Array(links.length / 2).fill(L),
    nodeOwner, linkOwner, chainNodes, report,
  };
}
