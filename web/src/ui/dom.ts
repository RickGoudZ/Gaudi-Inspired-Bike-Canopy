// Tiny DOM helper shared by the UI modules.
export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K, props: Record<string, string> = {}, ...kids: (Node | string)[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) el.setAttribute(k, v);
  el.append(...kids);
  return el;
}

/** A number input that commits on change (blur) or Enter. */
export function numberField(value: number, commit: (v: number) => void, step = "any"): HTMLInputElement {
  const input = h("input", { type: "number", step });
  input.value = String(value);
  input.addEventListener("change", () => commit(input.valueAsNumber));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") input.blur();
    // Keep plain typing away from the single-key shortcuts (G, Delete, ...); Ctrl/Meta combos
    // (Ctrl+S, Ctrl+O) still reach the window handlers.
    if (!e.ctrlKey && !e.metaKey) e.stopPropagation();
  });
  return input;
}
