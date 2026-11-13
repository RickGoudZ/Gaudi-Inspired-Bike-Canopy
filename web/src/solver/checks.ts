// Post-solve check summary (DESIGN 5.1, 5.3). Port of solver/checks.py.
import type { Network } from "./discretise";
import { inverted } from "./relax";
import type { Relaxer } from "./relax";
import type { Model } from "./types";

export interface Checks {
  converged: boolean;
  outOfIterations: boolean;
  iterations: number;
  residual: number;
  residualLinkWeights: number;
  maxStrain: number;
  tautChains: string[];
  minClearance: number | null;
  clearanceOk: boolean;
  outsideSiteNodes: number;
  solvedSlack: Record<string, number>;
  warnings: string[];
}

export function runChecks(model: Model, net: Network, r: Relaxer): Checks {
  const settings = model.settings;
  const status = r.status;
  const roof = inverted(r.X);
  const N = roof.length / 3;
  const radius = settings.clearance.pillar_exclusion_radius;
  const site = settings.site;
  let clearance: number | null = null;
  let outsideSite = 0;
  for (let i = 0; i < N; i++) {
    const x = roof[3 * i];
    const y = roof[3 * i + 1];
    const z = roof[3 * i + 2];
    let outside = true;
    if (model.pillars.length) {
      let best = Infinity;
      for (const p of model.pillars) {
        const ox = x - p.x;
        const oy = y - p.y;
        best = Math.min(best, ox * ox + oy * oy);
      }
      outside = best > radius * radius;
    }
    if (outside && (clearance === null || z < clearance)) clearance = z;
    const inSite = x >= -1e-9 && x <= site.x + 1e-9 && y >= -1e-9 && y <= site.y + 1e-9;
    if (!inSite) outsideSite++;
  }

  // Anchored chains: the host moved, so slack on the solved shape differs from the requested one.
  const solvedSlack: Record<string, number> = {};
  for (const [chain, ids] of Object.entries(net.chainNodes)) {
    const a = 3 * ids[ids.length - 1];
    const b = 3 * ids[0];
    const dx = r.X[a] - r.X[b];
    const dy = r.X[a + 1] - r.X[b + 1];
    const dz = r.X[a + 2] - r.X[b + 2];
    const chord = Math.sqrt(dx * dx + dy * dy + dz * dz);
    solvedSlack[chain] = chord > 0 ? ((ids.length - 1) * settings.link_length) / chord : Infinity;
  }

  return {
    converged: status.converged,
    outOfIterations: status.outOfIterations,
    iterations: status.iterations,
    residual: status.residual,
    residualLinkWeights: status.residualLinkWeights,
    maxStrain: status.maxStrain,
    tautChains: status.taut,
    minClearance: clearance,
    clearanceOk: clearance === null || clearance >= settings.clearance.min_height,
    outsideSiteNodes: outsideSite,
    solvedSlack,
    warnings: net.report.filter((e) => e.kind === "warning").map((e) => e.message),
  };
}
