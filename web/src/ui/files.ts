import type { Store } from "../editor/store";
import { h } from "./dom";

export function baseName(file: string): string {
  return file.replace(/\.gaudi\.json$/i, "").replace(/\.json$/i, "") || "canopy";
}

export function download(name: string, data: BlobPart, type: string): void {
  const url = URL.createObjectURL(new Blob([data], { type }));
  const a = h("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export interface Files {
  open(): void;
  save(): void;
  newModel(): void;
  name(): string;
}

export function mountFiles(store: Store): Files {
  let name = "canopy";
  const input = h("input", { type: "file", accept: ".json", hidden: "" });
  document.body.append(input);

  const load = async (file: File): Promise<void> => {
    if (store.open(await file.text())) name = baseName(file.name);
  };
  input.addEventListener("change", () => {
    const f = input.files?.[0];
    input.value = "";
    if (f) void load(f);
  });

  const files: Files = {
    open: () => input.click(),
    save: () => download(`${name}.gaudi.json`, store.save(), "application/json"),
    newModel: () => store.newModel(),
    name: () => name,
  };

  window.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k === "o") { e.preventDefault(); files.open(); }
    else if (k === "s") { e.preventDefault(); files.save(); }
  });
  window.addEventListener("dragover", (e) => { if (e.dataTransfer?.types.includes("Files")) e.preventDefault(); });
  window.addEventListener("drop", (e) => {
    const f = e.dataTransfer?.files[0];
    if (!f) return;
    e.preventDefault();
    void load(f);
  });
  return files;
}
