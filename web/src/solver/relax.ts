// Dynamic relaxation with kinetic damping (DESIGN 5.2, ADR 0004). Port of solver/relax.py.
import type { Network } from "./discretise";
import type { Settings } from "./types";

export const CHECK_EVERY = 50;
// Link tension is stored tension + k * stretch (see relax.py).
export const SOFT_STRAIN = 0.03;
export const FIRST_INNER_RESIDUAL = 1e-2;

/** Tension / carried load of a uniform chain whose slack is only 4 * strain_tolerance. */
export function tensionLimit(strainTolerance: number): number {
  return 1.0 / (8.0 * Math.sqrt((3.0 * 4.0 * strainTolerance) / 8.0));
}

export function inverted(X: Float64Array): Float64Array {
  const out = new Float64Array(X.length);
  for (let i = 0; i < X.length; i += 3) {
    out[i] = X[i];
    out[i + 1] = X[i + 1];
    out[i + 2] = X[i + 2] * -1;
  }
  return out;
}

export interface Status {
  iterations: number;
  residual: number;
  residualLinkWeights: number;
  maxStrain: number;
  converged: boolean;
  done: boolean;
  outOfIterations: boolean;
  taut: string[];
}

function newStatus(): Status {
  return {
    iterations: 0,
    residual: Infinity,
    residualLinkWeights: Infinity,
    maxStrain: Infinity,
    converged: false,
    done: false,
    outOfIterations: false,
    taut: [],
  };
}

/** Group nodes that move together; pillars do not transmit anything between links. */
function components(net: Network): { nodeComp: Int32Array; linkComp: Int32Array; nComp: number } {
  const N = net.X0.length / 3;
  const M = net.links.length / 2;
  const parent = new Int32Array(N);
  for (let i = 0; i < N; i++) parent[i] = i;
  const find = (i: number): number => {
    while (parent[i] !== i) {
      parent[i] = parent[parent[i]];
      i = parent[i];
    }
    return i;
  };
  for (let l = 0; l < M; l++) {
    const a = net.links[2 * l];
    const b = net.links[2 * l + 1];
    if (!net.fixed[a] && !net.fixed[b]) parent[find(a)] = find(b);
  }
  const roots = new Int32Array(N);
  for (let i = 0; i < N; i++) roots[i] = find(i);
  // A link belongs to its free end; a pillar-to-pillar link is its own group.
  const linkRoot = new Int32Array(M);
  for (let l = 0; l < M; l++) {
    const a = net.links[2 * l];
    const b = net.links[2 * l + 1];
    linkRoot[l] = net.fixed[a] ? roots[b] : roots[a];
  }
  // np.unique(return_inverse), then searchsorted for the free nodes
  const labels = Array.from(new Set(linkRoot)).sort((p, q) => p - q);
  const index = new Map<number, number>();
  labels.forEach((v, i) => index.set(v, i));
  const linkComp = new Int32Array(M);
  for (let l = 0; l < M; l++) linkComp[l] = index.get(linkRoot[l])!;
  const nodeComp = new Int32Array(N).fill(-1);
  for (let i = 0; i < N; i++) {
    if (net.fixed[i]) continue;
    let lo = 0;
    let hi = labels.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (labels[mid] < roots[i]) lo = mid + 1;
      else hi = mid;
    }
    nodeComp[i] = lo;
  }
  return { nodeComp, linkComp, nComp: labels.length };
}

export class Relaxer {
  X: Float64Array;
  tension: Float64Array;
  status: Status = newStatus();

  private net: Network;
  private V: Float64Array;
  private t = 0.0;
  private L: Float64Array;
  private tolStrain: number;
  private tolResidual: number;
  private maxIterations: number;
  private nodeComp: Int32Array;
  private linkComp: Int32Array;
  private carried: Float64Array;
  private limit: number;
  private chainNames: string[];
  private chainStart: Int32Array;
  private chainEnd: Int32Array;
  private chainLength: Float64Array;
  private linkChain: Int32Array;
  private k: Float64Array;
  private m: Float64Array; // per node
  private stored: Float64Array;
  private innerResidual = FIRST_INNER_RESIDUAL;

  constructor(net: Network, settings: Settings, X?: Float64Array, tension?: Float64Array) {
    this.net = net;
    const N = net.X0.length / 3;
    const M = net.links.length / 2;
    this.L = net.rest;
    this.tolStrain = settings.strain_tolerance;
    this.tolResidual = settings.residual_tolerance;
    this.maxIterations = Math.trunc(settings.max_iterations);
    this.X = X ? X.slice() : net.X0.slice();
    for (let i = 0; i < N; i++) {
      if (net.fixed[i]) for (let a = 0; a < 3; a++) this.X[3 * i + a] = net.X0[3 * i + a];
    }
    this.V = new Float64Array(N * 3);

    const { nodeComp, linkComp, nComp } = components(net);
    this.nodeComp = nodeComp;
    this.linkComp = linkComp;
    const carried = new Float64Array(nComp);
    for (let i = 0; i < N; i++) if (nodeComp[i] >= 0) carried[nodeComp[i]] += net.load[i];
    for (let c = 0; c < nComp; c++) carried[c] = Math.max(carried[c], 1.0);
    this.carried = carried;
    this.limit = tensionLimit(this.tolStrain);
    this.chainNames = Object.keys(net.chainNodes);
    const chains = this.chainNames.map((c) => net.chainNodes[c]);
    this.chainStart = Int32Array.from(chains.map((ids) => ids[0]));
    this.chainEnd = Int32Array.from(chains.map((ids) => ids[ids.length - 1]));
    this.chainLength = Float64Array.from(chains.map((ids) => (ids.length - 1) * this.L[0]));
    this.linkChain = Int32Array.from(net.linkOwner.map((c) => this.chainNames.indexOf(c)));
    this.k = new Float64Array(M);
    for (let l = 0; l < M; l++) this.k[l] = carried[linkComp[l]] / (this.L[l] * SOFT_STRAIN);
    const m = new Float64Array(N);
    for (let l = 0; l < M; l++) m[net.links[2 * l]] += this.k[l];
    for (let l = 0; l < M; l++) m[net.links[2 * l + 1]] += this.k[l];
    // Fictitious masses with dt = 1: 2 * sum(k) keeps the momentum step stable.
    for (let i = 0; i < N; i++) m[i] = 2.0 * (m[i] > 0 ? m[i] : 1.0);
    this.m = m;
    this.stored = !tension || tension.length !== M ? new Float64Array(M) : tension.slice();
    this.tension = this.stored.slice();
  }

  /** Pillars moved, same topology: keep stored tension, restart the momentum, solve again. */
  moveFixed(X0: Float64Array): void {
    const N = this.net.X0.length / 3;
    for (let i = 0; i < N; i++) {
      if (this.net.fixed[i]) for (let a = 0; a < 3; a++) this.X[3 * i + a] = X0[3 * i + a];
    }
    this.V.fill(0);
    this.t = 0.0;
    // Each move gets a fresh iteration budget and no stale results.
    const st = this.status;
    st.iterations = 0;
    st.done = false;
    st.converged = false;
    st.outOfIterations = false;
    st.taut = [];
    st.residual = Infinity;
    st.residualLinkWeights = Infinity;
    st.maxStrain = Infinity;
    this.innerResidual = FIRST_INNER_RESIDUAL;
  }

  private forces(X: Float64Array): { R: Float64Array; tension: Float64Array; strain: Float64Array } {
    const net = this.net;
    const M = net.links.length / 2;
    const N = X.length / 3;
    const R = new Float64Array(X.length);
    const tension = new Float64Array(M);
    const strain = new Float64Array(M);
    for (let l = 0; l < M; l++) {
      const i = net.links[2 * l];
      const j = net.links[2 * l + 1];
      const dx = X[3 * j] - X[3 * i];
      const dy = X[3 * j + 1] - X[3 * i + 1];
      const dz = X[3 * j + 2] - X[3 * i + 2];
      const length = Math.sqrt(dx * dx + dy * dy + dz * dz);
      const stretch = length - this.L[l];
      const t = Math.max(0.0, this.stored[l] + this.k[l] * stretch);
      tension[l] = t;
      const s = t / (length > 0 ? length : 1.0);
      const fx = s * dx;
      const fy = s * dy;
      const fz = s * dz;
      R[3 * i] += fx;
      R[3 * i + 1] += fy;
      R[3 * i + 2] += fz;
      R[3 * j] -= fx;
      R[3 * j + 1] -= fy;
      R[3 * j + 2] -= fz;
      // A loaded link must match its length both ways: stored tension can also hold it too short.
      strain[l] = (t > 0 ? Math.abs(stretch) : 0.0) / this.L[l];
    }
    for (let i = 0; i < N; i++) {
      R[3 * i + 2] -= net.load[i];
      if (net.fixed[i]) {
        R[3 * i] = 0.0;
        R[3 * i + 1] = 0.0;
        R[3 * i + 2] = 0.0;
      }
    }
    return { R, tension, strain };
  }

  /** Run up to n iterations and return the status; call until status.done. */
  step(n: number): Status {
    const s = this.status;
    if (s.done) return s;
    const len = this.X.length;
    for (let it = 0; it < n; it++) {
      s.iterations += 1;
      this.t += 1.0;
      const beta = (this.t - 1.0) / (this.t + 2.0);
      const Y = new Float64Array(len);
      for (let q = 0; q < len; q++) Y[q] = this.X[q] + beta * this.V[q];
      const { R, tension, strain } = this.forces(Y);
      if (s.iterations % CHECK_EVERY === 0 && this.check(Y, R, tension, strain)) {
        this.X = Y;
        break;
      }
      const X = new Float64Array(len);
      for (let q = 0; q < len; q++) {
        X[q] = Y[q] + R[q] / this.m[(q / 3) | 0];
        this.V[q] = X[q] - this.X[q];
      }
      this.X = X;
      // Kinetic damping: power R.V turns negative just past the kinetic energy peak.
      let power = 0.0;
      for (let q = 0; q < len; q++) power += R[q] * this.V[q];
      if (power < 0.0) this.restart();
    }
    return s;
  }

  private restart(): void {
    this.V.fill(0);
    this.t = 0.0;
  }

  private check(Y: Float64Array, R: Float64Array, tension: Float64Array, strain: Float64Array): boolean {
    const s = this.status;
    const N = Y.length / 3;
    const M = tension.length;
    const nComp = this.carried.length;
    const peak = new Float64Array(nComp);
    for (let l = 0; l < M; l++) peak[this.linkComp[l]] = Math.max(peak[this.linkComp[l]], tension[l]);
    let maxNorm = -Infinity;
    let residual = -Infinity;
    let anyFree = false;
    for (let i = 0; i < N; i++) {
      const norm = Math.sqrt(R[3 * i] * R[3 * i] + R[3 * i + 1] * R[3 * i + 1] + R[3 * i + 2] * R[3 * i + 2]);
      if (norm > maxNorm) maxNorm = norm;
      const c = this.nodeComp[i];
      if (c >= 0) {
        anyFree = true;
        residual = Math.max(residual, norm / Math.max(peak[c], 1.0));
      }
    }
    s.residualLinkWeights = N > 0 ? maxNorm : 0.0;
    s.residual = anyFree ? residual : 0.0;
    let maxStrain = -Infinity;
    for (let l = 0; l < M; l++) if (strain[l] > maxStrain) maxStrain = strain[l];
    s.maxStrain = M > 0 ? maxStrain : 0.0;
    this.tension = tension;

    if (s.iterations >= this.maxIterations) return this.finish(Y, tension, true);
    if (s.residual >= this.innerResidual) return false;

    this.innerResidual = Math.max(this.tolResidual, this.innerResidual * 0.1);
    // Store tension where links are still off length. Taut chains keep theirs, so the
    // solve can finish and the rest of the net still reaches its true lengths.
    const taut = this.tautChains(Y, tension);
    const freeLink = new Uint8Array(M);
    for (let l = 0; l < M; l++) freeLink[l] = taut[this.linkChain[l]] ? 0 : 1;
    const compOff = new Uint8Array(nComp);
    for (let l = 0; l < M; l++) if (strain[l] > this.tolStrain && freeLink[l]) compOff[this.linkComp[l]] = 1;
    let any = false;
    for (let l = 0; l < M; l++) {
      if (compOff[this.linkComp[l]] && freeLink[l]) {
        this.stored[l] = tension[l];
        any = true;
      }
    }
    if (any) {
      this.restart();
      return false;
    }
    if (s.residual >= this.tolResidual) return false;
    s.converged = s.maxStrain <= this.tolStrain;
    return this.finish(Y, tension, false);
  }

  /** Per chain: no slack left between its solved anchors, or tension over the limit. */
  private tautChains(X: Float64Array, tension: Float64Array): boolean[] {
    const n = this.chainNames.length;
    const out: boolean[] = new Array(n).fill(false);
    for (let c = 0; c < n; c++) {
      const a = 3 * this.chainEnd[c];
      const b = 3 * this.chainStart[c];
      const dx = X[a] - X[b];
      const dy = X[a + 1] - X[b + 1];
      const dz = X[a + 2] - X[b + 2];
      const chord = Math.sqrt(dx * dx + dy * dy + dz * dz);
      if (this.chainLength[c] <= chord * (1.0 + 4.0 * this.tolStrain)) out[c] = true;
    }
    for (let l = 0; l < tension.length; l++) {
      if (tension[l] > this.limit * this.carried[this.linkComp[l]]) out[this.linkChain[l]] = true;
    }
    return out;
  }

  private finish(X: Float64Array, tension: Float64Array, outOfIterations: boolean): boolean {
    const s = this.status;
    s.done = true;
    s.outOfIterations = outOfIterations;
    const taut = this.tautChains(X, tension);
    s.taut = this.chainNames.filter((_, c) => taut[c]);
    return true;
  }
}

export function solve(
  net: Network,
  settings: Settings,
  X?: Float64Array,
  tension?: Float64Array,
  chunk = 1000,
): Relaxer {
  const relaxer = new Relaxer(net, settings, X, tension);
  while (!relaxer.status.done) relaxer.step(chunk);
  return relaxer;
}

/** Warm start: match nodes by (chain_id, fraction) to a previous result, interpolating along it. */
export function remapPositions(net: Network, prev: Network, prevX: Float64Array): Float64Array {
  const X = net.X0.slice();
  const frac = (n: number, i: number) => (n === 1 ? 0 : i === n - 1 ? 1 : i / (n - 1));
  for (const [chain, ids] of Object.entries(net.chainNodes)) {
    const old = prev.chainNodes[chain];
    if (old === undefined) continue;
    for (let q = 0; q < ids.length; q++) {
      const x = frac(ids.length, q);
      // np.interp: linear, clamped at both ends
      let lo = 0;
      if (old.length > 1) {
        while (lo < old.length - 2 && frac(old.length, lo + 1) <= x) lo++;
      }
      const x0 = frac(old.length, lo);
      const x1 = old.length > 1 ? frac(old.length, lo + 1) : x0;
      for (let a = 0; a < 3; a++) {
        const y0 = prevX[3 * old[lo] + a];
        let v: number;
        if (old.length === 1 || x <= x0) v = y0;
        else {
          const y1 = prevX[3 * old[lo + 1] + a];
          v = x >= x1 ? y1 : y0 + ((x - x0) * (y1 - y0)) / (x1 - x0);
        }
        X[3 * ids[q] + a] = v;
      }
    }
  }
  return X;
}
