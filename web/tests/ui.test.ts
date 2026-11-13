import { describe, expect, it } from "vitest";
import type { Checks } from "../src/solver/checks";
import { defaultSettings } from "../src/solver/model";
import { formatChecks } from "../src/ui/checks";
import { MAX_GRID_LINES, gridStep } from "../src/view/layers";
import { baseName } from "../src/ui/files";
import { exportEnabled } from "../src/ui/toolbar";

const ok = (): Checks => ({
  converged: true, outOfIterations: false, iterations: 120, residual: 1e-5, residualLinkWeights: 0, maxStrain: 0.002,
  tautChains: [], minClearance: 3.1, clearanceOk: true, outsideSiteNodes: 0, solvedSlack: {}, warnings: [],
});

describe("formatChecks", () => {
  it("flags nothing for a healthy solve", () => {
    expect(formatChecks(ok(), defaultSettings()).filter((r) => r.bad)).toEqual([]);
  });
  it("flags taut chains, low clearance, outside nodes and warnings", () => {
    const rows = formatChecks({ ...ok(), tautChains: ["C1"], minClearance: 2.4, clearanceOk: false, outsideSiteNodes: 3, warnings: ["w"] }, defaultSettings());
    expect(rows.filter((r) => r.bad).map((r) => r.label.split(" (")[0])).toEqual(["Taut chains", "Min clearance", "Nodes outside site", "Warning"]);
    expect(rows.find((r) => r.label.startsWith("Min"))!.value).toBe("2.40 m");
  });
  it("uses the model's clearance setting for label and flag", () => {
    const settings = { ...defaultSettings(), clearance: { min_height: 3.5, pillar_exclusion_radius: 1 } };
    const row = formatChecks({ ...ok(), minClearance: 3.1, clearanceOk: false }, settings).find((x) => x.label.startsWith("Min"))!;
    expect(row.label).toBe("Min clearance (min 3.5 m)");
    expect(row.bad).toBe(true);
    const fine = formatChecks({ ...ok(), minClearance: 2.4, clearanceOk: true }, settings).find((x) => x.label.startsWith("Min"))!;
    expect(fine.bad).toBe(false);
  });
  it("handles no clearance value", () => {
    const r = formatChecks({ ...ok(), minClearance: null }, defaultSettings()).find((x) => x.label.startsWith("Min"))!;
    expect(r).toMatchObject({ value: "n/a", bad: false });
  });
});

describe("exportEnabled", () => {
  it("only when converged or taut", () => {
    expect(["converged", "taut"].every((s) => exportEnabled(s as never))).toBe(true);
    for (const s of ["idle", "settling", "verifying", "not_converged", "invalid"]) expect(exportEnabled(s as never)).toBe(false);
  });
});

describe("baseName", () => {
  it("strips the extension", () => {
    expect(baseName("roof.gaudi.json")).toBe("roof");
    expect(baseName("x.json")).toBe("x");
    expect(baseName(".json")).toBe("canopy");
  });
});

describe("gridStep", () => {
  it("keeps 0.5 m for normal sites and caps lines per axis", () => {
    expect(gridStep({ x: 14, y: 40 })).toBe(0.5);
    for (const site of [{ x: 1000, y: 10 }, { x: 5, y: 100000 }]) {
      const step = gridStep(site);
      expect(step % 0.5).toBe(0);
      expect(Math.floor(Math.max(site.x, site.y) / step) + 1).toBeLessThanOrEqual(MAX_GRID_LINES);
    }
    expect(gridStep({ x: 1000, y: 10 })).toBe(3);
  });
});
