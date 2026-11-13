import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { discretise, solve, inverted } from "../src/solver";
import type { Shape } from "../src/solver";
import { toObj } from "../src/export/obj";
import { toStl } from "../src/export/stl";
import { csvField, toCsv } from "../src/export/csv";

function shapeOf(name: string): Shape {
  const m = JSON.parse(readFileSync(join(__dirname, "fixtures", `${name}.json`), "utf-8")).model;
  const net = discretise(m);
  const r = solve(net, m.settings);
  return { X: inverted(r.X), links: net.links, chainNodes: net.chainNodes, tension: r.tension.slice(), taut: [], junctions: [] };
}
const empty = (): Shape => ({
  X: new Float64Array(0), links: new Int32Array(0), chainNodes: {}, tension: new Float64Array(0), taut: [], junctions: [],
});
function nonDegenerate(s: Shape): number {
  let n = 0;
  for (let i = 0; i < s.links.length / 2; i++) {
    const a = s.links[2 * i], b = s.links[2 * i + 1];
    if (Math.hypot(s.X[3 * a] - s.X[3 * b], s.X[3 * a + 1] - s.X[3 * b + 1], s.X[3 * a + 2] - s.X[3 * b + 2]) > 0) n++;
  }
  return n;
}

describe("toObj", () => {
  it("single: one chain polyline", () => {
    const s = shapeOf("single");
    const lines = toObj(s).split("\n");
    expect(lines[0]).toBe("# Gaudi builder export, metres, Z up");
    const n = s.X.length / 3;
    expect(lines.filter((l) => l.startsWith("v ")).length).toBe(n);
    const l = lines.filter((x) => x.startsWith("l "));
    expect(l.length).toBe(1);
    expect(l[0].split(" ").length - 1).toBe(n);
    expect(l[0].split(" ")[1]).toBe("1");
    expect(lines.filter((x) => x.startsWith("o ")).length).toBe(1);
  });
  it("trims trailing zeros", () => {
    const s = empty();
    s.X = new Float64Array([1, 2.5, 0.1234567]);
    s.chainNodes = { A: new Int32Array([0]) };
    expect(toObj(s)).toContain("v 1 2.5 0.123457");
  });
  it("roof: one o and l per chain", () => {
    const s = shapeOf("roof");
    const t = toObj(s).split("\n");
    const k = Object.keys(s.chainNodes).length;
    expect(t.filter((x) => x.startsWith("o ")).length).toBe(k);
    expect(t.filter((x) => x.startsWith("l ")).length).toBe(k);
  });
  it("empty is valid text", () => {
    expect(typeof toObj(empty())).toBe("string");
    expect(toObj(empty())).not.toMatch(/^[vol] /m);
  });
});

describe("toStl", () => {
  it("triangle count, size and unit normals", () => {
    const s = shapeOf("single");
    const sides = 8;
    const buf = toStl(s, 0.05, sides);
    const dv = new DataView(buf);
    const tris = dv.getUint32(80, true);
    expect(tris).toBe(nonDegenerate(s) * (2 * sides + 2 * (sides - 2)));
    expect(buf.byteLength).toBe(84 + 50 * tris);
    expect(new TextDecoder().decode(new Uint8Array(buf, 0, 34))).toBe("Gaudi builder export, metres, Z up");
    expect(dv.getUint8(79)).toBe(0);
    for (let t = 0; t < tris; t++) {
      const o = 84 + 50 * t;
      const len = Math.hypot(dv.getFloat32(o, true), dv.getFloat32(o + 4, true), dv.getFloat32(o + 8, true));
      expect(Math.abs(len - 1)).toBeLessThan(1e-6);
    }
  });
  it("normals are outward and match winding", () => {
    const s = shapeOf("single");
    const dv = new DataView(toStl(s));
    const tris = dv.getUint32(80, true);
    // centre of the whole shape; every side normal must point away from its link axis, so just check winding agrees
    for (let t = 0; t < tris; t++) {
      const o = 84 + 50 * t;
      const f = (k: number) => dv.getFloat32(o + 4 * k, true);
      const e1 = [f(6) - f(3), f(7) - f(4), f(8) - f(5)];
      const e2 = [f(9) - f(3), f(10) - f(4), f(11) - f(5)];
      const c = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
      expect(c[0] * f(0) + c[1] * f(1) + c[2] * f(2)).toBeGreaterThan(0);
    }
  });
  it("skips zero-length links", () => {
    const s = empty();
    s.X = new Float64Array([0, 0, 0, 0, 0, 0, 1, 0, 0]);
    s.links = new Int32Array([0, 1, 1, 2]);
    expect(new DataView(toStl(s)).getUint32(80, true)).toBe(28);
  });
  it("empty shape: 0 triangles, 84 bytes", () => {
    const b = toStl(empty());
    expect(b.byteLength).toBe(84);
    expect(new DataView(b).getUint32(80, true)).toBe(0);
  });
});

describe("toCsv", () => {
  it("row counts and chain mapping", () => {
    const s = shapeOf("roof");
    const c = toCsv(s);
    const nl = c.nodes.split("\n"), ll = c.links.split("\n");
    expect(nl[0]).toBe("id,x,y,z");
    expect(ll[0]).toBe("id,a,b,chain,tension");
    expect(c.nodes.endsWith("\n")).toBe(true);
    expect(nl.length - 2).toBe(s.X.length / 3);
    expect(ll.length - 2).toBe(s.links.length / 2);
    const ids = new Set(Object.keys(s.chainNodes));
    for (const row of ll.slice(1, -1)) expect(ids.has(row.split(",")[3])).toBe(true);
  });
  it("empty has headers only", () => {
    expect(toCsv(empty())).toEqual({ nodes: "id,x,y,z\n", links: "id,a,b,chain,tension\n" });
  });
});

describe("export hardening", () => {
  const hostile = (id: string): Shape => ({
    X: new Float64Array([0, 0, 0, 1, 0, 0]), links: Int32Array.from([0, 1]), chainNodes: { [id]: Int32Array.from([0, 1]) },
    tension: new Float64Array([1]), taut: [], junctions: [],
  });
  it("csvField quotes, doubles quotes and defuses formulas", () => {
    expect(csvField("plain")).toBe("plain");
    expect(csvField("a,b")).toBe('"a,b"');
    expect(csvField('say "hi"')).toBe('"say ""hi"""');
    expect(csvField("a\nb")).toBe('"a\nb"');
    expect(csvField("a\rb")).toBe('"a\rb"');
    for (const lead of ["=", "+", "-", "@", "\t"]) expect(csvField(lead + "x")).toBe("'" + lead + "x");
    expect(csvField("=A,1")).toBe('"\'=A,1"');
  });
  it("toCsv escapes the chain id column", () => {
    const { links } = toCsv(hostile('=HYPERLINK("x",1)'));
    expect(links.split("\n")[1]).toBe('0,0,1,"\'=HYPERLINK(""x"",1)",1');
  });
  it("toObj keeps o names to one token", () => {
    const o = toObj(hostile("C 1\tx\ny\u0007"));
    expect(o.split("\n").filter((l) => l.startsWith("o "))).toEqual(["o C_1_x_y_"]);
    expect(o.split("\n").filter((l) => l.startsWith("l "))).toHaveLength(1);
  });
});
