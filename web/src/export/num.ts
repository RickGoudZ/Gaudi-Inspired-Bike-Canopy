/** Up to 6 decimals, trailing zeros trimmed. */
export function num(v: number): string {
  const s = v.toFixed(6).replace(/\.?0+$/, "");
  return s === "-0" || s === "" ? "0" : s;
}
