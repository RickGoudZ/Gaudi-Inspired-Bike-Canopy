"""Infill (ADR 0006): one tiled mesh over the net's plan outline, heights a best fit to the solved nodes.

Layout: each pillar gets one big, long foot triangle per arch it carries; tile edges follow the arches;
the rest is filled with tiles of about tile_size measured on the surface, not in plan.
"""
import json
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import convex_hull_2d, delaunay_2d_cdt

NAME = "Gaudi_Infill"
NEIGHBOURS = 8  # every fit sees at least this many nodes, so sparse spots cannot spike
FOOT = 3.0  # foot triangle length, in tile sizes


def _cross(u, v):
    return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]


def _fit(query, nodes, smoothness):
    """Locally weighted plane fit: height and slope at each query point."""
    d = nodes[None, :, :2] - query[:, None, :]
    r2 = (d ** 2).sum(-1)
    k = min(NEIGHBOURS, len(nodes) - 1)
    h2 = np.maximum(smoothness ** 2, np.partition(r2, k, axis=1)[:, k])  # widen where nodes are sparse
    w = np.exp(-r2 / (2 * h2[:, None]))
    basis = np.concatenate([np.ones(d.shape[:2] + (1,)), d], axis=2)  # [1, dx, dy]
    A = np.einsum("qn,qni,qnj->qij", w, basis, basis) + 1e-9 * np.eye(3)
    rhs = np.einsum("qn,qni,n->qi", w, basis, nodes[:, 2])
    return np.linalg.solve(A, rhs[..., None])[..., 0]  # [z, dz/dx, dz/dy]


def fit(query, nodes, smoothness, chunk=256):
    return np.concatenate([_fit(query[i:i + chunk], nodes, smoothness) for i in range(0, len(query), chunk)])


def _resample(line, step):
    """Points along a 3D polyline every `step` of its own length."""
    seg = np.linalg.norm(np.diff(line, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    n = max(1, round(s[-1] / step))
    t = np.linspace(0, s[-1], n + 1)
    return np.c_[np.interp(t, s, line[:, 0]), np.interp(t, s, line[:, 1]), np.interp(t, s, line[:, 2])]


def _chains(roof):
    """Each chain's nodes in order, from the result mesh attributes."""
    names = json.loads(roof["gaudi_chains"])
    co = np.array([v.co[:] for v in roof.vertices])
    chain = np.array([a.value for a in roof.attributes["chain_id"].data])
    order = np.array([a.value for a in roof.attributes["node_index"].data])
    lines = {}
    for i, name in enumerate(names):
        ids = np.flatnonzero(chain == i)
        if len(ids) > 1:
            lines[name] = co[ids[np.argsort(order[ids])]]
    return co, lines


def _foot_rays(p, arches, hull, tol):
    """Plan angles of a foot's base corners: one triangle per arch, each centred on its arch."""
    angles = sorted(math.atan2(d[1], d[0]) for d in arches)
    for i, a in enumerate(hull):
        b, before = hull[(i + 1) % len(hull)], hull[i - 1]
        ab = b - a
        t = np.clip(np.dot(p - a, ab) / np.dot(ab, ab), 0, 1)
        if np.linalg.norm(b - p) > tol and np.linalg.norm(a + t * ab - p) < tol:  # on the outline (a corner counts as the start of its edge): the foot spans the inside only
            start = math.atan2(*(b - p)[::-1])
            end = math.atan2(*((before if t < 1e-9 else a) - p)[::-1])
            span = (end - start) % (2 * math.pi)
            rel = sorted((x - start) % (2 * math.pi) for x in angles)
            rel = [x for x in rel if x <= span + 1e-9] or [span / 2]
            mids = [(x + y) / 2 for x, y in zip(rel, rel[1:])]
            return [start + x for x in [0.0] + mids + [span]], False
    if len(angles) == 1:
        return [angles[0] - 1.0, angles[0] + 1.0], False
    gaps = [(y - x) % (2 * math.pi) for x, y in zip(angles, angles[1:] + angles[:1])]
    return [x + g / 2 for x, g in zip(angles, gaps)], True


def build(roof, pillars, chain_objs, tile_size, smoothness, collection, material):
    """Make or replace the infill object; returns it and the largest gap between surface and nodes."""
    nodes, lines = _chains(roof)
    xy = nodes[:, :2]
    # shortcut: the outline is the convex hull of the nodes, right for convex layouts; upgrade for L-shaped nets.
    hull = xy[convex_hull_2d([Vector(p) for p in xy])]
    if len(hull) < 3:
        raise ValueError("The net has no area in plan")
    if _cross(hull, np.roll(hull, -1, axis=0)).sum() < 0:
        hull = hull[::-1]
    tol = 1e-4 * max(1.0, float(np.ptp(xy, axis=0).max()))
    edge_len = np.linalg.norm(np.roll(hull, -1, axis=0) - hull, axis=1)

    # Feet: apex on the pillar, base corners at radius R, constrained so the triangles stay whole.
    points, edges, fixed_z, feet = [], [], {}, []
    for o in pillars:
        p = np.array(o.location[:])
        anchor = json.dumps({"pillar": o["gaudi_id"]})
        far = [max(lines[c["gaudi_id"]], key=lambda q: np.linalg.norm(q[:2] - p[:2]))
               for c in chain_objs if c["gaudi_id"] in lines and anchor in (c["gaudi_start"], c["gaudi_end"])]
        if not far:
            continue
        arches = [(q[:2] - p[:2]) / max(np.linalg.norm(q[:2] - p[:2]), tol) for q in far]
        reach = min(np.linalg.norm(q[:2] - p[:2]) for q in far)
        R = min(FOOT * tile_size, 0.3 * reach, 0.45 * edge_len.min())
        rays, closed = _foot_rays(p[:2], arches, hull, tol)
        apex = len(points)
        fixed_z[apex] = p[2]
        points.append(p[:2])
        base = []
        for a in rays:
            base.append(len(points))
            points.append(p[:2] + R * np.array([math.cos(a), math.sin(a)]))
        edges += [(apex, b) for b in base] + list(zip(base, base[1:] + (base[:1] if closed else [])))
        feet.append((p[:2], R))

    def free(q, gap):
        return all(np.linalg.norm(q - c) > r + gap for c, r in feet)

    # Outline, sampled about once per tile, skipping the feet.
    for a, b, n in zip(hull, np.roll(hull, -1, axis=0), np.ceil(edge_len / tile_size).astype(int)):
        points += [q for q in (a + (b - a) * t for t in np.arange(n) / n) if free(q, 0.3 * tile_size)]
    on_outline = [i for i, q in enumerate(points) if min(np.linalg.norm(q - a - np.clip(np.dot(q - a, b - a) / np.dot(b - a, b - a), 0, 1) * (b - a))
                                                         for a, b in zip(hull, np.roll(hull, -1, axis=0))) < tol]
    centre = hull.mean(0)
    on_outline.sort(key=lambda i: math.atan2(*(points[i] - centre)[::-1]))
    edges += list(zip(on_outline, on_outline[1:] + on_outline[:1]))

    # Darts: keep a candidate only if it is a tile away from every point so far; arches first, then fill.
    def spacing(q):
        slope = fit(q, nodes, smoothness)[:, 1:]
        return tile_size / np.sqrt(1 + (slope ** 2).sum(1))  # about tile_size on the slope, not in plan

    def place(candidates, factor):
        kept = []
        if not len(candidates):
            return kept
        for q, s in zip(candidates, factor * spacing(candidates)):
            # shortcut: brute-force distances, fine for thousands of tiles; add a spatial hash if it gets slow.
            if free(q, 0.5 * s) and np.min(np.linalg.norm(np.asarray(points) - q, axis=1)) > s:
                kept.append(len(points))
                points.append(q)
            else:
                kept.append(None)
        return kept

    for line in lines.values():
        kept = place(_resample(line, tile_size)[:, :2], 0.6)
        edges += [(i, j) for i, j in zip(kept, kept[1:]) if i is not None and j is not None]
    lo, hi = hull.min(0), hull.max(0)
    step = tile_size / 3
    gx, gy = np.meshgrid(np.arange(lo[0], hi[0], step), np.arange(lo[1], hi[1], step))
    grid = np.c_[gx.ravel(), gy.ravel()] + np.random.default_rng(0).uniform(-step / 3, step / 3, (gx.size, 2))
    a, b = hull, np.roll(hull, -1, axis=0)
    inside = (_cross(b - a, grid[:, None, :] - a) / np.linalg.norm(b - a, axis=1) > 0.3 * tile_size).all(1)
    place(grid[inside], 1.0)

    plan = np.array(points)
    verts, _, faces, orig, *_ = delaunay_2d_cdt([Vector(q) for q in plan], edges, [], 2, tol)
    plan = np.array([v[:] for v in verts])
    faces = np.array([f for f in faces if len(f) == 3])
    p = plan[faces]
    flip = _cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) < 0  # counter-clockwise in plan = normal up
    faces[flip] = faces[flip][:, ::-1]

    z = np.clip(fit(plan, nodes, smoothness)[:, 0], nodes[:, 2].min(), nodes[:, 2].max())  # a plane fit overshoots past the last nodes
    for i, sources in enumerate(orig):
        for s in sources:
            if s in fixed_z:
                z[i] = fixed_z[s]  # feet stand exactly on their pillar
    gap = float(np.abs(fit(xy, nodes, smoothness)[:, 0] - nodes[:, 2]).max())

    obj = bpy.data.objects.get(NAME)
    mesh = obj.data if obj else bpy.data.meshes.new(NAME)
    mesh.clear_geometry()
    mesh.from_pydata(np.c_[plan, z].tolist(), [], faces.tolist())
    mesh.update()
    mesh.materials.clear()
    mesh.materials.append(material)
    if obj is None:
        obj = bpy.data.objects.new(NAME, mesh)
        collection.objects.link(obj)
    obj["gaudi_stale"] = False
    obj["gaudi_gap"] = gap
    return obj, gap


def material():
    mat = bpy.data.materials.get(NAME) or bpy.data.materials.new(NAME)
    mat.diffuse_color = (0.85, 0.75, 0.6, 1.0)
    return mat
