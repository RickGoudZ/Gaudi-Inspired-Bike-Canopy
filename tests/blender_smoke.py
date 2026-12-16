"""End-to-end check of the installed extension. Run by: blender -b --factory-startup --python tests/blender_smoke.py -- <out_dir>"""
import json
import os
import sys
import traceback

import addon_utils
import bmesh
import bpy

MODULE = "bl_ext.user_default.gaudi_chains"
out = sys.argv[sys.argv.index("--") + 1]
os.makedirs(out, exist_ok=True)


def expect_error(call, text):
    try:
        call()
    except RuntimeError as e:
        assert text in str(e), str(e)
    else:
        raise AssertionError(f"expected an error containing {text!r}")


def select(*objects):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)


def pillars():
    return {o["gaudi_id"]: o for o in bpy.context.scene.objects if o.get("gaudi_kind") == "pillar"}


def chains():
    return {o["gaudi_id"]: o for o in bpy.context.scene.objects if o.get("gaudi_kind") == "chain"}


def add_pillar(x, y, z=0.0):
    bpy.context.scene.cursor.location = (x, y, z)
    bpy.ops.gaudi.add_pillar()


def run():
    addon_utils.enable(MODULE, default_set=False)
    scene = bpy.context.scene
    g = scene.gaudi

    for x, y in [(1, 2), (13, 2), (7, 0), (7, 12)]:
        add_pillar(x, y)
    bpy.context.view_layer.update()
    assert set(pillars()) == {"P1", "P2", "P3", "P4"}

    expect_error(lambda: bpy.ops.gaudi.connect(), "exactly two")
    select(pillars()["P1"], pillars()["P2"])
    bpy.ops.gaudi.connect()
    select(pillars()["P3"], pillars()["P4"])
    g.new_peak = 4.0
    bpy.ops.gaudi.connect()
    assert set(chains()) == {"C1", "C2"}
    assert [(c.chain_a, c.chain_b) for c in g.crossings] == [("C1", "C2")]

    bpy.ops.gaudi.solve()
    checks = json.loads(g.checks_json)
    assert checks["converged"] and not checks["taut_chains"], checks
    roof = bpy.data.objects["Gaudi_Inverted"]
    hanging = bpy.data.objects["Gaudi_Hanging"]
    assert len(roof.data.vertices) == len(hanging.data.vertices) > 0
    assert max(v.co.z for v in roof.data.vertices) > 1.0
    assert min(v.co.z for v in hanging.data.vertices) < -1.0
    for attribute in ("chain_id", "node_index", "taut"):
        assert attribute in roof.data.attributes
    print("solved", checks["iterations"], "iterations")

    # Model file round trip: save, load (which replaces everything), save again.
    first, second = os.path.join(out, "a.json"), os.path.join(out, "b.json")
    g.crossings[0].opted_out = True
    bpy.ops.gaudi.save_model(filepath=first)
    bpy.ops.gaudi.load_model(filepath=first)
    bpy.context.view_layer.update()
    bpy.ops.gaudi.save_model(filepath=second)
    assert open(first, "rb").read() == open(second, "rb").read(), "round trip changed the file"
    data = json.load(open(first))
    assert data["version"] == 1 and data["settings"]["strain_tolerance"] == 1e-4
    assert data["junction_optouts"] == [{"chains": ["C1", "C2"]}]
    assert g.crossings[0].opted_out
    g.crossings[0].opted_out = False

    with open(os.path.join(out, "bad.json"), "w") as f:
        f.write('{"format": "gaudi-chains", "version": 99}')
    expect_error(lambda: bpy.ops.gaudi.load_model(filepath=os.path.join(out, "bad.json")), "Unsupported model version")
    assert set(chains()) == {"C1", "C2"}, "a rejected file must leave the scene alone"

    # Weight at a node picked in Edit Mode, then a warm re-solve.
    bpy.ops.gaudi.solve()
    cold = json.loads(g.checks_json)["iterations"]
    roof = bpy.data.objects["Gaudi_Inverted"]
    bpy.context.view_layer.objects.active = roof
    select(roof)
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(roof.data)
    for v in bm.verts:
        v.select = False
    bm.verts.ensure_lookup_table()
    node_layer = bm.verts.layers.int["node_index"]
    target = next(v for v in bm.verts if v[node_layer] == 5)
    target.select = True
    picked = target.co.copy()
    bmesh.update_edit_mesh(roof.data)
    bpy.ops.gaudi.add_weight(magnitude=5.0)
    assert bpy.context.mode == "OBJECT"
    weights = [o for o in scene.objects if o.get("gaudi_kind") == "weight"]
    assert len(weights) == 1 and weights[0]["magnitude"] == 5.0
    checks = json.loads(g.checks_json)
    assert checks["converged"], checks
    assert checks["iterations"] < cold, (checks["iterations"], cold)
    moved = (weights[0].location - picked).length
    assert moved < 1.0, moved
    print("warm", checks["iterations"], "vs cold", cold)

    # Pillars keep their place in the inverted shape, even raised.
    pillars()["P1"].location.z = 3.0
    bpy.context.view_layer.update()
    bpy.ops.gaudi.solve()
    zs = sorted(v.co.z for v in bpy.data.objects["Gaudi_Inverted"].data.vertices)
    assert any(abs(z - 3.0) < 1e-5 for z in zs)

    # Display toggle.
    g.display = "HANGING"
    assert bpy.data.objects["Gaudi_Inverted"].hide_viewport and not bpy.data.objects["Gaudi_Hanging"].hide_viewport
    g.display = "BOTH"
    assert not bpy.data.objects["Gaudi_Inverted"].hide_viewport and bpy.data.objects["Gaudi_Hanging"].display_type == "WIRE"
    g.display = "INVERTED"

    # Exports.
    for fmt in ("OBJ", "CSV", "JSON"):
        bpy.ops.gaudi.export(filepath=os.path.join(out, "roof.xxx"), file_format=fmt)
    obj_text = open(os.path.join(out, "roof.obj")).read()
    assert obj_text.count("\no ") == 2 and "\nl " in obj_text
    assert os.path.getsize(os.path.join(out, "roof_nodes.csv")) > 0
    assert os.path.getsize(os.path.join(out, "roof_links.csv")) > 0
    assert len(json.load(open(os.path.join(out, "roof.json")))["links"]) > 0

    # Peak height: Solve sets each chain's slack so its arch top sits at the asked world Z.
    tol = 0.002  # targeted chains fit their length exactly (ADR 0009)
    chains()["C1"]["peak_height"] = 5.0
    bpy.ops.gaudi.solve()
    checks = json.loads(g.checks_json)
    assert abs(checks["peaks"]["C1"] - 5.0) <= tol and not checks["peak_misses"], (checks["peaks"], checks["converged"], checks["iterations"], checks["taut_chains"], checks["max_strain"])

    # Chain group: one peak drives every member.
    select(chains()["C1"], chains()["C2"])
    bpy.ops.gaudi.group_chains()
    assert [x.name for x in g.groups] == ["G1"]
    g.groups[0].peak_height = 4.5
    assert chains()["C1"]["peak_height"] == chains()["C2"]["peak_height"] == 4.5
    bpy.ops.gaudi.solve()
    peaks = json.loads(g.checks_json)["peaks"]
    assert abs(peaks["C1"] - 4.5) <= tol and abs(peaks["C2"] - 4.5) <= tol, peaks
    print("peaks", peaks)

    # Re-solve: A, then B, then back to A gives A's shape again.
    def roof_points():
        return [v.co.copy() for v in bpy.data.objects["Gaudi_Inverted"].data.vertices]
    first = roof_points()
    g.groups[0].peak_height = 5.0
    bpy.ops.gaudi.solve()
    assert abs(json.loads(g.checks_json)["peaks"]["C1"] - 5.0) <= tol
    g.groups[0].peak_height = 4.5
    bpy.ops.gaudi.solve()
    again = roof_points()
    assert len(again) == len(first) and max((p - q).length for p, q in zip(first, again)) < 0.01, ("revert must re-solve to A", len(first), len(again), max((p - q).length for p, q in zip(first, again)), json.loads(g.checks_json)["peaks"])

    # Chain to chain: between two chains, or two picked nodes; never a new pillar.
    count = len(pillars())
    select(chains()["C1"], chains()["C2"])
    g.new_at, g.new_peak = 0.25, 5.0
    bpy.ops.gaudi.connect_to_chain()
    roof = bpy.data.objects["Gaudi_Inverted"]
    bpy.context.view_layer.objects.active = roof
    select(roof)
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(roof.data)
    chain_layer, node_layer = bm.verts.layers.int["chain_id"], bm.verts.layers.int["node_index"]
    for v in bm.verts:
        v.select = v[node_layer] == 3 and v[chain_layer] in (0, 1)
    bmesh.update_edit_mesh(roof.data)
    bpy.ops.gaudi.connect_nodes()
    assert len(pillars()) == count, "chain-to-chain ends must not make pillars"
    hung = [o for o in chains().values() if "chain" in json.loads(o["gaudi_start"]) and "chain" in json.loads(o["gaudi_end"])]
    assert len(hung) == 2, [o["gaudi_id"] for o in hung]
    assert all("rise" in o and "peak_height" not in o for o in hung), "node-to-node chains are set by rise"
    for o in hung:
        o["rise"] = 2.0
    bpy.ops.gaudi.solve()
    checks = json.loads(g.checks_json)
    assert checks["converged"]
    for o in hung:  # height square to the chord between its two nodes
        assert abs(checks["rises"][o["gaudi_id"]] - 2.0) <= tol, checks["rises"]
    pillars()["P2"].location.z += 0.5  # a host end moves: the node chains move with it and keep their rise
    bpy.context.view_layer.update()
    bpy.ops.gaudi.solve()
    checks = json.loads(g.checks_json)
    for o in hung:
        assert abs(checks["rises"][o["gaudi_id"]] - 2.0) <= tol, checks["rises"]
    pillars()["P2"].location.z -= 0.5
    bpy.context.view_layer.update()
    # Rise 0: straight between the hosts' solved nodes and not flagged taut; small steps above that each show.
    picked = hung[1]
    picked["rise"] = 0.0
    bpy.ops.gaudi.solve()
    checks = json.loads(g.checks_json)
    assert checks["rises"][picked["gaudi_id"]] < tol and picked["gaudi_id"] not in checks["taut_chains"], checks["rises"]
    steps = []
    for r in (0.6, 0.65, 0.7):
        picked["rise"] = r
        bpy.ops.gaudi.solve()
        steps.append(json.loads(g.checks_json)["rises"][picked["gaudi_id"]])
        assert abs(steps[-1] - r) <= tol, (r, steps)
    bpy.context.view_layer.update()

    # Graded links: short at the ends, long in the middle, then the reverse; links stay within min and max.
    g.graded, g.link_min, g.link_max, g.link_spread = True, 0.15, 0.4, 0.5
    bpy.ops.gaudi.solve()
    assert json.loads(g.checks_json)["converged"]
    mesh = bpy.data.objects["Gaudi_Hanging"].data
    links = [(mesh.vertices[e.vertices[0]].co - mesh.vertices[e.vertices[1]].co).length for e in mesh.edges]
    assert 0.14 < min(links) and max(links) < 0.41, (min(links), max(links))
    saved = os.path.join(out, "graded.json")
    bpy.ops.gaudi.save_model(filepath=saved)
    assert json.load(open(saved))["settings"]["grading"] == {"min": 0.15, "max": 0.4, "spread": 0.5, "short_ends": True}
    g.short_ends = False
    bpy.ops.gaudi.solve()
    assert json.loads(g.checks_json)["converged"]
    g.graded = False
    print("rise and graded links ok")
    for o in hung:
        bpy.data.objects.remove(o)
    bpy.ops.gaudi.refresh()
    assert "Gaudi_Infill" not in bpy.data.objects and not hasattr(g, "tile_size")
    print("chain to chain ok")

    # Flat chain: C1 stays in the vertical plane through its pillars (y = 2) though C2 crosses it.
    assert chains()["C1"]["flat"] is False or chains()["C1"]["flat"] == 0
    chains()["C1"]["flat"] = True
    bpy.ops.gaudi.solve()
    assert json.loads(g.checks_json)["converged"]
    mesh = bpy.data.objects["Gaudi_Inverted"].data
    order = json.loads(mesh["gaudi_chains"])
    ys = [v.co.y for v, c in zip(mesh.vertices, mesh.attributes["chain_id"].data) if order[c.value] == "C1"]
    assert max(abs(y - 2.0) for y in ys) < 1e-5, max(abs(y - 2.0) for y in ys)
    bpy.ops.gaudi.save_model(filepath=os.path.join(out, "flat.json"))
    assert json.load(open(os.path.join(out, "flat.json")))["chains"][0]["flat"] is True
    chains()["C1"]["flat"] = False
    print("flat ok")

    # Taut chain: a whole number of links with no slack.
    pillars()["P1"].location.z = 0.0
    add_pillar(1, 8)
    add_pillar(13, 8)
    bpy.context.view_layer.update()
    select(pillars()["P5"], pillars()["P6"])
    bpy.ops.gaudi.connect()
    del chains()["C3"]["peak_height"]  # an old-style chain with a fixed slack, so it can be taut
    chains()["C3"]["slack_ratio"] = 1.0
    bpy.ops.gaudi.solve()
    checks = json.loads(g.checks_json)
    assert "C3" in checks["taut_chains"], checks
    overlay = bpy.data.objects["Gaudi_Inverted_Taut"]
    assert overlay.data.splines and not overlay.hide_render
    print("taut", checks["taut_chains"], "max strain", checks["max_strain"])

    # A deleted pillar gives a clear message, not a crash.
    bpy.data.objects.remove(pillars()["P6"])
    expect_error(lambda: bpy.ops.gaudi.solve(), "unknown pillar")
    add_pillar(13, 8)

    # Report views, with a light engine so this stays fast and needs no GPU.
    bpy.ops.gaudi.refresh()
    bpy.ops.gaudi.solve()
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.render.resolution_x, scene.render.resolution_y = 640, 360
    g.report_folder = os.path.join(out, "report")
    before = set(bpy.data.objects.keys())
    bpy.ops.gaudi.render_report()
    assert set(bpy.data.objects.keys()) == before, "report objects must be cleaned up"
    for name in ("plan", "elevation_x", "elevation_y", "perspective"):
        assert os.path.getsize(os.path.join(out, "report", f"gaudi_{name}.png")) > 0

    # Pillar height: a column rises from the ground to the support point and follows it live.
    def column(gaudi_id):
        return next(o for o in scene.objects if o.get("gaudi_kind") == "column" and o["gaudi_pillar"] == gaudi_id)

    assert len([o for o in scene.objects if o.get("gaudi_kind") == "column"]) == len(pillars())
    g.new_height = 1.0
    add_pillar(3, 3)
    tall = max(pillars().values(), key=lambda o: o["gaudi_order"])
    bpy.context.view_layer.update()
    assert abs(tall.location.z - 1.0) < 1e-6, tall.location
    c = column(tall["gaudi_id"])
    assert abs(c.matrix_world.translation.x - 3) < 1e-6 and abs(c.matrix_world.to_scale().z - 1.0) < 1e-6
    tall.location.z = 2.5
    bpy.context.view_layer.update()
    assert abs(c.matrix_world.to_scale().z - 2.5) < 1e-6, "column must follow the pillar height"
    gone = tall["gaudi_id"]
    bpy.data.objects.remove(tall)
    bpy.ops.gaudi.refresh()
    assert not [o for o in scene.objects if o.get("gaudi_pillar") == gone], "a deleted pillar's column must go"
    print("columns ok")

    addon_utils.disable(MODULE)
    print("SMOKE OK")


try:
    run()
except Exception:
    traceback.print_exc()
    sys.exit(1)
