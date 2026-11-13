import type { Store } from "../editor/store";
import type { SolverClient } from "../solverClient";
import { h } from "./dom";

/** Shows store.error, or the solver's error while the model is invalid. */
export function mountBanner(el: HTMLElement, store: Store, client: SolverClient): void {
  let solverError: string | null = null;
  const text = h("span", {});
  const close = h("button", { type: "button", title: "Dismiss", "aria-label": "Dismiss" }, "×");
  close.addEventListener("click", () => store.setError(null));
  el.append(text, close);
  const render = (): void => {
    const msg = store.error ?? solverError;
    text.textContent = msg ?? "";
    el.hidden = !msg;
  };
  store.subscribe(render);
  client.onFrame((f) => { solverError = f.state === "invalid" && f.error ? f.error : null; render(); });
  render();
}
