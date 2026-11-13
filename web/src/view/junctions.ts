// No three import: unit-testable.
export function isOptedOut(
  pairs: [string, string][], optouts: { chains: [string, string] }[],
): boolean {
  const key = (a: string, b: string) => [a, b].sort().join("\u0000");
  const set = new Set(optouts.map((o) => key(o.chains[0], o.chains[1])));
  return pairs.length > 0 && pairs.every(([a, b]) => set.has(key(a, b)));
}
