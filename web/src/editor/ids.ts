import type { Model } from "../solver/types";

export type IdPrefix = "P" | "C" | "W";

function used(m: Model, prefix: IdPrefix): string[] {
  const items = prefix === "P" ? m.pillars : prefix === "C" ? m.chains : m.point_weights;
  return items.map((i) => i.id);
}

/** First `<prefix><n>` (n from 1) not used by any of the given models. */
export function nextId(prefix: IdPrefix, models: Iterable<Model>): string {
  const taken = new Set<number>();
  for (const m of models) {
    for (const id of used(m, prefix)) {
      if (id.startsWith(prefix) && /^\d+$/.test(id.slice(1))) taken.add(Number(id.slice(1)));
    }
  }
  let n = 1;
  while (taken.has(n)) n++;
  return prefix + n;
}
