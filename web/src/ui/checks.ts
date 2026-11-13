import type { Checks } from "../solver/checks";
import type { Store } from "../editor/store";
import type { Frame } from "../solver/session";
import type { Settings } from "../solver/types";
import type { SolverClient } from "../solverClient";
import { h } from "./dom";

export interface Row { label: string; value: string; bad: boolean }

const fmt = (v: number, d = 3): string => (Number.isFinite(v) ? v.toPrecision(d) : String(v));

export function formatChecks(c: Checks, settings: Settings): Row[] {
  const rows: Row[] = [
    { label: "Converged", value: c.converged ? "yes" : "no", bad: !c.converged },
    { label: "Iterations", value: String(c.iterations), bad: c.outOfIterations },
    { label: "Residual", value: fmt(c.residual), bad: false },
    { label: "Max strain", value: fmt(c.maxStrain), bad: false },
    { label: "Taut chains", value: c.tautChains.length ? c.tautChains.join(", ") : "none", bad: c.tautChains.length > 0 },
    {
      label: `Min clearance (min ${settings.clearance.min_height} m)`,
      value: c.minClearance === null ? "n/a" : `${c.minClearance.toFixed(2)} m`,
      bad: !c.clearanceOk,
    },
    { label: "Nodes outside site", value: String(c.outsideSiteNodes), bad: c.outsideSiteNodes > 0 },
  ];
  for (const w of c.warnings) rows.push({ label: "Warning", value: w, bad: true });
  return rows;
}

export function mountChecks(el: HTMLElement, client: SolverClient, store: Store): void {
  let last: Checks | null = null;
  const body = h("div", { class: "rows" });
  const tag = h("span", { class: "tag" });
  el.append(h("h2", {}, "Checks ", tag), body);
  const render = (f: Frame): void => {
    if (f.checks) last = f.checks;
    tag.textContent = f.checks || !last ? "" : "updating…";
    body.classList.toggle("stale", !f.checks && !!last);
    body.replaceChildren();
    if (!last) {
      body.append(h("div", { class: "muted" }, "No solve yet"));
      return;
    }
    for (const r of formatChecks(last, store.model.settings)) {
      body.append(h("div", { class: r.bad ? "row bad" : "row" }, h("span", {}, r.label), h("span", {}, r.value)));
    }
  };
  render({ state: "idle", shape: null, status: null, checks: null });
  client.onFrame(render);
}
