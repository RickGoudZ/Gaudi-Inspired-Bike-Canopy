// Editing commands applied to a model draft (already a clone). No DOM, no three.js.
import { linkCount } from "../solver/discretise";
import { ModelError, chainOrder } from "../solver/model";
import type { Anchor, Model, Settings } from "../solver/types";
import type { IdPrefix } from "./ids";

export type Command =
  | { type: "addPillar"; x: number; y: number; z?: number }
  | { type: "movePillar"; id: string; x: number; y: number; z: number }
  | { type: "addChain"; start: Anchor; end: Anchor; slack?: number }
  | { type: "setAnchor"; chain: string; end: "start" | "end"; anchor: Anchor }
  | { type: "setSlack"; chain: string; slack: number }
  | { type: "addWeight"; chain: string; at: number; magnitude?: number }
  | { type: "moveWeight"; id: string; at: number }
  | { type: "setWeight"; id: string; magnitude: number }
  | { type: "toggleOptout"; pairs: [string, string][] }
  | { type: "delete"; ids: string[] }
  | { type: "setSettings"; settings: Partial<Settings> };

function find<T extends { id: string }>(items: T[], id: string, kind: string): T {
  const item = items.find((i) => i.id === id);
  if (!item) throw new ModelError(`Unknown ${kind} ${id}`);
  return item;
}

const sameJunction = (o: { chains: [string, string] }, a: string, b: string): boolean =>
  (o.chains[0] === a && o.chains[1] === b) || (o.chains[0] === b && o.chains[1] === a);

/** Mutates `m` (a draft). The caller validates the result. */
export function applyCommand(m: Model, cmd: Command, newId: (prefix: IdPrefix) => string): void {
  switch (cmd.type) {
    case "addPillar":
      m.pillars.push({ id: newId("P"), x: cmd.x, y: cmd.y, z: cmd.z ?? 0 });
      break;
    case "movePillar": {
      const p = find(m.pillars, cmd.id, "pillar");
      p.x = cmd.x;
      p.y = cmd.y;
      p.z = cmd.z;
      break;
    }
    case "addChain":
      m.chains.push({ id: newId("C"), start: structuredClone(cmd.start), end: structuredClone(cmd.end), slack_ratio: cmd.slack ?? 1.1 });
      break;
    case "setAnchor":
      find(m.chains, cmd.chain, "chain")[cmd.end] = structuredClone(cmd.anchor);
      break;
    case "setSlack":
      find(m.chains, cmd.chain, "chain").slack_ratio = cmd.slack;
      break;
    case "addWeight":
      m.point_weights.push({ id: newId("W"), chain: cmd.chain, at: cmd.at, magnitude: cmd.magnitude ?? 10 });
      break;
    case "moveWeight":
      find(m.point_weights, cmd.id, "weight").at = cmd.at;
      break;
    case "setWeight":
      find(m.point_weights, cmd.id, "weight").magnitude = cmd.magnitude;
      break;
    case "toggleOptout": {
      const present = (a: string, b: string): boolean => m.junction_optouts.some((o) => sameJunction(o, a, b));
      if (cmd.pairs.every(([a, b]) => present(a, b))) {
        m.junction_optouts = m.junction_optouts.filter((o) => !cmd.pairs.some(([a, b]) => sameJunction(o, a, b)));
      } else {
        for (const [a, b] of cmd.pairs) if (!present(a, b)) m.junction_optouts.push({ chains: [a, b] });
      }
      break;
    }
    case "delete":
      deleteIds(m, cmd.ids);
      break;
    case "setSettings": {
      const s = structuredClone(cmd.settings);
      m.settings = {
        ...m.settings,
        ...s,
        site: { ...m.settings.site, ...s.site },
        clearance: { ...m.settings.clearance, ...s.clearance },
      };
      break;
    }
  }
}

function deleteIds(m: Model, ids: string[]): void {
  const gone = new Set(ids);
  const pillars = new Set(m.pillars.filter((p) => gone.has(p.id)).map((p) => p.id));
  const chains = new Set(m.chains.filter((c) => gone.has(c.id)).map((c) => c.id));
  const hostedOnGone = (a: Anchor): boolean => ("pillar" in a ? pillars.has(a.pillar) : chains.has(a.chain));
  // Repeat until no surviving chain hangs on a removed pillar or chain.
  for (let grew = true; grew; ) {
    grew = false;
    for (const c of m.chains) {
      if (!chains.has(c.id) && (hostedOnGone(c.start) || hostedOnGone(c.end))) {
        chains.add(c.id);
        grew = true;
      }
    }
  }
  m.pillars = m.pillars.filter((p) => !pillars.has(p.id));
  m.chains = m.chains.filter((c) => !chains.has(c.id));
  m.point_weights = m.point_weights.filter((w) => !gone.has(w.id) && !chains.has(w.chain));
  m.junction_optouts = m.junction_optouts.filter((o) => !chains.has(o.chains[0]) && !chains.has(o.chains[1]));
}

type V3 = [number, number, number];

/** Straight anchor-to-anchor length of every chain, as discretise step 2 sees it. */
function spans(m: Model): Map<string, number> {
  const pillars = new Map<string, V3>(m.pillars.map((p) => [p.id, [p.x, p.y, p.z]]));
  const ends = new Map<string, [V3, V3]>();
  const out = new Map<string, number>();
  const at = (a: Anchor): V3 => {
    if ("pillar" in a) return pillars.get(a.pillar)!;
    const [p, q] = ends.get(a.chain)!;
    return [0, 1, 2].map((i) => p[i] + a.at * (q[i] - p[i])) as V3;
  };
  for (const c of chainOrder(m)) {
    const a = at(c.start);
    const b = at(c.end);
    const span = Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    if (span < 1e-9) throw new ModelError(`Chain '${c.id}' has coinciding anchors`);
    ends.set(c.id, [a, b]);
    out.set(c.id, span);
  }
  return out;
}

/**
 * Returns a copy of `after` where every chain whose span changed keeps its link count n
 * from `before`: slack = n * L / newSpan. Stretching a chain past its length gives slack < 1,
 * which validate() refuses when the caller applies the result. Throws ModelError on a zero span.
 */
export function keepLengthOnRelease(before: Model, after: Model): Model {
  const L = after.settings.link_length;
  const oldSpans = spans(before);
  const newSpans = spans(after);
  const result = structuredClone(after);
  const beforeChains = new Map(before.chains.map((c) => [c.id, c]));
  for (const c of result.chains) {
    const old = beforeChains.get(c.id);
    const oldSpan = oldSpans.get(c.id);
    const newSpan = newSpans.get(c.id)!;
    if (!old || oldSpan === undefined || oldSpan === newSpan) continue;
    const n = linkCount(old.slack_ratio, oldSpan, before.settings.link_length);
    c.slack_ratio = (n * L) / newSpan;
  }
  return result;
}
