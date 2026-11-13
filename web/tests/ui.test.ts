import { describe, expect, it } from "vitest";
import type { Checks } from "../src/solver/checks";
import { formatChecks } from "../src/ui/checks";
import { baseName } from "../src/ui/files";
import { exportEnabled } from "../src/ui/toolbar";

const ok = (): Checks => ({
  converged: true, outOfIterations: false, iterations: 120, residual: 1e-5, residualLinkWeights: 0, maxStrain: 0.002,
  tautChains: [], minClearance: 3.1, clearanceOk: true, outsideSiteNodes: 0, solvedSlack: {}, warnings: [],
});

describe("formatChecks", () => {
  it("flags nothing for a healthy solve", () => {
    expect(formatChecks(ok()).filter((r) => r.bad)).toEqual([]);
  });
  it("flags taut chains, low clearance, outside nodes and warnings", () => {
    const rows = formatChecks({ ...ok(), tautChains: ["C1"], minClearance: 2.4, outsideSiteNodes: 3, warnings: ["w"] });
    expect(rows.filter((r) => r.bad).map((r) => r.label.split(" (")[0])).toEqual(["Taut chains", "Min clearance", "Nodes outside site", "Warning"]);
    expect(rows.find((r) => r.label.startsWith("Min"))!.value).toBe("2.40 m");
  });
  it("handles no clearance value", () => {
    const r = formatChecks({ ...ok(), minClearance: null }).find((x) => x.label.startsWith("Min"))!;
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
