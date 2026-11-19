"""Infill (ADR 0006): one smooth tiled mesh over the net's plan outline, heights a best fit to the solved nodes."""
import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import convex_hull_2d, delaunay_2d_cdt

NAME = "Gaudi_Infill"


def _outline(xy, step):
    """The plan outline, sampled at about one tile size.
    shortcut: convex hull of the nodes, equal to outer chains plus pillar lines for convex layouts; upgrade for L-shaped nets."""
    hull = xy[convex_hull_2d([Vector(p) for p in xy])]
    points = []
    for a, b in zip(hull, np.roll(hull, -1, axis=0)):
        n = max(1, int(np.ceil(np.linalg.norm(b - a) / step)))
        points.extend(a + (b - a) * t for t in np.arange(n) / n)
    return np.array(points)


def _inside(points, polygon, margin):
    """Strictly inside a counter-clockwise convex polygon, with a margin so grid points do not crowd the edge."""
    a, b = polygon, np.roll(polygon, -1, axis=0)
    edge = b - a
    length = np.linalg.norm(edge, axis=1)
    cross = edge[None, :, 0] * (points[:, None, 1] - a[None, :, 1]) - edge[None, :, 1] * (points[:, None, 0] - a[None, :, 0])
    return (cross / length > margin).all(axis=1)


def _cross(u, v):
    return u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]


def fit_heights(query, nodes, smoothness, chunk=256):
    """Locally weighted plane fit (Gaussian weights, width = smoothness): smooth, and unbiased at the edges."""
    return np.concatenate([_fit(query[i:i + chunk], nodes, smoothness) for i in range(0, len(query), chunk)])


def _fit(query, nodes, smoothness):
    d = query[:, None, :] - nodes[None, :, :2]
    w = np.exp(-(d ** 2).sum(-1) / (2 * smoothness ** 2))
    basis = np.concatenate([np.ones(d.shape[:2] + (1,)), d], axis=2)  # [1, dx, dy]
    A = np.einsum("qn,qni,qnj->qij", w, basis, basis) + 1e-9 * np.eye(3)
    rhs = np.einsum("qn,qni,n->qi", w, basis, nodes[:, 2])
    return np.linalg.solve(A, rhs[..., None])[:, 0, 0]


def build(scene, nodes, tile_size, smoothness, collection, material):
    """Make or replace the infill object; returns it and the largest gap between surface and nodes."""
    xy = nodes[:, :2]
    boundary = _outline(xy, tile_size)
    if len(boundary) < 3:
        raise ValueError("The net has no area in plan")
    if _cross(boundary, np.roll(boundary, -1, axis=0)).sum() < 0:  # shoelace: clockwise
        boundary = boundary[::-1]
    lo, hi = boundary.min(0), boundary.max(0)
    gx, gy = np.meshgrid(np.arange(lo[0], hi[0], tile_size), np.arange(lo[1], hi[1], tile_size))
    grid = np.c_[gx.ravel(), gy.ravel()]
    grid = grid[_inside(grid, boundary, 0.3 * tile_size)]
    plan = np.vstack([boundary, grid])
    n = len(boundary)
    verts, _, faces, *_ = delaunay_2d_cdt([Vector(p) for p in plan], [(i, (i + 1) % n) for i in range(n)], [], 2, 1e-6)
    plan = np.array([v[:] for v in verts])
    faces = np.array([f for f in faces if len(f) == 3])
    # Counter-clockwise in plan means the normal points up.
    p = plan[faces]
    flip = _cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) < 0
    faces[flip] = faces[flip][:, ::-1]

    z = fit_heights(plan, nodes, smoothness)
    gap = float(np.abs(fit_heights(xy, nodes, smoothness) - nodes[:, 2]).max())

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
