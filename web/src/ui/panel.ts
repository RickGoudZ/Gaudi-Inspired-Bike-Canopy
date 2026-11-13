import type { Store } from "../editor/store";
import type { Frame } from "../solver/session";
import type { SolverClient } from "../solverClient";
import { h, numberField } from "./dom";

export function mountPanel(el: HTMLElement, store: Store, client: SolverClient): void {
  let frame: Frame | null = null;
  const body = h("div", { class: "rows" });
  el.append(h("h2", {}, "Selected"), body);

  const field = (label: string, input: HTMLElement): HTMLElement => h("label", { class: "row" }, h("span", {}, label), input);
  const ro = (label: string, v: string): HTMLElement => h("div", { class: "row" }, h("span", {}, label), h("span", {}, v));
  const editing = (): boolean => document.activeElement instanceof HTMLInputElement && body.contains(document.activeElement);

  const render = (): void => {
    body.replaceChildren();
    const m = store.model;
    const id = store.selection[0];
    if (store.selection.length !== 1 || !id) {
      body.append(h("div", { class: "muted" }, store.selection.length ? `${store.selection.length} items selected` : "Nothing selected"));
      return;
    }
    const pillar = m.pillars.find((p) => p.id === id);
    const chain = m.chains.find((c) => c.id === id);
    const weight = m.point_weights.find((w) => w.id === id);
    body.append(h("div", { class: "id" }, id));
    if (pillar) {
      const move = (k: "x" | "y" | "z") => (v: number): void => {
        store.apply({ type: "movePillar", id, x: pillar.x, y: pillar.y, z: pillar.z, [k]: v });
      };
      body.append(field("x (m)", numberField(pillar.x, move("x"))), field("y (m)", numberField(pillar.y, move("y"))), field("z (m)", numberField(pillar.z, move("z"))));
    } else if (chain) {
      const nodes = frame?.shape?.chainNodes[id];
      const slack = frame?.checks?.solvedSlack[id];
      body.append(
        field("slack ratio", numberField(chain.slack_ratio, (v) => store.apply({ type: "setSlack", chain: id, slack: v }))),
        ro("links", frame?.draft ? "—" : nodes ? String(nodes.length - 1) : "–"),
        ro("solved slack", slack !== undefined ? slack.toFixed(3) : "–"),
      );
    } else if (weight) {
      body.append(
        field("at (0..1)", numberField(weight.at, (v) => store.apply({ type: "moveWeight", id, at: v }))),
        field("magnitude", numberField(weight.magnitude, (v) => store.apply({ type: "setWeight", id, magnitude: v }))),
        ro("chain", weight.chain),
      );
    }
  };
  // A refused edit leaves the model unchanged, so the notify still re-renders and resets the field.
  store.subscribe(() => { if (!editing()) render(); });
  client.onFrame((f) => {
    if (f.shape || f.checks) frame = f;
    if (!editing() && store.selection[0]?.startsWith("C")) render();
  });
  render();
}
