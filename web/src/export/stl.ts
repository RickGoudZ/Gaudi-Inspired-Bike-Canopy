import type { Shape } from "../solver/types";

const HEADER = "Gaudi builder export, metres, Z up";
type V = [number, number, number];
const sub = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const cross = (a: V, b: V): V => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a: V): V => {
  const l = Math.hypot(a[0], a[1], a[2]);
  return [a[0] / l, a[1] / l, a[2] / l];
};

/** Binary STL: a closed `sides`-gon prism around each link. Zero-length links are skipped. */
export function toStl(s: Shape, radius = 0.05, sides = 8): ArrayBuffer {
  const tris: V[][] = []; // each: [normal, p0, p1, p2]
  const push = (n: V, a: V, b: V, c: V) => tris.push([n, a, b, c]);
  for (let i = 0; i < s.links.length / 2; i++) {
    const ia = s.links[2 * i], ib = s.links[2 * i + 1];
    const A: V = [s.X[3 * ia], s.X[3 * ia + 1], s.X[3 * ia + 2]];
    const B: V = [s.X[3 * ib], s.X[3 * ib + 1], s.X[3 * ib + 2]];
    const raw = sub(B, A);
    if (Math.hypot(raw[0], raw[1], raw[2]) === 0) continue;
    const d = unit(raw);
    const h: V = Math.abs(d[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
    const u = unit(cross(d, h));
    const v = cross(d, u);
    const radial = (k: number): V => {
      const t = (2 * Math.PI * k) / sides;
      return [Math.cos(t) * u[0] + Math.sin(t) * v[0], Math.cos(t) * u[1] + Math.sin(t) * v[1], Math.cos(t) * u[2] + Math.sin(t) * v[2]];
    };
    const ring = (P: V, k: number): V => {
      const r = radial(k);
      return [P[0] + radius * r[0], P[1] + radius * r[1], P[2] + radius * r[2]];
    };
    for (let k = 0; k < sides; k++) {
      const k2 = (k + 1) % sides;
      const a0 = ring(A, k), a1 = ring(A, k2), b0 = ring(B, k), b1 = ring(B, k2);
      // outward: (u,v,d) is right-handed, so ring order k -> k+1 then +d winds counter-clockwise from outside
      const n = unit(cross(sub(a1, a0), sub(b0, a0)));
      push(n, a0, a1, b1);
      push(n, a0, b1, b0);
    }
    const neg: V = [-d[0], -d[1], -d[2]];
    for (let k = 1; k + 1 < sides; k++) {
      push(neg, ring(A, 0), ring(A, k + 1), ring(A, k)); // start cap faces -d
      push(d, ring(B, 0), ring(B, k), ring(B, k + 1)); // end cap faces +d
    }
  }
  const buf = new ArrayBuffer(84 + 50 * tris.length);
  const dv = new DataView(buf);
  for (let i = 0; i < HEADER.length; i++) dv.setUint8(i, HEADER.charCodeAt(i));
  dv.setUint32(80, tris.length, true);
  tris.forEach((t, i) => {
    let o = 84 + 50 * i;
    for (const p of t) for (const c of p) { dv.setFloat32(o, c, true); o += 4; }
  });
  return buf;
}
