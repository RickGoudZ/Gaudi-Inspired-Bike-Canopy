import {
  BufferAttribute, BufferGeometry, CircleGeometry, ConeGeometry, CylinderGeometry, DoubleSide, Float32BufferAttribute,
  Group, Line, LineBasicMaterial, LineDashedMaterial, LineSegments, Mesh, MeshBasicMaterial, RingGeometry,
  SphereGeometry, Vector3,
} from "three";
import type { Model, Shape } from "../solver/types";
import { forceColor } from "./colors";

export const PILLAR_RADIUS = 0.15;
export const GRID_STEP = 0.5;

export function buildSite(site: { x: number; y: number }): Line {
  const pts = [0, 0, 0, site.x, 0, 0, site.x, site.y, 0, 0, site.y, 0, 0, 0, 0];
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(pts, 3));
  const l = new Line(g, new LineDashedMaterial({ color: 0x555555, dashSize: 0.4, gapSize: 0.2 }));
  l.computeLineDistances();
  return l;
}

export const MAX_GRID_LINES = 400;

/** Grid spacing: 0.5 m, coarsened in steps of 0.5 m so no axis gets more than MAX_GRID_LINES lines. */
export function gridStep(site: { x: number; y: number }): number {
  const longest = Math.max(site.x, site.y);
  if (!(longest > 0) || !Number.isFinite(longest)) return GRID_STEP;
  const needed = longest / (MAX_GRID_LINES - 1);
  return Math.max(GRID_STEP, Math.ceil(needed / GRID_STEP - 1e-9) * GRID_STEP);
}

export function buildGrid(site: { x: number; y: number }): LineSegments {
  const pts: number[] = [];
  const step = gridStep(site);
  for (let x = 0; x <= site.x + 1e-9; x += step) pts.push(x, 0, 0, x, site.y, 0);
  for (let y = 0; y <= site.y + 1e-9; y += step) pts.push(0, y, 0, site.x, y, 0);
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(pts, 3));
  return new LineSegments(g, new LineBasicMaterial({ color: 0xe2e2e2 }));
}

/** LineSegments whose geometry is reused; recreated only when the vertex count changes. */
export class DynamicSegments {
  readonly object: LineSegments;
  private count = -1;

  constructor(material: LineBasicMaterial) {
    this.object = new LineSegments(new BufferGeometry(), material);
    this.object.frustumCulled = false;
  }

  set(positions: Float32Array, colors?: Float32Array): void {
    const g = this.object.geometry;
    if (positions.length !== this.count) {
      g.dispose();
      const ng = new BufferGeometry();
      ng.setAttribute("position", new BufferAttribute(new Float32Array(positions.length), 3));
      if (colors) ng.setAttribute("color", new BufferAttribute(new Float32Array(colors.length), 3));
      this.object.geometry = ng;
      this.count = positions.length;
    }
    const ng = this.object.geometry;
    const pa = ng.getAttribute("position") as BufferAttribute;
    (pa.array as Float32Array).set(positions);
    pa.needsUpdate = true;
    if (colors) {
      const ca = ng.getAttribute("color") as BufferAttribute;
      (ca.array as Float32Array).set(colors);
      ca.needsUpdate = true;
    }
    ng.setDrawRange(0, positions.length / 3);
    ng.computeBoundingSphere();
  }
}

/** Link endpoints for a shape, with colours (taut red, force ramp when requested). */
export function shapeSegments(
  shape: Shape, force: boolean, baseColor: [number, number, number],
): { positions: Float32Array; colors: Float32Array; maxTension: number } {
  const m = shape.links.length / 2;
  const positions = new Float32Array(m * 6);
  const colors = new Float32Array(m * 6);
  let maxT = 0;
  for (let i = 0; i < m; i++) if (shape.tension[i] > maxT) maxT = shape.tension[i];
  const taut = new Set<number>();
  for (const id of shape.taut) {
    const ids = shape.chainNodes[id];
    if (!ids) continue;
    const s = new Set<number>(ids);
    for (let i = 0; i < m; i++) if (s.has(shape.links[2 * i]) && s.has(shape.links[2 * i + 1])) taut.add(i);
  }
  const red: [number, number, number] = [0xdd / 255, 0x33 / 255, 0x33 / 255];
  for (let i = 0; i < m; i++) {
    const a = shape.links[2 * i], b = shape.links[2 * i + 1];
    for (let k = 0; k < 3; k++) {
      positions[6 * i + k] = shape.X[3 * a + k];
      positions[6 * i + 3 + k] = shape.X[3 * b + k];
    }
    const c = taut.has(i) ? red : force ? forceColor(shape.tension[i], maxT) : baseColor;
    for (let v = 0; v < 2; v++) for (let k = 0; k < 3; k++) colors[6 * i + 3 * v + k] = c[k];
  }
  return { positions, colors, maxTension: maxT };
}

type P3 = [number, number, number];

/** Straight preview endpoints per chain, resolved through chain-to-chain anchors. */
export function previewEnds(m: Model): Map<string, [P3, P3]> {
  const pill = new Map(m.pillars.map((p) => [p.id, p]));
  const chains = new Map(m.chains.map((c) => [c.id, c]));
  const out = new Map<string, [P3, P3]>();
  const resolve = (a: Model["chains"][number]["start"], depth: number): P3 => {
    if ("pillar" in a) {
      const p = pill.get(a.pillar);
      return p ? [p.x, p.y, p.z] : [0, 0, 0];
    }
    const c = chains.get(a.chain);
    if (!c || depth > 8) return [0, 0, 0];
    const s = resolve(c.start, depth + 1), e = resolve(c.end, depth + 1);
    return [0, 1, 2].map((k) => s[k] + (e[k] - s[k]) * a.at) as P3;
  };
  for (const c of m.chains) out.set(c.id, [resolve(c.start, 0), resolve(c.end, 0)]);
  return out;
}

export function previewPositions(m: Model): Float32Array {
  const ends = previewEnds(m);
  const out = new Float32Array(ends.size * 6);
  let i = 0;
  for (const [a, b] of ends.values()) out.set([...a, ...b], 6 * i++);
  return out;
}

export function highestNode(shape: Shape, chain: string): number | null {
  const ids = shape.chainNodes[chain];
  if (!ids || ids.length === 0) return null;
  let best = ids[0];
  for (const n of ids) if (shape.X[3 * n + 2] > shape.X[3 * best + 2]) best = n;
  return best;
}

/** Plan-view crossing of two chains' straight preview lines (no shape yet). */
export function previewCrossing(m: Model, a: string, b: string): Vector3 | null {
  const ends = previewEnds(m);
  const ea = ends.get(a), eb = ends.get(b);
  if (!ea || !eb) return null;
  const [p, q] = ea, [u, v] = eb;
  const rx = q[0] - p[0], ry = q[1] - p[1], sx = v[0] - u[0], sy = v[1] - u[1];
  const den = rx * sy - ry * sx;
  if (Math.abs(den) < 1e-12) return null;
  const t = ((u[0] - p[0]) * sy - (u[1] - p[1]) * sx) / den;
  const s = ((u[0] - p[0]) * ry - (u[1] - p[1]) * rx) / den;
  if (t < 0 || t > 1 || s < 0 || s > 1) return null;
  return new Vector3(p[0] + t * rx, p[1] + t * ry, p[2] + t * (q[2] - p[2]));
}

// Shared geometry and materials for the markers.
export const geo = {
  pillar: (h: number) => {
    const g = new CylinderGeometry(PILLAR_RADIUS, PILLAR_RADIUS, h, 12);
    g.rotateX(Math.PI / 2); // axis along Z
    g.translate(0, 0, h / 2);
    return g;
  },
  sphere: new SphereGeometry(PILLAR_RADIUS * 1.2, 12, 8),
  crown: new SphereGeometry(0.18, 12, 8),
  junctionFilled: new CircleGeometry(0.16, 20),
  junctionHollow: new RingGeometry(0.12, 0.18, 20),
  weight: (() => {
    const g = new ConeGeometry(0.2, 0.5, 14);
    g.rotateX(-Math.PI / 2); // tip down
    g.translate(0, 0, 0.25); // tip at origin
    return g;
  })(),
};
export const mat = {
  pillar: new MeshBasicMaterial({ color: 0x666666, side: DoubleSide }),
  pillarTop: new MeshBasicMaterial({ color: 0x333333, side: DoubleSide }),
  crown: new MeshBasicMaterial({ color: 0x2a9d8f, side: DoubleSide }),
  junction: new MeshBasicMaterial({ color: 0x111111, side: DoubleSide }),
  weight: new MeshBasicMaterial({ color: 0xe08a00, side: DoubleSide }),
};

export function clearGroup(g: Group): void {
  for (const c of [...g.children]) {
    g.remove(c);
    const m = c as Mesh;
    // Geometry for pillars is per-instance; shared ones are module constants and must not be disposed.
    if ((m.userData as { ownGeometry?: boolean }).ownGeometry) m.geometry.dispose();
  }
}
