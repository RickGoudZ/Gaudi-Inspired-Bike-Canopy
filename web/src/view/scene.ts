import {
  BufferGeometry, Color, Group, Line, LineBasicMaterial, LineDashedMaterial, Mesh, PerspectiveCamera, Plane, Raycaster, Scene, Vector2, Vector3, WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Store } from "../editor/store";
import type { Frame } from "../solver/session";
import type { Model } from "../solver/types";
import { PlanCamera, makeCamera3d, viewRects } from "./cameras";
import type { Layout, Rect } from "./cameras";
import { isOptedOut } from "./junctions";
import {
  DynamicSegments, buildGrid, buildSite, clearGroup, geo, highestNode, mat, previewCrossing, previewEnds,
  previewPositions, shapeSegments,
} from "./layers";

export type Hit =
  | { kind: "pillar"; id: string }
  | { kind: "chain"; id: string; at: number }
  | { kind: "crown"; chain: string }
  | { kind: "weight"; id: string }
  | { kind: "junction"; pairs: [string, string][] };

type ShapeMode = "inverted" | "hanging" | "both";
type ViewName = "plan" | "3d";
type ViewHit = { name: ViewName; rect: Rect; x: number; y: number };

interface Marker {
  hit: Hit;
  a: Vector3; // local (shape-group) point
  b?: Vector3; // second point makes it a vertical segment (pillars)
  radius: number; // px
}

const PICK_PX = 8;
const MARKER_PX = 12;

export class View {
  private renderer = new WebGLRenderer({ antialias: true });
  private scene = new Scene();
  private plan = new PlanCamera();
  private cam3d: PerspectiveCamera;
  private controls: OrbitControls;
  private layout: Layout = "split";
  private shapeMode: ShapeMode = "inverted";
  private force = false;
  private frame: Frame | null = null;
  private width = 1;
  private height = 1;
  private raf = 0;
  private fitted = false;
  private siteKey = "";

  private staticGroup = new Group();
  private shapeGroup = new Group(); // scale.z = -1 for the hanging drawing
  private pillarGroup = new Group();
  private markerGroup = new Group();
  private chains: DynamicSegments;
  private ghost: DynamicSegments;
  private markers: Marker[] = [];
  private pill = document.createElement("div");
  private tip = document.createElement("div");
  private raycaster = new Raycaster();
  private linkIndex: { shape: unknown; map: Map<string, { chain: string; k: number }> } | null = null;
  private panning: { x: number; y: number } | null = null;
  private unsub: () => void;
  private ro: ResizeObserver;
  private orbitAllowed = true;
  private rubber: Line | null = null;
  private listeners: [string, EventListener | EventListenerOrEventListenerObject | ((e: never) => void), (boolean | AddEventListenerOptions)?][] = [];
  private onControlsChange = (): void => this.requestRender();

  constructor(private container: HTMLElement, private store: Store) {
    const site = store.model.settings.site;
    this.cam3d = makeCamera3d(site);
    const canvas = this.renderer.domElement;
    canvas.style.display = "block";
    canvas.style.touchAction = "none";
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setScissorTest(true);
    if (getComputedStyle(container).position === "static") container.style.position = "relative";
    canvas.style.position = "absolute";
    canvas.style.inset = "0";
    container.appendChild(canvas);

    Object.assign(this.pill.style, {
      position: "absolute", top: "8px", left: "8px", padding: "3px 10px", borderRadius: "12px",
      background: "rgba(255,255,255,0.9)", border: "1px solid #bbb", font: "12px system-ui, sans-serif",
      pointerEvents: "none",
    });
    Object.assign(this.tip.style, {
      position: "absolute", padding: "2px 6px", background: "#222", color: "#fff",
      font: "11px system-ui, sans-serif", borderRadius: "3px", pointerEvents: "none", display: "none",
    });
    container.append(this.pill, this.tip);

    this.chains = new DynamicSegments(new LineBasicMaterial({ vertexColors: true }));
    this.ghost = new DynamicSegments(new LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.45 }));
    this.ghost.object.scale.z = -1;
    this.ghost.object.visible = false;
    this.shapeGroup.add(this.pillarGroup, this.chains.object, this.markerGroup);
    this.scene.add(this.staticGroup, this.shapeGroup, this.ghost.object);
    this.scene.background = new Color(0xffffff);

    // Registered before OrbitControls so `enabled` is decided first; the controls serve the 3D view only.
    const gate = (e: MouseEvent | WheelEvent) => {
      this.controls.enabled = this.orbitAllowed && this.viewAt(e.clientX, e.clientY)?.name === "3d";
    };
    const onLeave = () => this.hideTip();
    this.listeners = [
      ["pointerdown", gate, true], ["pointermove", gate, true], ["wheel", gate, true],
    ];
    this.controls = new OrbitControls(this.cam3d, canvas);
    this.controls.target.set(site.x / 2, site.y / 2, 0);
    this.controls.update();
    this.controls.addEventListener("change", this.onControlsChange);
    this.listeners.push(
      ["wheel", this.onWheel, { passive: false }], ["pointerdown", this.onDown], ["pointermove", this.onMove],
      ["pointerup", this.onUp], ["pointerleave", onLeave],
    );
    for (const [t, f, o] of this.listeners) canvas.addEventListener(t, f as EventListener, o);

    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(container);
    window.addEventListener("resize", this.resize);

    this.unsub = store.subscribe((m) => this.onModel(m));
    this.onModel(store.model);
    this.resize();
  }

  dispose(): void {
    this.unsub();
    cancelAnimationFrame(this.raf);
    this.controls.removeEventListener("change", this.onControlsChange);
    this.controls.dispose();
    for (const [t, f, o] of this.listeners) this.renderer.domElement.removeEventListener(t, f as EventListener, o);
    this.listeners = [];
    this.ro.disconnect();
    window.removeEventListener("resize", this.resize);
    this.renderer.domElement.remove();
    this.pill.remove();
    this.tip.remove();
    this.renderer.dispose();
  }

  /** Which view the point is over, or null. */
  viewNameAt(clientX: number, clientY: number): ViewName | null {
    return this.viewAt(clientX, clientY)?.name ?? null;
  }

  /** Dashed line from `from` to `to` (world coordinates) while drawing a chain; null clears it. */
  setRubberBand(from: [number, number, number] | null, to?: [number, number, number]): void {
    if (!this.rubber) {
      this.rubber = new Line(new BufferGeometry(), new LineDashedMaterial({ color: 0x444444, dashSize: 0.2, gapSize: 0.1 }));
      this.rubber.frustumCulled = false;
      this.scene.add(this.rubber);
    }
    this.rubber.visible = from !== null && to !== undefined;
    if (from && to) {
      this.rubber.geometry.setFromPoints([new Vector3(...from), new Vector3(...to)]);
      this.rubber.computeLineDistances();
    }
    this.requestRender();
  }

  /** Task 9 turns this off while it drags a pillar in the 3D view. */
  setOrbitEnabled(on: boolean): void {
    this.orbitAllowed = on;
    if (!on) this.controls.enabled = false;
  }

  private hideTip(): void {
    this.tip.style.display = "none";
  }

  setLayout(l: Layout): void {
    this.layout = l;
    this.resize();
  }

  setShapeMode(m: ShapeMode): void {
    this.shapeMode = m;
    this.shapeGroup.scale.z = m === "hanging" ? -1 : 1;
    this.ghost.object.visible = m === "both";
    this.refresh();
  }

  setForceLayer(on: boolean): void {
    this.force = on;
    if (!on) this.hideTip();
    this.refresh();
  }

  showFrame(f: Frame): void {
    this.frame = f;
    const it = f.status ? ` · ${f.status.iterations} it` : "";
    this.pill.textContent = (f.draft ? "draft" : f.state) + it;
    this.refresh();
  }

  // --- model-driven layers -------------------------------------------------

  private onModel(m: Model): void {
    const site = m.settings.site;
    const key = `${site.x},${site.y}`;
    if (key !== this.siteKey) {
      this.siteKey = key;
      clearGroup(this.staticGroup);
      const grid = buildGrid(site), border = buildSite(site);
      grid.userData.ownGeometry = true;
      border.userData.ownGeometry = true;
      this.staticGroup.add(grid, border);
    }
    clearGroup(this.pillarGroup);
    for (const p of m.pillars) {
      const stem = new Mesh(geo.pillar(Math.max(p.z, 1e-3)), mat.pillar);
      stem.userData.ownGeometry = true;
      stem.position.set(p.x, p.y, 0);
      const top = new Mesh(geo.sphere, mat.pillarTop);
      top.position.set(p.x, p.y, p.z);
      this.pillarGroup.add(stem, top);
    }
    this.refresh();
  }

  /** Rebuild everything that depends on the model or the latest frame. */
  private refresh(): void {
    const m = this.store.model;
    const shape = this.frame?.shape ?? null;
    this.markers = m.pillars.map((p) => ({
      hit: { kind: "pillar", id: p.id }, a: new Vector3(p.x, p.y, 0), b: new Vector3(p.x, p.y, p.z), radius: 10,
    }));

    if (shape) {
      const s = shapeSegments(shape, this.force, [0.15, 0.15, 0.15]);
      this.chains.set(s.positions, s.colors);
      if (this.shapeMode === "both") this.ghost.set(s.positions, new Float32Array(s.colors.length).fill(0.67));
    } else {
      const pos = previewPositions(m);
      const col = new Float32Array(pos.length).fill(0.45);
      this.chains.set(pos, col);
      if (this.shapeMode === "both") this.ghost.set(pos, new Float32Array(pos.length).fill(0.67));
    }

    clearGroup(this.markerGroup);
    const place = (obj: Mesh, p: Vector3) => {
      obj.position.copy(p);
      this.markerGroup.add(obj);
    };
    const ends = previewEnds(m);
    const nodePos = (chain: string, at: number): Vector3 | null => {
      const ids = shape?.chainNodes[chain];
      if (shape && ids && ids.length > 0) {
        const n = ids[Math.round(at * (ids.length - 1))];
        return new Vector3(shape.X[3 * n], shape.X[3 * n + 1], shape.X[3 * n + 2]);
      }
      const e = ends.get(chain);
      if (!e) return null;
      return new Vector3(...e[0]).lerp(new Vector3(...e[1]), at);
    };

    for (const w of m.point_weights) {
      const p = nodePos(w.chain, w.at);
      if (!p) continue;
      place(new Mesh(geo.weight, mat.weight), p);
      this.markers.push({ hit: { kind: "weight", id: w.id }, a: p, radius: MARKER_PX });
    }

    if (shape) {
      for (const c of m.chains) {
        const n = highestNode(shape, c.id);
        if (n === null) continue;
        const p = new Vector3(shape.X[3 * n], shape.X[3 * n + 1], shape.X[3 * n + 2]);
        place(new Mesh(geo.crown, mat.crown), p);
        this.markers.push({ hit: { kind: "crown", chain: c.id }, a: p, radius: MARKER_PX });
      }
      for (const j of shape.junctions) {
        const p = new Vector3(shape.X[3 * j.node], shape.X[3 * j.node + 1], shape.X[3 * j.node + 2]);
        const hollow = isOptedOut(j.pairs, m.junction_optouts);
        place(new Mesh(hollow ? geo.junctionHollow : geo.junctionFilled, mat.junction), p);
        this.markers.push({ hit: { kind: "junction", pairs: j.pairs }, a: p, radius: MARKER_PX });
      }
    } else {
      // No shape yet: show opted-out crossings from the straight preview lines.
      for (const o of m.junction_optouts) {
        const p = previewCrossing(m, o.chains[0], o.chains[1]);
        if (!p) continue;
        place(new Mesh(geo.junctionHollow, mat.junction), p);
        this.markers.push({ hit: { kind: "junction", pairs: [[o.chains[0], o.chains[1]]] }, a: p, radius: MARKER_PX });
      }
    }
    this.requestRender();
  }

  // --- layout and rendering ------------------------------------------------

  private resize = (): void => {
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.width = w;
    this.height = h;
    this.renderer.setSize(w, h, false);
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    const r = viewRects(this.layout, w, h);
    if (r.plan) {
      this.plan.setAspect(r.plan.w / r.plan.h);
      if (!this.fitted) {
        this.plan.fit(this.store.model.settings.site, 1);
        this.fitted = true;
      }
    }
    if (r.three) {
      this.cam3d.aspect = r.three.w / r.three.h;
      this.cam3d.updateProjectionMatrix();
    }
    this.requestRender();
  };

  private requestRender(): void {
    if (this.raf) return;
    this.raf = requestAnimationFrame(() => {
      this.raf = 0;
      this.render();
    });
  }

  private render(): void {
    const r = viewRects(this.layout, this.width, this.height);
    this.renderer.setScissor(0, 0, this.width, this.height);
    this.renderer.setViewport(0, 0, this.width, this.height);
    this.renderer.setClearColor(0xffffff);
    this.renderer.clear();
    const draw = (rect: Rect | null, cam: PlanCamera["camera"] | PerspectiveCamera) => {
      if (!rect) return;
      const y = this.height - rect.y - rect.h; // GL origin is bottom-left
      this.renderer.setViewport(rect.x, y, rect.w, rect.h);
      this.renderer.setScissor(rect.x, y, rect.w, rect.h);
      this.renderer.render(this.scene, cam);
    };
    draw(r.plan, this.plan.camera);
    draw(r.three, this.cam3d);
  }

  // --- interaction -----------------------------------------------------------

  private viewAt(clientX: number, clientY: number): ViewHit | null {
    const b = this.renderer.domElement.getBoundingClientRect();
    const x = clientX - b.left, y = clientY - b.top;
    const r = viewRects(this.layout, this.width, this.height);
    for (const [name, rect] of [["plan", r.plan], ["3d", r.three]] as const) {
      if (rect && x >= rect.x && x < rect.x + rect.w && y >= rect.y && y < rect.y + rect.h) {
        return { name, rect, x: x - rect.x, y: y - rect.y };
      }
    }
    return null;
  }

  private cameraFor(name: ViewName): PlanCamera["camera"] | PerspectiveCamera {
    return name === "plan" ? this.plan.camera : this.cam3d;
  }

  private setRay(v: ViewHit): void {
    const ndc = new Vector2((v.x / v.rect.w) * 2 - 1, -(v.y / v.rect.h) * 2 + 1);
    this.raycaster.setFromCamera(ndc, this.cameraFor(v.name));
  }

  groundPoint(clientX: number, clientY: number): { x: number; y: number } | null {
    const v = this.viewAt(clientX, clientY);
    if (!v) return null;
    this.scene.updateMatrixWorld(true);
    this.setRay(v);
    const p = this.raycaster.ray.intersectPlane(new Plane(new Vector3(0, 0, 1), 0), new Vector3());
    return p ? { x: p.x, y: p.y } : null;
  }

  /** World-space size of one screen pixel at the model (for line picking). */
  private worldPerPx(v: ViewHit): number {
    if (v.name === "plan") return this.plan.metresPerPx(v.rect.h);
    const d = this.cam3d.position.distanceTo(this.controls.target);
    return (2 * d * Math.tan((this.cam3d.fov * Math.PI) / 360)) / v.rect.h;
  }

  private project(p: Vector3, v: ViewHit): Vector2 | null {
    const w = this.shapeGroup.localToWorld(p.clone()).project(this.cameraFor(v.name));
    if (w.z < -1 || w.z > 1) return null;
    return new Vector2(((w.x + 1) / 2) * v.rect.w, ((1 - w.y) / 2) * v.rect.h);
  }

  /** Nearest chain link under the cursor: link index and the point on the line. */
  private linkAt(v: ViewHit): { link: number; point: Vector3 } | null {
    this.scene.updateMatrixWorld(true);
    this.setRay(v);
    this.raycaster.params.Line = { threshold: PICK_PX * this.worldPerPx(v) };
    const hits = this.raycaster.intersectObject(this.chains.object, false);
    if (hits.length === 0 || hits[0].index === undefined) return null;
    return { link: Math.floor(hits[0].index / 2), point: hits[0].point };
  }

  pick(clientX: number, clientY: number): Hit | null {
    const v = this.viewAt(clientX, clientY);
    if (!v) return null;
    this.scene.updateMatrixWorld(true);
    const cur = new Vector2(v.x, v.y);

    // Point-like things first, in priority order, by screen distance.
    for (const kind of ["crown", "weight", "junction", "pillar"] as const) {
      let best: Marker | null = null;
      let bestD = Infinity;
      for (const mk of this.markers) {
        if (mk.hit.kind !== kind) continue;
        const a = this.project(mk.a, v);
        if (!a) continue;
        let d = a.distanceTo(cur);
        if (mk.b) {
          const b = this.project(mk.b, v);
          if (b) d = distToSegment(cur, a, b);
        }
        if (d <= mk.radius && d < bestD) {
          best = mk;
          bestD = d;
        }
      }
      if (best) return best.hit;
    }

    const l = this.linkAt(v);
    return l ? this.chainHit(l.link, l.point) : null;
  }

  private chainHit(link: number, point: Vector3): Hit | null {
    const shape = this.frame?.shape ?? null;
    const local = this.shapeGroup.worldToLocal(point.clone());
    if (!shape) {
      const c = this.store.model.chains[link];
      if (!c) return null;
      const e = previewEnds(this.store.model).get(c.id)!;
      const a = new Vector3(...e[0]), d = new Vector3(...e[1]).sub(a);
      const t = d.lengthSq() > 0 ? Math.min(1, Math.max(0, local.sub(a).dot(d) / d.lengthSq())) : 0;
      return { kind: "chain", id: c.id, at: t };
    }
    if (this.linkIndex?.shape !== shape) {
      const map = new Map<string, { chain: string; k: number }>();
      for (const [id, ids] of Object.entries(shape.chainNodes)) {
        for (let k = 0; k + 1 < ids.length; k++) map.set(`${ids[k]},${ids[k + 1]}`, { chain: id, k });
      }
      this.linkIndex = { shape, map };
    }
    const a = shape.links[2 * link], b = shape.links[2 * link + 1];
    const found = this.linkIndex.map.get(`${a},${b}`) ?? this.linkIndex.map.get(`${b},${a}`);
    if (!found) return null;
    const ids = shape.chainNodes[found.chain];
    const dist = (n: number) =>
      local.distanceToSquared(new Vector3(shape.X[3 * n], shape.X[3 * n + 1], shape.X[3 * n + 2]));
    const idx = dist(ids[found.k]) <= dist(ids[found.k + 1]) ? found.k : found.k + 1;
    return { kind: "chain", id: found.chain, at: ids.length > 1 ? idx / (ids.length - 1) : 0 };
  }

  private onWheel = (e: WheelEvent): void => {
    const v = this.viewAt(e.clientX, e.clientY);
    if (v?.name !== "plan") return;
    e.preventDefault();
    const nx = (v.x / v.rect.w) * 2 - 1, ny = -(v.y / v.rect.h) * 2 + 1;
    this.plan.zoomAt(nx, ny, Math.exp(e.deltaY * 0.001));
    this.requestRender();
  };

  private onDown = (e: PointerEvent): void => {
    if (e.button !== 1) return;
    if (this.viewAt(e.clientX, e.clientY)?.name !== "plan") return;
    e.preventDefault();
    this.panning = { x: e.clientX, y: e.clientY };
    this.renderer.domElement.setPointerCapture(e.pointerId);
  };

  private onMove = (e: PointerEvent): void => {
    if (this.panning) {
      this.plan.panPx(e.clientX - this.panning.x, e.clientY - this.panning.y, this.height);
      this.panning = { x: e.clientX, y: e.clientY };
      this.requestRender();
      return;
    }
    if (!this.force) return;
    const v = this.viewAt(e.clientX, e.clientY);
    const shape = this.frame?.shape;
    const l = v && shape ? this.linkAt(v) : null;
    if (!l || !shape) {
      this.tip.style.display = "none";
      return;
    }
    const b = this.container.getBoundingClientRect();
    this.tip.textContent = `${shape.tension[l.link].toFixed(2)} link weights`;
    this.tip.style.left = e.clientX - b.left + 12 + "px";
    this.tip.style.top = e.clientY - b.top + 12 + "px";
    this.tip.style.display = "block";
  };

  private onUp = (e: PointerEvent): void => {
    if (e.button === 1) this.panning = null;
  };
}

function distToSegment(p: Vector2, a: Vector2, b: Vector2): number {
  const ab = b.clone().sub(a);
  const len2 = ab.lengthSq();
  const t = len2 === 0 ? 0 : Math.min(1, Math.max(0, p.clone().sub(a).dot(ab) / len2));
  return p.distanceTo(a.clone().add(ab.multiplyScalar(t)));
}
