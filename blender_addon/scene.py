"""Blender objects <-> model dict, and the result objects. Objects are the source of truth (DESIGN 6)."""
import json
from functools import lru_cache

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from . import columns
from .solver import ModelError, discretise, inverted, validate
from .solver.discretise import snap
from .solver.model import FORMAT, VERSION

PILLARS, CHAINS, WEIGHTS, RESULTS = "Gaudi_Pillars", "Gaudi_Chains", "Gaudi_Weights", "Gaudi_Results"
INVERTED, HANGING = "Gaudi_Inverted", "Gaudi_Hanging"
TAUT_RED = (0.9, 0.05, 0.03, 1.0)
TAUT_RADIUS = 0.04

# Last result, for warm starts and exports. Not saved: a reloaded file solves cold.
solved = {"net": None, "X": None, "tension": None}


def collection(scene, name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
    if coll.name not in {c.name for c in scene.collection.children_recursive}:
        scene.collection.children.link(coll)
    return coll


def objects_of_kind(scene, kind):
    found = [o for o in scene.objects if o.get("gaudi_kind") == kind]
    return sorted(found, key=lambda o: o.get("gaudi_order", 0))


def _new_id(scene, kind, prefix, gaudi_id):
    """(id, order) for a new object of this kind, from one scan of the scene."""
    existing = objects_of_kind(scene, kind)
    order = max((o.get("gaudi_order", 0) for o in existing), default=-1) + 1
    if gaudi_id is None:
        used = {o.get("gaudi_id") for o in existing}
        n = 1
        while f"{prefix}{n}" in used:
            n += 1
        gaudi_id = f"{prefix}{n}"
    return gaudi_id, order


def _tag(obj, kind, gaudi_id, order):
    obj["gaudi_kind"] = kind
    obj["gaudi_id"] = gaudi_id
    obj["gaudi_order"] = order


def add_pillar(scene, location, gaudi_id=None):
    """A pillar is its support point (ADR 0002); the column below it is display only."""
    gaudi_id, order = _new_id(scene, "pillar", "P", gaudi_id)
    obj = bpy.data.objects.new(f"Pillar_{gaudi_id}", None)
    obj.empty_display_type = "SPHERE"
    obj.empty_display_size = 0.2
    obj.location = location
    _tag(obj, "pillar", gaudi_id, order)
    pillars = collection(scene, PILLARS)
    pillars.objects.link(obj)
    columns.add(obj, pillars)
    return obj


def height_key(chain_obj):
    """The chain's height target: rise for node-to-node chains, else peak_height."""
    return "rise" if "rise" in chain_obj else "peak_height"


def add_chain(scene, start, end, slack_ratio, gaudi_id=None, peak_height=None, group=None, rise=None):
    gaudi_id, order = _new_id(scene, "chain", "C", gaudi_id)
    curve = bpy.data.curves.new(f"Chain_{gaudi_id}", "CURVE")
    curve.dimensions = "3D"
    curve.splines.new("POLY").points.add(1)
    obj = bpy.data.objects.new(f"Chain_{gaudi_id}", curve)
    obj.hide_render = True
    _tag(obj, "chain", gaudi_id, order)
    obj["gaudi_start"] = json.dumps(start)
    obj["gaudi_end"] = json.dumps(end)
    obj["slack_ratio"] = float(slack_ratio)
    if peak_height is not None:
        obj["peak_height"] = float(peak_height)
    if rise is not None:
        obj["rise"] = float(rise)
    if group:
        obj["group"] = group
    collection(scene, CHAINS).objects.link(obj)
    return obj


def add_weight(scene, chain, at, magnitude, gaudi_id=None):
    gaudi_id, order = _new_id(scene, "weight", "W", gaudi_id)
    obj = bpy.data.objects.new(f"Weight_{gaudi_id}", None)
    obj.empty_display_type = "SINGLE_ARROW"
    obj.empty_display_size = 0.8
    obj.rotation_euler = (3.14159265, 0.0, 0.0)  # the arrow points down, with the load
    obj.hide_render = True
    _tag(obj, "weight", gaudi_id, order)
    obj["chain"] = chain
    obj["at"] = float(at)
    obj["magnitude"] = float(magnitude)
    collection(scene, WEIGHTS).objects.link(obj)
    return obj


def _short(value):
    """Float properties are single precision; 1e-4 must not save as 9.99999975e-05."""
    return float(f"{value:.6g}")


def scene_to_model(scene):
    g = scene.gaudi
    model = {
        "format": FORMAT,
        "version": VERSION,
        "settings": {
            "link_length": _short(g.link_length),
            "strain_tolerance": _short(g.strain_tolerance),
            "residual_tolerance": _short(g.residual_tolerance),
            "max_iterations": g.max_iterations,
            "site": {"x": _short(g.site_x), "y": _short(g.site_y)},
            "clearance": {"min_height": _short(g.min_height),
                          "pillar_exclusion_radius": _short(g.pillar_exclusion_radius)},
        },
        "pillars": [],
        "chains": [],
        "point_weights": [],
        "junction_optouts": [{"chains": [c.chain_a, c.chain_b]} for c in g.crossings if c.opted_out],
    }
    if g.graded:  # ADR 0008; absent means equal links of link_length
        model["settings"]["grading"] = {"min": _short(g.link_min), "max": _short(g.link_max),
                                        "spread": _short(g.link_spread), "short_ends": g.short_ends}
    for o in objects_of_kind(scene, "pillar"):
        x, y, z = o.matrix_world.translation
        model["pillars"].append({"id": o["gaudi_id"], "x": round(x, 5), "y": round(y, 5), "z": round(z, 5)})
    for o in objects_of_kind(scene, "chain"):
        c = {"id": o["gaudi_id"], "start": json.loads(o["gaudi_start"]), "end": json.loads(o["gaudi_end"]),
             "slack_ratio": round(o["slack_ratio"], 6)}
        if "peak_height" in o:
            c["peak_height"] = _short(o["peak_height"])
        if "rise" in o:
            c["rise"] = _short(o["rise"])
        if o.get("group"):
            c["group"] = o["group"]
        if o.get("flat"):
            c["flat"] = True
        model["chains"].append(c)
    for o in objects_of_kind(scene, "weight"):
        model["point_weights"].append({"id": o["gaudi_id"], "chain": o["chain"], "at": o["at"],
                                       "magnitude": o["magnitude"]})
    return model


def model_to_scene(scene, model):
    """Replace the scene's Gaudi objects with a validated model."""
    validate(model)
    for kind in ("pillar", "chain", "weight"):
        for o in objects_of_kind(scene, kind):
            data = o.data
            bpy.data.objects.remove(o)
            if data is not None and data.users == 0:
                bpy.data.curves.remove(data)
    clear_results(scene)
    g, s = scene.gaudi, model["settings"]
    g.link_length, g.strain_tolerance = s["link_length"], s["strain_tolerance"]
    g.residual_tolerance, g.max_iterations = s["residual_tolerance"], int(s["max_iterations"])
    g.site_x, g.site_y = s["site"]["x"], s["site"]["y"]
    g.min_height = s["clearance"]["min_height"]
    g.pillar_exclusion_radius = s["clearance"]["pillar_exclusion_radius"]
    grading = s.get("grading")
    g.graded = grading is not None
    if grading:
        g.link_min, g.link_max = grading["min"], grading["max"]
        g.link_spread, g.short_ends = grading["spread"], grading["short_ends"]
    g.crossings.clear()
    for o in model["junction_optouts"]:
        c = g.crossings.add()
        c.chain_a, c.chain_b = o["chains"]
        c.opted_out = True
    for p in model["pillars"]:
        add_pillar(scene, (p["x"], p["y"], p["z"]), p["id"])
    for c in model["chains"]:
        obj = add_chain(scene, c["start"], c["end"], c["slack_ratio"], c["id"], c.get("peak_height"), c.get("group"), c.get("rise"))
        if c.get("flat"):
            obj["flat"] = True
    for w in model["point_weights"]:
        add_weight(scene, w["chain"], w["at"], w["magnitude"], w["id"])
    bpy.context.view_layer.update()
    refresh(scene)


def refresh(scene, counts=None):
    """Re-read the objects: chain previews, crossing list and snap report. Returns (model, net).

    shortcut: previews follow pillars only here (Connect, Solve, Refresh), not live; a depsgraph handler if it annoys.
    """
    columns.sync(scene, objects_of_kind(scene, "pillar"), collection(scene, PILLARS))  # before validate: a deleted pillar's column goes too
    sync_groups(scene)
    for o in objects_of_kind(scene, "chain"):  # pillar-to-pillar chains get the Flat toggle (ADR 0011)
        if "flat" not in o and all("pillar" in json.loads(o[k]) for k in ("gaudi_start", "gaudi_end")):
            o["flat"] = False
    model = scene_to_model(scene)
    validate(model)
    # Rise chains span their hosts' solved nodes, so a chain joined after a solve starts where those nodes are now.
    net = discretise(model, None if solved["net"] is None else (solved["net"], solved["X"]), counts)
    for o in objects_of_kind(scene, "chain"):
        a, b = inverted(np.array(net.ends[o["gaudi_id"]]))
        points = o.data.splines[0].points
        points[0].co = (*a, 1.0)
        points[1].co = (*b, 1.0)
    g = scene.gaudi
    previous = {frozenset((c.chain_a, c.chain_b)): c.opted_out for c in g.crossings}
    g.crossings.clear()
    for entry in net.report:
        if entry["kind"] == "junction":
            c = g.crossings.add()
            c.chain_a, c.chain_b = entry["chains"]
            c.opted_out = previous.get(frozenset(entry["chains"]), False)
    g.report_json = json.dumps(net.report)
    return model, net


def sync_groups(scene, peak=None):
    """One group entry per group name on the chains; members take the group's peak height."""
    g = scene.gaudi
    known = {x.name: x.peak_height for x in g.groups}  # one shared height per group
    known.update(peak or {})
    members = {}
    for o in objects_of_kind(scene, "chain"):
        if o.get("group"):
            members.setdefault(o["group"], []).append(o)
    g.groups.clear()
    for name, chains in members.items():
        z = known.get(name, chains[0].get(height_key(chains[0]), g.new_peak))
        entry = g.groups.add()
        entry.name = name
        entry["peak_height"] = z  # item access: no update callback while rebuilding
        for o in chains:
            o[height_key(o)] = z


@lru_cache(maxsize=8)
def parsed(text):
    """Panels redraw often; parse each stored JSON string once. Callers must not change the result."""
    return json.loads(text or "[]")


def report(scene, kind):
    return [r for r in parsed(scene.gaudi.report_json) if r["kind"] == kind]


def clear_results(scene):
    solved.update(net=None, X=None, tension=None)
    scene.gaudi.checks_json = ""
    for name in (INVERTED, HANGING, INVERTED + "_Taut", HANGING + "_Taut"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            data = obj.data
            bpy.data.objects.remove(obj)
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif data is not None:
                bpy.data.curves.remove(data)


def red_material():
    mat = bpy.data.materials.get("Gaudi_Taut") or bpy.data.materials.new("Gaudi_Taut")
    mat.diffuse_color = TAUT_RED
    if mat.node_tree is not None:
        for node in mat.node_tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                node.inputs[0].default_value = TAUT_RED
    return mat


def tube_object(scene, name, polylines, radius, material=None):
    """A bevelled curve, because bare mesh edges do not render and cannot carry a colour per chain."""
    curve = bpy.data.curves.get(name) or bpy.data.curves.new(name, "CURVE")
    curve.splines.clear()
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    for line in polylines:
        spline = curve.splines.new("POLY")
        spline.points.add(len(line) - 1)
        spline.points.foreach_set("co", np.c_[line, np.ones(len(line))].ravel())
    curve.materials.clear()
    if material is not None:
        curve.materials.append(material)
    obj = bpy.data.objects.get(name) or bpy.data.objects.new(name, curve)
    if obj.name not in collection(scene, RESULTS).objects:
        collection(scene, RESULTS).objects.link(obj)
    return obj


def _result_mesh(scene, name, positions, net, taut):
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        collection(scene, RESULTS).objects.link(obj)
    if obj.mode != "OBJECT":
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.mode_set(mode="OBJECT")
    mesh = obj.data
    mesh.clear_geometry()
    mesh.from_pydata(positions.tolist(), net.links.tolist(), [])
    mesh.update()

    chains = list(net.chain_nodes)
    index = {c: i for i, c in enumerate(chains)}
    owners = [o[0] for o in net.node_owner]  # a junction node reports its first chain
    values = {
        "chain_id": [index[c] for c, _ in owners],
        "node_index": [k for _, k in owners],
        "taut": [int(c in taut) for c, _ in owners],
    }
    for attribute, data in values.items():
        attr = mesh.attributes.get(attribute) or mesh.attributes.new(attribute, "INT", "POINT")
        attr.data.foreach_set("value", data)
    mesh["gaudi_chains"] = json.dumps(chains)
    return obj


def apply_result(scene, model, net, relaxer, checks):
    roof = inverted(relaxer.X)
    taut = set(relaxer.status.taut)
    for name, positions in ((INVERTED, roof), (HANGING, relaxer.X)):
        _result_mesh(scene, name, positions, net, taut)
        lines = [positions[ids] for chain, ids in net.chain_nodes.items() if chain in taut]
        overlay = tube_object(scene, name + "_Taut", lines, TAUT_RADIUS, red_material())
        overlay.hide_set(not lines)
        overlay.hide_render = not lines
    for o in objects_of_kind(scene, "weight"):
        ids = net.chain_nodes[o["chain"]]
        o.location = Vector(roof[ids[snap(o["at"], len(ids) - 1)]])
    old = bpy.data.objects.get("Gaudi_Infill")  # infill was removed (ADR 0007): clear what older files carry
    if old is not None:
        bpy.data.objects.remove(old)
    solved.update(net=net, X=relaxer.X.copy(), tension=relaxer.tension.copy())
    scene.gaudi.checks_json = json.dumps(checks)
    apply_display(scene)


def apply_display(scene):
    mode = scene.gaudi.display
    for name, show in ((INVERTED, mode != "HANGING"), (HANGING, mode != "INVERTED")):
        for suffix in ("", "_Taut"):
            obj = bpy.data.objects.get(name + suffix)
            if obj is None:
                continue
            obj.hide_viewport = not show
            obj.hide_render = not show or (bool(suffix) and not obj.data.splines)
    hanging = bpy.data.objects.get(HANGING)
    if hanging is not None:
        hanging.display_type = "WIRE" if mode == "BOTH" else "TEXTURED"


def selected_stations(scene, obj):
    """(chain_id, fraction) of the vertices selected in Edit Mode on a result mesh."""
    bm = bmesh.from_edit_mesh(obj.data)
    chain_layer = bm.verts.layers.int.get("chain_id")
    node_layer = bm.verts.layers.int.get("node_index")
    if chain_layer is None or node_layer is None:
        raise ModelError("This mesh has no chain data; solve again")
    chains = json.loads(obj.data["gaudi_chains"])
    links = {r["chain"]: r["links"] for r in report(scene, "chain")}
    stations = []
    for v in bm.verts:
        if v.select:
            chain = chains[v[chain_layer]]
            stations.append((chain, v[node_layer] / links[chain]))
    return stations
