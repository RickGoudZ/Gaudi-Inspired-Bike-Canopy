import type { Gestures } from "../editor/gestures";
import type { Store } from "../editor/store";
import { toCsv } from "../export/csv";
import { toObj } from "../export/obj";
import { toStl } from "../export/stl";
import type { Frame, SessionState } from "../solver/session";
import type { SolverClient } from "../solverClient";
import type { Layout } from "../view/cameras";
import type { View } from "../view/scene";
import { h } from "./dom";
import { download } from "./files";
import type { Files } from "./files";

export const HINT = "Click: pillar · Drag: move · Shift+drag: height · Ctrl+drag: chain · Wheel on chain: slack";
export const WAITING = "Waiting for the solve to finish";

export function exportEnabled(state: SessionState): boolean {
  return state === "converged" || state === "taut";
}

export function mountToolbar(el: HTMLElement, store: Store, view: View, gestures: Gestures, client: SolverClient, files: Files): void {
  const btn = (label: string, onclick: () => void, title?: string): HTMLButtonElement => {
    const b = h("button", { type: "button" }, label);
    if (title) b.title = title;
    b.addEventListener("click", onclick);
    return b;
  };
  const toggle = (label: string, on: boolean, change: (v: boolean) => void): HTMLButtonElement => {
    const b = btn(label, () => {
      const v = b.getAttribute("aria-pressed") !== "true";
      b.setAttribute("aria-pressed", String(v));
      change(v);
    });
    b.setAttribute("aria-pressed", String(on));
    return b;
  };
  const segmented = <T extends string>(options: [T, string][], initial: T, change: (v: T) => void): HTMLElement => {
    const g = h("span", { class: "seg", role: "group" });
    const bs: HTMLButtonElement[] = options.map(([v, label]) => {
      const b = btn(label, () => { for (const o of bs) o.setAttribute("aria-pressed", String(o === b)); change(v); });
      b.setAttribute("aria-pressed", String(v === initial));
      return b;
    });
    g.append(...bs);
    return g;
  };

  let frame: Frame | null = null;
  const items: [string, () => void][] = [
    ["OBJ", () => download(`${files.name()}.obj`, toObj(frame!.shape!), "text/plain")],
    ["STL", () => download(`${files.name()}.stl`, toStl(frame!.shape!), "model/stl")],
    ["CSV nodes", () => download(`${files.name()}-nodes.csv`, toCsv(frame!.shape!).nodes, "text/csv")],
    ["CSV links", () => download(`${files.name()}-links.csv`, toCsv(frame!.shape!).links, "text/csv")],
  ];
  const menu = h("div", { class: "menu" });
  menu.hidden = true;
  const ready = (): boolean => exportEnabled(frame?.state ?? "idle") && !!frame?.shape;
  const exportBtns = items.map(([label, run]) => {
    const b = btn(label, () => { menu.hidden = true; if (ready()) run(); });
    menu.append(b);
    return b;
  });
  const exportBtn = btn("Export ▾", () => { menu.hidden = !menu.hidden; });
  const exportWrap = h("span", { class: "dropdown" }, exportBtn, menu);
  document.addEventListener("pointerdown", (e) => { if (!exportWrap.contains(e.target as Node)) menu.hidden = true; });

  const syncExport = (): void => {
    const ok = ready();
    for (const b of exportBtns) { b.disabled = !ok; b.title = ok ? "" : WAITING; }
  };
  client.onFrame((f) => { frame = f; syncExport(); });
  syncExport();

  const snap = toggle("Snap", gestures.snap, (v) => { gestures.snap = v; });
  // Mirror the G key (gestures handles it, we only repaint the button afterwards).
  window.addEventListener("keydown", () => queueMicrotask(() => snap.setAttribute("aria-pressed", String(gestures.snap))));

  const weight = btn("Weight", () => {}, "Press here, release over a chain to drop a weight");
  weight.addEventListener("pointerdown", () => gestures.startWeightDrag());

  el.append(
    btn("New", files.newModel), btn("Open", files.open), btn("Save", files.save), exportWrap,
    segmented<Layout>([["plan", "Plan"], ["3d", "3D"], ["split", "Split"]], "split", (v) => view.setLayout(v)),
    segmented<"inverted" | "hanging" | "both">([["inverted", "Inverted"], ["hanging", "Hanging"], ["both", "Both"]], "inverted", (v) => view.setShapeMode(v)),
    toggle("Forces", false, (v) => view.setForceLayer(v)),
    snap, weight, btn("Undo", () => store.undo()), btn("Redo", () => store.redo()),
    h("span", { class: "hint" }, HINT),
  );
}
