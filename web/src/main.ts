import { Gestures } from "./editor/gestures";
import { Store } from "./editor/store";
import { autosave, restore } from "./editor/persist";
import { dumps } from "./solver/model";
import { SolverClient } from "./solverClient";
import { View } from "./view/scene";
import { mountBanner } from "./ui/banner";
import { mountChecks } from "./ui/checks";
import { mountFiles } from "./ui/files";
import { mountPanel } from "./ui/panel";
import { mountSettings } from "./ui/settings";
import { mountToolbar } from "./ui/toolbar";
import "./style.css";

const app = document.querySelector<HTMLDivElement>("#app")!;
const store = new Store();
store.open(dumps(restore())); // through the store so the model is frozen
const client = new SolverClient();
const view = new View(app, store);

const gestures = new Gestures(view, store, client);

let lastModel = store.model;
store.subscribe((m) => {
  if (m === lastModel) return; // selection or error change only
  lastModel = m;
  if (!gestures.pillarDragging) client.setModel(m);
  autosave(m);
});
client.onFrame((f) => view.showFrame(f));
client.setModel(store.model);

const $ = (id: string): HTMLElement => document.getElementById(id)!;
mountBanner($("banner"), store, client);
mountPanel($("selected"), store, client);
mountChecks($("checks"), client, store);
mountSettings($("settings"), store);
mountToolbar($("toolbar"), store, view, gestures, client, mountFiles(store));

app.addEventListener("pointerdown", (e) => {
  gestures.handle(e);
  // Keep receiving moves and the release even outside the container.
  if (gestures.active) try { app.setPointerCapture(e.pointerId); } catch { /* pointer already gone */ }
});
for (const t of ["pointermove", "pointerup", "pointercancel", "lostpointercapture"] as const) {
  app.addEventListener(t, (e) => gestures.handle(e));
}
app.addEventListener("wheel", (e) => gestures.handle(e), { passive: false });
window.addEventListener("keydown", (e) => gestures.handle(e));

(window as unknown as { gaudi: unknown }).gaudi = { store, view, client, gestures };
