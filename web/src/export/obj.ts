import type { Shape } from "../solver/types";
import { num } from "./num";

export function toObj(s: Shape): string {
  const out = ["# Gaudi builder export, metres, Z up"];
  const n = s.X.length / 3;
  for (let i = 0; i < n; i++) out.push(`v ${num(s.X[3 * i])} ${num(s.X[3 * i + 1])} ${num(s.X[3 * i + 2])}`);
  for (const [id, nodes] of Object.entries(s.chainNodes)) {
    out.push(`o ${id.replace(/[\s\x00-\x1f\x7f]/g, "_")}`);
    out.push("l " + Array.from(nodes, (k) => k + 1).join(" "));
  }
  return out.join("\n") + "\n";
}
