import type { Store } from "../editor/store";
import type { Settings } from "../solver/types";
import { h, numberField } from "./dom";

type Spec = [string, (s: Settings) => number, (v: number) => Partial<Settings>];

const SPECS: Spec[] = [
  ["Link length (m)", (s) => s.link_length, (v) => ({ link_length: v })],
  ["Strain tolerance", (s) => s.strain_tolerance, (v) => ({ strain_tolerance: v })],
  ["Residual tolerance", (s) => s.residual_tolerance, (v) => ({ residual_tolerance: v })],
  ["Max iterations", (s) => s.max_iterations, (v) => ({ max_iterations: v })],
  ["Site x (m)", (s) => s.site.x, (v) => ({ site: { x: v } as Settings["site"] })],
  ["Site y (m)", (s) => s.site.y, (v) => ({ site: { y: v } as Settings["site"] })],
  ["Clearance min height (m)", (s) => s.clearance.min_height, (v) => ({ clearance: { min_height: v } as Settings["clearance"] })],
  ["Pillar exclusion radius (m)", (s) => s.clearance.pillar_exclusion_radius, (v) => ({ clearance: { pillar_exclusion_radius: v } as Settings["clearance"] })],
];

export function mountSettings(el: HTMLElement, store: Store): void {
  const details = h("details", {});
  const body = h("div", { class: "rows" });
  details.append(h("summary", {}, "Settings"), body);
  el.append(details);
  const render = (): void => {
    body.replaceChildren();
    for (const [label, get, patch] of SPECS) {
      const input = numberField(get(store.model.settings), (v) => {
        // A refused value leaves the model as it was; show the old value again.
        if (!store.apply({ type: "setSettings", settings: patch(v) })) input.value = String(get(store.model.settings));
      });
      body.append(h("label", { class: "row" }, h("span", {}, label), input));
    }
  };
  store.subscribe(() => { if (!body.contains(document.activeElement)) render(); });
  render();
}
