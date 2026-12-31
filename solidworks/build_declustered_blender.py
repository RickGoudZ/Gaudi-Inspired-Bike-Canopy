"""Copy Barca_Roof_Variations.blend, build a representation of the declustered
frame (thicker primary cross-beams CHS168.3 landing on 6 bolted concrete
baseplates; perimeter & half-arches lifted onto the cross-beam legs), and
render isometric and base close-up previews.

    blender -b "<orig.blend>" --disable-autoexec --python build_declustered_blender.py -- arches.json Barca_Roof_A_Declustered.blend declustered_frame_iso.png declustered_base_closeup.png
"""
import json
import math
import os
import sys

import bpy
import mathutils
import numpy as np


CROSS_RADIUS = 0.1683 / 2.0   # CHS168.3 thick primary cross-beams
OTHER_RADIUS = 0.1143 / 2.0   # CHS114.3 perimeter & half arches
LIFT_PERIM = 0.35             # m above baseplate for perimeter arches
LIFT_HALF = 0.60              # m above baseplate for half-arches
BLEND_TOP_Z = 1.80            # m where lifted leg smoothly rejoins original arch


def arc_basis(arc):
    A = np.array(arc["start"], float)
    M = np.array(arc["mid"], float)
    B = np.array(arc["end"], float)
    u = B - A
    u = u / np.linalg.norm(u)
    w = M - A
    v = w - np.dot(w, u) * u
    v = v / np.linalg.norm(v)
    pA = np.array([0.0, 0.0])
    pM = np.array([np.dot(M - A, u), np.dot(M - A, v)])
    pB = np.array([np.dot(B - A, u), 0.0])
    ax, ay = pA
    mx, my = pM
    bx, by = pB
    d = 2.0 * (ax * (my - by) + mx * (by - ay) + bx * (ay - my))
    ux = ((ax**2 + ay**2) * (my - by) + (mx**2 + my**2) * (by - ay) + (bx**2 + by**2) * (ay - my)) / d
    uy = ((ax**2 + ay**2) * (bx - mx) + (mx**2 + my**2) * (ax - bx) + (bx**2 + by**2) * (mx - ax)) / d
    C2 = np.array([ux, uy])
    r = float(np.linalg.norm(pA - C2))
    C3 = A + ux * u + uy * v
    thA = math.atan2(pA[1] - uy, pA[0] - ux)
    thM = math.atan2(pM[1] - uy, pM[0] - ux)
    thB = math.atan2(pB[1] - uy, pB[0] - ux)
    wrap = lambda t1, t0: (t1 - t0 + math.pi) % (2 * math.pi) - math.pi
    dM = wrap(thM, thA)
    dB = wrap(thB, thA)
    if dM * dB < 0 or abs(dM) > abs(dB):
        dB = dB - 2 * math.pi if dB > 0 else dB + 2 * math.pi
    return u, v, C3, r, thA, dB


def sample_arch_blender(arch, n_per_arc=60):
    pts = []
    for ai, arc in enumerate(arch["arcs"]):
        u, v, C3, r, thA, dB = arc_basis(arc)
        ths = np.linspace(thA, thA + dB, n_per_arc)
        if ai > 0:
            ths = ths[1:]
        for t in ths:
            sw = C3 + r * math.cos(t) * u + r * math.sin(t) * v
            pts.append(np.array([sw[0], -sw[2], sw[1]], float))
    return np.array(pts)


def point_on_poly_at_z(poly, z_target, near_xy):
    cands = []
    for i in range(len(poly) - 1):
        z0, z1 = poly[i][2], poly[i + 1][2]
        if (z0 - z_target) * (z1 - z_target) <= 0:
            t = 0.0 if abs(z1 - z0) < 1e-12 else (z_target - z0) / (z1 - z0)
            cands.append(poly[i] + t * (poly[i + 1] - poly[i]))
    return min(cands, key=lambda p: np.linalg.norm(p[:2] - near_xy))


def trim_and_blend_foot(pts, z_lift, host_poly, at_start=True):
    """Trim below z_lift at start (or end) and smoothly blend onto host_poly at z_lift."""
    if not at_start:
        return trim_and_blend_foot(pts[::-1].copy(), z_lift, host_poly, at_start=True)[::-1].copy()
    if pts[0][2] > 0.1:
        return pts
    foot_xy = pts[0][:2].copy()
    p_host = point_on_poly_at_z(host_poly, z_lift, foot_xy)

    # Trim pts up to z_lift
    p_start = point_on_poly_at_z(pts, z_lift, foot_xy)
    keep = [p_start]
    for p in pts[1:]:
        if p[2] > z_lift + 1e-4:
            keep.append(p)
        if len(keep) > 2 and p[2] > pts[-1][2] - 0.1:
            pass
    # Keep only forward progression away from foot
    # Find index where z first exceeds z_lift
    idx0 = next(i for i in range(len(pts) - 1) if pts[i][2] <= z_lift <= pts[i + 1][2])
    trimmed = np.vstack([p_start, pts[idx0 + 1:]])

    # Offset delta at z_lift, decaying smoothly to 0 at BLEND_TOP_Z
    delta = p_host - p_start
    out = trimmed.copy()
    for i in range(len(out)):
        z = out[i][2]
        if z < BLEND_TOP_Z and np.linalg.norm(out[i][:2] - foot_xy) < 3.5:
            u = np.clip((z - z_lift) / (BLEND_TOP_Z - z_lift), 0.0, 1.0)
            w = (1.0 - u) ** 2
            out[i] += w * delta
    out[0] = p_host
    return out


def make_mat(name, rgba, metallic=0.65, roughness=0.32):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    m.diffuse_color = rgba
    return m


def add_tube_curve(col, name, pts, radius, mat):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = 12
    cu.bevel_depth = radius
    cu.bevel_resolution = 8
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (float(p[0]), float(p[1]), float(p[2]), 1.0)
    ob = bpy.data.objects.new(name, cu)
    col.objects.link(ob)
    ob.data.materials.append(mat)
    return ob


def add_baseplate(col, name, xy, mat_plate, mat_bolt, mat_pad):
    x, y = xy
    # Concrete plinth pad beneath plate
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, -0.05))
    pad = bpy.context.active_object
    pad.name = name + "_Concrete"
    pad.scale = (0.58, 0.58, 0.10)
    pad.data.materials.append(mat_pad)
    for c in list(pad.users_collection):
        c.objects.unlink(pad)
    col.objects.link(pad)

    # Steel interface plate (0.42 x 0.42 x 0.025 m, top at z=0.025)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(x, y, 0.0125))
    plate = bpy.context.active_object
    plate.name = name + "_Plate"
    plate.scale = (0.42, 0.42, 0.025)
    plate.data.materials.append(mat_plate)
    for c in list(plate.users_collection):
        c.objects.unlink(plate)
    col.objects.link(plate)

    # 4 corner anchor bolts
    for bi, (dx, dy) in enumerate(((-0.15, -0.15), (0.15, -0.15), (0.15, 0.15), (-0.15, 0.15)), 1):
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.016, depth=0.055, location=(x + dx, y + dy, 0.032))
        bolt = bpy.context.active_object
        bolt.name = f"{name}_Bolt_{bi}"
        bolt.data.materials.append(mat_bolt)
        for c in list(bolt.users_collection):
            c.objects.unlink(bolt)
        col.objects.link(bolt)


def look_at(cam_ob, target):
    direction = mathutils.Vector(target) - cam_ob.location
    cam_ob.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    arches_path = os.path.abspath(args[0])
    out_blend = os.path.abspath(args[1])
    out_iso = os.path.abspath(args[2])
    out_close = os.path.abspath(args[3])

    with open(arches_path, "r") as fh:
        arches = json.load(fh)

    # Hide existing scene objects from render while keeping them in the copied .blend
    for ob in bpy.data.objects:
        if ob.type in ("MESH", "CURVE"):
            ob.hide_render = True
            ob.hide_viewport = True

    old = bpy.data.collections.get("Frame_Declustered_Concept")
    if old:
        for o in list(old.objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(old)

    col = bpy.data.collections.new("Frame_Declustered_Concept")
    bpy.context.scene.collection.children.link(col)

    mat_cross = make_mat("Steel_PrimaryCross_CHS168", (0.12, 0.28, 0.52, 1.0), metallic=0.72, roughness=0.28)
    mat_other = make_mat("Steel_SecondaryArch_CHS114", (0.68, 0.72, 0.78, 1.0), metallic=0.70, roughness=0.30)
    mat_plate = make_mat("Steel_Baseplate", (0.20, 0.22, 0.26, 1.0), metallic=0.80, roughness=0.35)
    mat_bolt = make_mat("Steel_AnchorBolt", (0.82, 0.52, 0.20, 1.0), metallic=0.85, roughness=0.25)
    mat_pad = make_mat("Concrete_Plinth", (0.76, 0.75, 0.72, 1.0), metallic=0.0, roughness=0.85)

    # Sample all arches in Blender coordinates
    sampled = [sample_arch_blender(a, 70) for a in arches]

    # Identify the 3 thick primary cross-beams
    cross_indices = [
        i for i, a in enumerate(arches)
        if a["type"].startswith("Arch 22.36") or ("6.50 m high" in a["type"] and not a["type"].startswith("Arch 22.36"))
    ]
    assert len(cross_indices) == 3

    def host_cross_for_foot(foot_xy):
        return min(
            (sampled[ci] for ci in cross_indices),
            key=lambda poly: min(np.linalg.norm(poly[0][:2] - foot_xy), np.linalg.norm(poly[-1][:2] - foot_xy)),
        )

    # Build thick primary cross-beams (landing at z=0 on the baseplates)
    for k, ci in enumerate(cross_indices, 1):
        add_tube_curve(col, f"PrimaryCross_{k}_{arches[ci]['type'][:18]}", sampled[ci], CROSS_RADIUS, mat_cross)

    # Build lifted secondary arches (perimeter at Z=0.35m, half-arches at Z=0.60m)
    for i, a in enumerate(arches):
        if i in cross_indices:
            continue
        pts = sampled[i].copy()
        is_half = "Half arch" in a["type"]
        z_lift = LIFT_HALF if is_half else LIFT_PERIM

        # Lift start if it is a ground foot
        if pts[0][2] < 0.1:
            pts = trim_and_blend_foot(pts, z_lift, host_cross_for_foot(pts[0][:2]), at_start=True)
        # Lift end if it is a ground foot
        if pts[-1][2] < 0.1:
            pts = trim_and_blend_foot(pts, z_lift, host_cross_for_foot(pts[-1][:2]), at_start=False)

        prefix = "HalfArch_Lifted" if is_half else "PerimArch_Lifted"
        add_tube_curve(col, f"{prefix}_{i:02d}", pts, OTHER_RADIUS, mat_other)

    # Build 6 concrete interface baseplates + bolts
    bases = [(-5, -10), (5, -10), (-5, 0), (5, 0), (-5, 10), (5, 10)]
    for bi, xy in enumerate(bases, 1):
        add_baseplate(col, f"Base_{bi}", xy, mat_plate, mat_bolt, mat_pad)

    # Ground plane for visual grounding (subtle light studio floor)
    bpy.ops.mesh.primitive_plane_add(size=40.0, location=(0.0, 0.0, -0.10))
    floor = bpy.context.active_object
    floor.name = "Studio_Ground"
    floor.data.materials.append(make_mat("Studio_Floor", (0.94, 0.95, 0.96, 1.0), metallic=0.0, roughness=0.90))
    for c in list(floor.users_collection):
        c.objects.unlink(floor)
    col.objects.link(floor)

    # Save the copied .blend
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)

    # Setup clean white studio lighting + Cycles CPU rendering
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.image_settings.file_format = "PNG"

    world = scene.world or bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.97, 0.98, 0.99, 1.0)
    bg.inputs[1].default_value = 1.2

    # Key sun light
    sun_data = bpy.data.lights.new("KeySun", type="SUN")
    sun_data.energy = 3.0
    sun_data.angle = math.radians(8.0)
    sun = bpy.data.objects.new("KeySun", sun_data)
    sun.rotation_euler = (math.radians(48), math.radians(15), math.radians(-35))
    col.objects.link(sun)

    cam_ob = bpy.data.objects.get("Camera")
    if cam_ob is None:
        cam_data = bpy.data.cameras.new("Camera")
        cam_ob = bpy.data.objects.new("Camera", cam_data)
        col.objects.link(cam_ob)
    scene.camera = cam_ob

    # 1. Isometric full frame render
    cam_ob.location = (18.5, -19.5, 13.5)
    cam_ob.data.lens = 35.0
    look_at(cam_ob, (0.0, 0.0, 2.6))
    scene.render.filepath = out_iso
    bpy.ops.render.render(write_still=True)

    # 2. NE corner base close-up (showing thick cross-beam on bolted plate + lifted secondary legs)
    cam_ob.location = (7.2, 12.1, 1.45)
    cam_ob.data.lens = 42.0
    look_at(cam_ob, (4.75, 9.55, 0.42))
    scene.render.filepath = out_close
    bpy.ops.render.render(write_still=True)

    print(f"Saved copy: {out_blend}")
    print(f"Rendered: {out_iso} & {out_close}")


if __name__ == "__main__":
    main()
