// The model file: a validated plain object that mirrors the JSON exactly (ADR 0005).
// Port of solver/model.py; messages and serialisation match the Python byte for byte.
import type { Chain, Model, Settings } from "./types";

export const FORMAT = "gaudi-chains";
export const VERSION = 1;

export class ModelError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ModelError";
  }
}

type Obj = Record<string, unknown>;

export function defaultSettings(): Settings {
  return {
    link_length: 0.25,
    strain_tolerance: 1e-4,
    residual_tolerance: 1e-6,
    max_iterations: 200000,
    site: { x: 14.0, y: 40.0 },
    clearance: { min_height: 2.5, pillar_exclusion_radius: 1.0 },
  };
}

export function newModel(): Model {
  return {
    format: FORMAT,
    version: VERSION,
    settings: defaultSettings(),
    pillars: [],
    chains: [],
    point_weights: [],
    junction_optouts: [],
  };
}

// ---- Python-compatible formatting ----

/** Python repr(float): fixed notation for exponents in [-4, 16), else scientific. */
export function pyFloat(v: number): string {
  if (Number.isNaN(v)) return "nan";
  if (!Number.isFinite(v)) return v > 0 ? "inf" : "-inf";
  if (v === 0) return Object.is(v, -0) ? "-0.0" : "0.0";
  const sign = v < 0 ? "-" : "";
  const [mant, expStr] = Math.abs(v).toExponential().split("e");
  const exp = Number(expStr);
  const digits = mant.replace(".", "");
  if (exp >= -4 && exp < 16) {
    let s: string;
    if (exp < 0) s = "0." + "0".repeat(-exp - 1) + digits;
    else if (digits.length <= exp + 1) s = digits + "0".repeat(exp + 1 - digits.length) + ".0";
    else s = digits.slice(0, exp + 1) + "." + digits.slice(exp + 1);
    return sign + s;
  }
  const m = digits.length > 1 ? digits[0] + "." + digits.slice(1) : digits;
  const e = Math.abs(exp).toString().padStart(2, "0");
  return `${sign}${m}e${exp < 0 ? "-" : "+"}${e}`;
}

function pyString(s: string): string {
  const q = s.includes("'") && !s.includes('"') ? '"' : "'";
  let out = "";
  for (const ch of s) {
    if (ch === "\\") out += "\\\\";
    else if (ch === q) out += "\\" + q;
    else if (ch === "\n") out += "\\n";
    else if (ch === "\r") out += "\\r";
    else if (ch === "\t") out += "\\t";
    else out += ch;
  }
  return q + out + q;
}

/** Python repr() of a parsed JSON value, for error messages. */
function pyRepr(v: unknown): string {
  if (v === null || v === undefined) return "None";
  if (typeof v === "boolean") return v ? "True" : "False";
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : pyFloat(v);
  if (typeof v === "string") return pyString(v);
  if (Array.isArray(v)) return "[" + v.map(pyRepr).join(", ") + "]";
  return "{" + Object.entries(v as Obj).map(([k, x]) => `${pyString(k)}: ${pyRepr(x)}`).join(", ") + "}";
}

function pyJsonString(s: string): string {
  // json.dumps escapes non-ASCII (ensure_ascii=True); JSON.stringify does not.
  return JSON.stringify(s).replace(/[\u007f-￿]/g, (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
}

const INT_PATHS = new Set(["version", "settings.max_iterations"]);

function dumpValue(v: unknown, path: string, depth: number): string {
  if (v === null) return "null";
  if (typeof v === "boolean") return v ? "true" : "false";
  if (typeof v === "number") return INT_PATHS.has(path) && Number.isInteger(v) ? String(v) : pyFloat(v);
  if (typeof v === "string") return pyJsonString(v);
  const pad = "  ".repeat(depth + 1);
  const end = "  ".repeat(depth);
  if (Array.isArray(v)) {
    if (v.length === 0) return "[]";
    return "[\n" + v.map((x) => pad + dumpValue(x, path + "[]", depth + 1)).join(",\n") + "\n" + end + "]";
  }
  const entries = Object.entries(v as Obj);
  if (entries.length === 0) return "{}";
  return (
    "{\n" +
    entries
      .map(([k, x]) => `${pad}${pyJsonString(k)}: ${dumpValue(x, path ? `${path}.${k}` : k, depth + 1)}`)
      .join(",\n") +
    "\n" +
    end +
    "}"
  );
}

export function dumps(m: Model): string {
  return dumpValue(m, "", 0) + "\n";
}

export function loads(text: string): Model {
  let model: unknown;
  try {
    model = JSON.parse(text);
  } catch (e) {
    throw new ModelError(`Not valid JSON: ${(e as Error).message}`);
  }
  validate(model);
  return model;
}

// ---- validation ----

function isObj(v: unknown): v is Obj {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function has(o: Obj, k: string): boolean {
  return Object.prototype.hasOwnProperty.call(o, k);
}

/** Repr of a value in a "got X" message: fields Python treats as floats print via pyFloat. */
function gotRepr(v: unknown, isInt: boolean): string {
  return typeof v === "number" && !isInt ? pyFloat(v) : pyRepr(v);
}

/**
 * Mirrors Python's _number. `minimum` is formatted as the Python literal at the call
 * site: `minFloat` for 1.0-style literals, otherwise an int. `isInt` marks int fields.
 */
function number(
  value: unknown,
  label: string,
  minimum?: number,
  exclusive = false,
  minFloat = false,
  isInt = false,
): void {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new ModelError(`${label} must be a finite number, got ${pyRepr(value)}`);
  }
  if (minimum !== undefined && (exclusive ? value <= minimum : value < minimum)) {
    const min = minFloat ? pyFloat(minimum) : String(minimum);
    throw new ModelError(`${label} must be ${exclusive ? ">" : ">="} ${min}, got ${gotRepr(value, isInt)}`);
  }
}

function at(value: unknown, label: string): void {
  number(value, label);
  const v = value as number;
  if (!(v >= 0 && v <= 1)) throw new ModelError(`${label} must be within [0, 1], got ${pyFloat(v)}`);
}

function uniqueIds(items: unknown, kind: string): Set<string> {
  if (!Array.isArray(items)) throw new ModelError(`${kind} must be a list`);
  const seen = new Set<string>();
  for (const item of items) {
    if (!isObj(item) || typeof item.id !== "string" || !item.id) {
      throw new ModelError(`Every entry in ${kind} needs a text id: ${pyRepr(item)}`);
    }
    if (seen.has(item.id)) throw new ModelError(`Duplicate id ${pyRepr(item.id)} in ${kind}`);
    seen.add(item.id);
  }
  return seen;
}

/** Chains with every host before the chains anchored on it. Rejects cycles. */
export function chainOrder(model: Model): Chain[] {
  const chains = new Map<string, Chain>(model.chains.map((c) => [c.id, c]));
  const order: Chain[] = [];
  const state = new Map<string, "visiting" | "done">();

  const visit = (cid: string, path: string[]): void => {
    if (state.get(cid) === "done") return;
    if (state.get(cid) === "visiting") {
      throw new ModelError("Cyclic anchoring: " + [...path, cid].join(" -> "));
    }
    state.set(cid, "visiting");
    const chain = chains.get(cid)!;
    for (const end of ["start", "end"] as const) {
      const host = (chain[end] as { chain?: string }).chain;
      if (host) visit(host, [...path, cid]);
    }
    state.set(cid, "done");
    order.push(chain);
  };

  for (const cid of chains.keys()) visit(cid, []);
  return order;
}

function validateAnchor(
  anchor: unknown,
  chainId: string,
  end: string,
  pillarIds: Set<string>,
  chainIds: Set<string>,
): void {
  const label = `Chain ${pyRepr(chainId)} ${end}`;
  if (!isObj(anchor) || has(anchor, "pillar") === has(anchor, "chain")) {
    throw new ModelError(`${label} must name either a pillar or a chain`);
  }
  if (has(anchor, "pillar")) {
    if (typeof anchor.pillar !== "string" || !pillarIds.has(anchor.pillar)) {
      throw new ModelError(`${label} references unknown pillar ${pyRepr(anchor.pillar)}`);
    }
  } else {
    if (typeof anchor.chain !== "string" || !chainIds.has(anchor.chain)) {
      throw new ModelError(`${label} references unknown chain ${pyRepr(anchor.chain)}`);
    }
    at(anchor.at, `${label} 'at'`);
  }
}

function validateSettings(settings: unknown): void {
  if (!isObj(settings)) throw new ModelError("settings must be an object");
  const get = (o: unknown, key: string): unknown => {
    if (!isObj(o) || !has(o, key)) throw new ModelError(`settings is missing ${pyRepr(key)}`);
    return o[key];
  };
  number(get(settings, "link_length"), "link_length", 0, true);
  number(get(settings, "strain_tolerance"), "strain_tolerance", 0, true);
  number(get(settings, "residual_tolerance"), "residual_tolerance", 0, true);
  number(get(settings, "max_iterations"), "max_iterations", 1, false, false, true);
  const site = get(settings, "site");
  number(get(site, "x"), "site x", 0, true);
  number(get(site, "y"), "site y", 0, true);
  const clearance = get(settings, "clearance");
  number(get(clearance, "min_height"), "clearance min_height");
  number(get(clearance, "pillar_exclusion_radius"), "pillar_exclusion_radius", 0);
}

export function validate(model: unknown): asserts model is Model {
  if (!isObj(model) || model.format !== FORMAT) throw new ModelError(`Not a ${FORMAT} model file`);
  if (!has(model, "version")) throw new ModelError("The model file has no version");
  if (model.version !== VERSION) {
    throw new ModelError(`Unsupported model version ${pyRepr(model.version)}; this tool reads version ${VERSION}`);
  }
  for (const key of ["settings", "pillars", "chains", "point_weights", "junction_optouts"]) {
    if (!has(model, key)) throw new ModelError(`The model file is missing ${pyRepr(key)}`);
  }

  validateSettings(model.settings);
  const pillarIds = uniqueIds(model.pillars, "pillars");
  const chainIds = uniqueIds(model.chains, "chains");
  uniqueIds(model.point_weights, "point_weights");

  for (const p of model.pillars as Obj[]) {
    for (const axis of ["x", "y", "z"]) number(p[axis], `Pillar ${pyRepr(p.id)} ${axis}`);
  }
  for (const c of model.chains as Obj[]) {
    number(c.slack_ratio, `Chain ${pyRepr(c.id)} slack_ratio`, 1.0, false, true);
    validateAnchor(c.start, c.id as string, "start", pillarIds, chainIds);
    validateAnchor(c.end, c.id as string, "end", pillarIds, chainIds);
  }
  for (const w of model.point_weights as Obj[]) {
    if (typeof w.chain !== "string" || !chainIds.has(w.chain)) {
      throw new ModelError(`Weight ${pyRepr(w.id)} references unknown chain ${pyRepr(w.chain)}`);
    }
    at(w.at, `Weight ${pyRepr(w.id)} 'at'`);
    number(w.magnitude, `Weight ${pyRepr(w.id)} magnitude`, 0);
  }
  if (!Array.isArray(model.junction_optouts)) throw new ModelError("junction_optouts must be a list");
  for (const o of model.junction_optouts) {
    const names = isObj(o) ? o.chains : undefined;
    if (
      !Array.isArray(names) ||
      names.length !== 2 ||
      !names.every((n) => typeof n === "string" && chainIds.has(n))
    ) {
      throw new ModelError(`Junction opt-out must name two known chains: ${pyRepr(o)}`);
    }
  }

  // Also rejects cycles, so anchor positions below are well defined.
  type V3 = [number, number, number];
  const m = model as unknown as Model;
  const positions = new Map<string, [V3, V3]>();
  const pillars = new Map<string, V3>(m.pillars.map((p) => [p.id, [p.x, p.y, p.z]]));
  const anchorPosition = (anchor: Chain["start"]): V3 => {
    if ("pillar" in anchor) return pillars.get(anchor.pillar)!;
    const [a, b] = positions.get(anchor.chain)!;
    return [0, 1, 2].map((i) => a[i] + anchor.at * (b[i] - a[i])) as V3;
  };
  for (const c of chainOrder(m)) {
    const a = anchorPosition(c.start);
    const b = anchorPosition(c.end);
    if (Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]) < 1e-9) {
      throw new ModelError(`Chain ${pyRepr(c.id)} has coinciding anchors`);
    }
    positions.set(c.id, [a, b]);
  }
}
