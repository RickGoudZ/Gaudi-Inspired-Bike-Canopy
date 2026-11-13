import { describe, expect, it } from "vitest";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { discretise, linkCount, snap } from "../src/solver/discretise";
import type { Model } from "../src/solver/types";

interface Fixture {
  name: string;
  model: Model;
  network: {
    n_nodes: number;
    links: [number, number][];
    chain_nodes: Record<string, number[]>;
    fixed: boolean[];
    load: number[];
    X0: number[][];
    warnings: string[];
    junctions: { node: number; chains: string[]; status: string }[];
  };
}

const dir = join(__dirname, "fixtures");
const fixtures = readdirSync(dir)
  .filter((f) => f.endsWith(".json"))
  .map((f) => JSON.parse(readFileSync(join(dir, f), "utf-8")) as Fixture);

describe("snap and linkCount", () => {
  it("rounds halves up, not to even", () => {
    expect(snap(0.5, 3)).toBe(2);
    expect(snap(0.5, 5)).toBe(3);
    expect(snap(0.5, 1)).toBe(1);
    expect(snap(0.5, 2)).toBe(1);
  });
  it("linkCount uses floor(x + .5) with a minimum of 1", () => {
    // 1.5 * 5 / 3 = 2.5 -> 3 (Python round() would give 2, but Python discretise uses snap)
    expect(linkCount(1.5, 5, 3)).toBe(3);
    expect(linkCount(1.0, 0.1, 1)).toBe(1);
  });
});

describe.each(fixtures.map((f) => [f.name, f] as const))("discretise parity: %s", (_n, fx) => {
  const net = discretise(fx.model);
  const exp = fx.network;
  it("matches node count, links, chain nodes, fixed, load", () => {
    expect(net.X0.length / 3).toBe(exp.n_nodes);
    expect(Array.from(net.links)).toEqual(exp.links.flat());
    expect(Object.keys(net.chainNodes)).toEqual(Object.keys(exp.chain_nodes));
    for (const [k, v] of Object.entries(exp.chain_nodes)) expect(Array.from(net.chainNodes[k])).toEqual(v);
    expect(Array.from(net.fixed).map(Boolean)).toEqual(exp.fixed);
    expect(Array.from(net.load)).toEqual(exp.load);
    expect(net.rest.length).toBe(exp.links.length);
  });
  it("matches X0 within 1e-9", () => {
    exp.X0.flat().forEach((v, i) => expect(Math.abs(net.X0[i] - v)).toBeLessThan(1e-9));
  });
  it("matches warnings in order", () => {
    expect(net.report.filter((e) => e.kind === "warning").map((e) => e.message)).toEqual(exp.warnings);
  });
  it("derives the same junctions from the report", () => {
    const got = net.report
      .filter((e) => e.kind === "junction")
      .map((e) => {
        const chains = e.chains as string[];
        const nodes = e.nodes as number[];
        return {
          node: net.chainNodes[chains[0]][nodes[0]],
          chains,
          status: e.opted_out ? "opted_out" : "blocked" in e ? "skipped" : "merged",
        };
      });
    expect(got).toEqual(exp.junctions);
  });
  it("owners are consistent", () => {
    expect(net.linkOwner.length).toBe(exp.links.length);
    expect(net.nodeOwner.length).toBe(exp.n_nodes);
  });
});
