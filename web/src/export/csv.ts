import type { Shape } from "../solver/types";
import { num } from "./num";

/** RFC 4180 quoting, plus a leading ' on text that a spreadsheet would run as a formula. */
export function csvField(v: string): string {
  if (/^[=+\-@\t\r]/.test(v)) v = "'" + v;
  return /[",\r\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
}

export function toCsv(s: Shape): { nodes: string; links: string } {
  const key = (a: number, b: number) => (a < b ? `${a},${b}` : `${b},${a}`);
  const chainOf = new Map<string, string>();
  for (const [id, nodes] of Object.entries(s.chainNodes)) {
    for (let i = 0; i + 1 < nodes.length; i++) {
      const k = key(nodes[i], nodes[i + 1]);
      if (!chainOf.has(k)) chainOf.set(k, id);
    }
  }
  let nodes = "id,x,y,z\n";
  for (let i = 0; i < s.X.length / 3; i++) nodes += `${i},${num(s.X[3 * i])},${num(s.X[3 * i + 1])},${num(s.X[3 * i + 2])}\n`;
  let links = "id,a,b,chain,tension\n";
  for (let i = 0; i < s.links.length / 2; i++) {
    const a = s.links[2 * i], b = s.links[2 * i + 1];
    links += `${i},${a},${b},${csvField(chainOf.get(key(a, b)) ?? "")},${num(s.tension[i])}\n`;
  }
  return { nodes, links };
}
