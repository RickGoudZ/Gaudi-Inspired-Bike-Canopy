"""Display columns: one shared unit cylinder, stretched by drivers from z = 0 up to each pillar's support point."""
import bmesh
import bpy

MESH = "Gaudi_Column"
RADIUS = 0.15
SEGMENTS = 16


def unit_mesh():
    """A capped cylinder from z = 0 to z = 1, built once and shared by every column."""
    mesh = bpy.data.meshes.get(MESH)
    if mesh is None:
        mesh = bpy.data.meshes.new(MESH)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=SEGMENTS, radius1=RADIUS, radius2=RADIUS, depth=1.0)
        bmesh.ops.translate(bm, vec=(0.0, 0.0, 0.5), verts=bm.verts)
        bm.to_mesh(mesh)
        bm.free()
    return mesh


def _drive(column, path, index, pillar, transform):
    driver = column.driver_add(path, index).driver
    driver.type = "AVERAGE"  # one variable, so no Python expression and no auto-run prompt
    var = driver.variables.new()
    var.type = "TRANSFORMS"
    var.targets[0].id = pillar
    var.targets[0].transform_type = transform
    var.targets[0].transform_space = "WORLD_SPACE"


def add(pillar, collection):
    """A column that follows the pillar live: x and y from its location, height from its z."""
    column = bpy.data.objects.new(f"Column_{pillar['gaudi_id']}", unit_mesh())
    column["gaudi_kind"] = "column"
    column["gaudi_pillar"] = pillar["gaudi_id"]
    column.hide_select = True  # clicks go to the pillar Empty, which is what Connect needs
    _drive(column, "location", 0, pillar, "LOC_X")
    _drive(column, "location", 1, pillar, "LOC_Y")
    _drive(column, "scale", 2, pillar, "LOC_Z")
    collection.objects.link(column)
    return column


def sync(scene, pillars, collection):
    """One column per pillar: add missing ones, remove those whose pillar is gone (deleted or replaced on load)."""
    by_id = {p["gaudi_id"]: p for p in pillars}
    seen = set()
    for column in [o for o in scene.objects if o.get("gaudi_kind") == "column"]:
        pillar = by_id.get(column["gaudi_pillar"])
        target = column.animation_data.drivers[0].driver.variables[0].targets[0].id if column.animation_data else None
        if pillar is None or target != pillar or column["gaudi_pillar"] in seen:
            bpy.data.objects.remove(column)
        else:
            seen.add(column["gaudi_pillar"])
    for gaudi_id, pillar in by_id.items():
        if gaudi_id not in seen:
            add(pillar, collection)
