import { Store } from "./editor/store";
import { autosave, restore } from "./editor/persist";
import { dumps } from "./solver/model";
import { SolverClient } from "./solverClient";
import { View } from "./view/scene";

const app = document.querySelector<HTMLDivElement>("#app")!;
const store = new Store();
store.open(dumps(restore())); // through the store so the model is frozen
const client = new SolverClient();
const view = new View(app, store);

store.subscribe((m) => {
  client.setModel(m);
  autosave(m);
});
client.onFrame((f) => view.showFrame(f));
client.setModel(store.model);

(window as unknown as { gaudi: unknown }).gaudi = { store, view, client };
