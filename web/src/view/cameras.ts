import { OrthographicCamera, PerspectiveCamera } from "three";

export type Layout = "plan" | "3d" | "split";
export interface Rect { x: number; y: number; w: number; h: number }

/** Viewport rectangles in CSS px, origin top-left. Plan left, 3D right. */
export function viewRects(layout: Layout, w: number, h: number): { plan: Rect | null; three: Rect | null } {
  if (layout === "plan") return { plan: { x: 0, y: 0, w, h }, three: null };
  if (layout === "3d") return { plan: null, three: { x: 0, y: 0, w, h } };
  const half = Math.floor(w / 2);
  return { plan: { x: 0, y: 0, w: half - 1, h }, three: { x: half + 1, y: 0, w: w - half - 1, h } };
}

/** Orthographic plan camera looking down -Z, +Y up. */
export class PlanCamera {
  readonly camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
  cx = 0;
  cy = 0;
  halfH = 10; // half the visible height in metres
  aspect = 1;

  constructor() {
    this.camera.up.set(0, 1, 0);
    this.camera.position.set(0, 0, 100);
    this.camera.lookAt(0, 0, 0);
  }

  fit(site: { x: number; y: number }, margin: number): void {
    this.cx = site.x / 2;
    this.cy = site.y / 2;
    this.halfH = Math.max((site.y / 2 + margin), (site.x / 2 + margin) / this.aspect);
    this.update();
  }

  setAspect(a: number): void {
    this.aspect = a;
    this.update();
  }

  update(): void {
    const c = this.camera;
    c.left = -this.halfH * this.aspect;
    c.right = this.halfH * this.aspect;
    c.top = this.halfH;
    c.bottom = -this.halfH;
    c.position.set(this.cx, this.cy, 100);
    c.updateProjectionMatrix();
    c.updateMatrixWorld();
  }

  /** Zoom keeping the world point under (nx, ny) in [-1,1] fixed. */
  zoomAt(nx: number, ny: number, factor: number): void {
    const wx = this.cx + nx * this.halfH * this.aspect;
    const wy = this.cy + ny * this.halfH;
    this.halfH = Math.min(500, Math.max(0.5, this.halfH * factor));
    this.cx = wx - nx * this.halfH * this.aspect;
    this.cy = wy - ny * this.halfH;
    this.update();
  }

  /** Pan by a pixel delta in a viewport of height `heightPx`. */
  panPx(dx: number, dy: number, heightPx: number): void {
    const m = (2 * this.halfH) / heightPx;
    this.cx -= dx * m;
    this.cy += dy * m;
    this.update();
  }

  metresPerPx(heightPx: number): number {
    return (2 * this.halfH) / heightPx;
  }
}

/** Perspective camera, Z up. */
export function makeCamera3d(site: { x: number; y: number }): PerspectiveCamera {
  const cam = new PerspectiveCamera(45, 1, 0.1, 2000);
  cam.up.set(0, 0, 1);
  const s = Math.max(site.x, site.y);
  cam.position.set(site.x / 2 + s * 0.6, site.y / 2 - s * 0.9, s * 0.7);
  cam.lookAt(site.x / 2, site.y / 2, 0);
  return cam;
}
