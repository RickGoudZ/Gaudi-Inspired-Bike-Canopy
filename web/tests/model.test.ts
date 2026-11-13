import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { ModelError, chainOrder, dumps, loads, newModel, pyFloat, validate } from "../src/solver/model";

const fixtureDir = join(__dirname, "fixtures");
const fixtures = readdirSync(fixtureDir)
  .filter((f) => f.endsWith(".json"))
  .map((f: string) => JSON.parse(readFileSync(join(fixtureDir, f), "utf-8")) as { name: string; model: unknown; model_text: string });

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function twoPillarModel(): any {
  const m: any = newModel();
  m.pillars = [
    { id: "P1", x: 0, y: 0, z: 0 },
    { id: "P2", x: 5, y: 0, z: 0 },
  ];
  m.chains = [{ id: "A", start: { pillar: "P1" }, end: { pillar: "P2" }, slack_ratio: 1.2 }];
  return m;
}

describe("pyFloat", () => {
  it.each([
    [0.25, "0.25"],
    [1e-4, "0.0001"],
    [1e-6, "1e-06"],
    [1e-16, "1e-16"],
    [14.0, "14.0"],
    [0, "0.0"],
    [-0, "-0.0"],
    [-2.5, "-2.5"],
    [1e15, "1000000000000000.0"],
    [1e16, "1e+16"],
    [1.5e-7, "1.5e-07"],
    [0.00012, "0.00012"],
    [123456.789, "123456.789"],
    [1.5e300, "1.5e+300"],
  ])("%s -> %s", (v, s) => {
    expect(pyFloat(v)).toBe(s);
  });
});

describe("round trip", () => {
  it("has fixtures", () => {
    expect(fixtures.length).toBeGreaterThan(0);
  });
  it.each(fixtures.map((f): [string, typeof f] => [f.name, f]))("%s is byte-identical", (_n: string, f: { model_text: string }) => {
    expect(dumps(loads(f.model_text))).toBe(f.model_text);
  });
  it("newModel dumps like Python", () => {
    const text = dumps(newModel());
    expect(text).toContain('"pillars": [],');
    expect(text).toContain('"junction_optouts": []\n}');
    expect(text.endsWith("}\n")).toBe(true);
  });
});

describe("dumps", () => {
  it("float fields keep a decimal point", () => {
    const m = twoPillarModel();
    m.pillars[0].x = 14;
    const text = dumps(m);
    expect(text).toContain('"x": 14.0');
    expect(text).toContain('"version": 1,');
    expect(text).toContain('"max_iterations": 200000,');
  });
});

describe("validate", () => {
  const bad = (mutate: (m: any) => void, message: string) => {
    const m = twoPillarModel();
    mutate(m);
    let err: unknown;
    try {
      validate(m);
    } catch (e) {
      err = e;
    }
    expect(err).toBeInstanceOf(ModelError);
    expect((err as Error).message).toBe(message);
  };

  it("accepts a good model", () => {
    expect(() => validate(twoPillarModel())).not.toThrow();
  });
  it("wrong format", () => bad((m) => (m.format = "nope"), "Not a gaudi-chains model file"));
  it("version 2", () =>
    bad((m) => (m.version = 2), "Unsupported model version 2; this tool reads version 1"));
  it("missing version", () => bad((m) => delete m.version, "The model file has no version"));
  it("missing key", () => bad((m) => delete m.pillars, "The model file is missing 'pillars'"));
  it("unknown pillar", () =>
    bad((m) => (m.chains[0].end = { pillar: "P9" }), "Chain 'A' end references unknown pillar 'P9'"));
  it("unknown chain", () =>
    bad(
      (m) => (m.chains[0].end = { chain: "Z", at: 0.5 }),
      "Chain 'A' end references unknown chain 'Z'",
    ));
  it("duplicate id", () =>
    bad((m) => m.pillars.push({ id: "P1", x: 1, y: 1, z: 0 }), "Duplicate id 'P1' in pillars"));
  it("slack < 1.0", () =>
    bad((m) => (m.chains[0].slack_ratio = 0.9), "Chain 'A' slack_ratio must be >= 1.0, got 0.9"));
  it("at outside [0, 1]", () =>
    bad((m) => {
      m.chains.push({ id: "B", start: { pillar: "P1" }, end: { chain: "A", at: 1.5 }, slack_ratio: 1.1 });
    }, "Chain 'B' end 'at' must be within [0, 1], got 1.5"));
  it("cyclic anchoring", () =>
    bad((m) => {
      m.chains = [
        { id: "A", start: { pillar: "P1" }, end: { chain: "B", at: 0.5 }, slack_ratio: 1.1 },
        { id: "B", start: { pillar: "P2" }, end: { chain: "A", at: 0.5 }, slack_ratio: 1.1 },
      ];
    }, "Cyclic anchoring: A -> B -> A"));
  it("coinciding anchors", () =>
    bad((m) => (m.chains[0].end = { pillar: "P1" }), "Chain 'A' has coinciding anchors"));
  it("anchor naming both", () =>
    bad(
      (m) => (m.chains[0].end = { pillar: "P2", chain: "A", at: 0 }),
      "Chain 'A' end must name either a pillar or a chain",
    ));
  it("settings missing", () =>
    bad((m) => delete m.settings.link_length, "settings is missing 'link_length'"));
  it("non-positive link length", () =>
    bad((m) => (m.settings.link_length = 0), "link_length must be > 0, got 0.0"));
  it("max_iterations is an int field", () =>
    bad((m) => (m.settings.max_iterations = 0), "max_iterations must be >= 1, got 0"));
  it("non-finite number", () =>
    bad((m) => (m.pillars[0].x = "a"), "Pillar 'P1' x must be a finite number, got 'a'"));
  it("weight unknown chain", () =>
    bad(
      (m) => m.point_weights.push({ id: "W", chain: "Q", at: 0.5, magnitude: 1 }),
      "Weight 'W' references unknown chain 'Q'",
    ));
  it("opt-out unknown chain", () =>
    bad(
      (m) => m.junction_optouts.push({ chains: ["A", "Q"] }),
      "Junction opt-out must name two known chains: {'chains': ['A', 'Q']}",
    ));
});

describe("loads", () => {
  it("rejects bad JSON", () => {
    expect(() => loads("{nope")).toThrow(ModelError);
    expect(() => loads("{nope")).toThrow(/^Not valid JSON: /);
  });
});

describe("chainOrder", () => {
  it("puts hosts first", () => {
    const m = twoPillarModel();
    m.chains.unshift({ id: "B", start: { pillar: "P1" }, end: { chain: "A", at: 0.5 }, slack_ratio: 1.1 });
    expect(chainOrder(m).map((c: { id: string }) => c.id)).toEqual(["A", "B"]);
  });
});
