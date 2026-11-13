"""Gaudi Chains: Blender front end for the hanging-chain solver (DESIGN 6)."""
import json
import math
import os
import time

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Vector

from . import exports, scene as sc
from .solver import ModelError, Relaxer, dumps, inverted, loads, remap_positions, run_checks
from .solver.model import default_settings

_defaults = default_settings()
CHUNK_SECONDS = 0.03
TIMER_SECONDS = 0.05


def _display_changed(self, context):
    sc.apply_display(context.scene)


class GaudiCrossing(bpy.types.PropertyGroup):
    chain_a: StringProperty()
    chain_b: StringProperty()
    opted_out: BoolProperty(name="Opt out", description="Keep these chains separate where they cross in plan")


class GaudiSettings(bpy.types.PropertyGroup):
    link_length: FloatProperty(name="Link length", default=_defaults["link_length"], min=0.001, unit="LENGTH",
                               description="The one length shared by every link in the model")
    strain_tolerance: FloatProperty(name="Strain tolerance", default=_defaults["strain_tolerance"], min=1e-7,
                                    precision=6)
    residual_tolerance: FloatProperty(name="Residual tolerance", default=_defaults["residual_tolerance"], min=1e-9,
                                      precision=8, description="Largest out-of-balance force, as a fraction of the largest link tension")
    max_iterations: IntProperty(name="Max iterations", default=_defaults["max_iterations"], min=1)
    site_x: FloatProperty(name="Site X", default=_defaults["site"]["x"], min=0.01, unit="LENGTH")
    site_y: FloatProperty(name="Site Y", default=_defaults["site"]["y"], min=0.01, unit="LENGTH")
    min_height: FloatProperty(name="Min clearance", default=_defaults["clearance"]["min_height"], min=0, unit="LENGTH")
    pillar_exclusion_radius: FloatProperty(name="Pillar exclusion", min=0, unit="LENGTH",
                                           default=_defaults["clearance"]["pillar_exclusion_radius"])

    new_slack: FloatProperty(name="Slack ratio", default=1.15, min=1.0, description="Slack ratio of the next chain")
    new_at: FloatProperty(name="Station", default=0.5, min=0.0, max=1.0, description="Where on the host chain to anchor")
    display: EnumProperty(name="Display", update=_display_changed, default="INVERTED", items=[
        ("INVERTED", "Inverted", "The roof form"),
        ("HANGING", "Hanging", "The hanging chains"),
        ("BOTH", "Both", "The roof, with the hanging shape as a ghost"),
    ])
    report_folder: StringProperty(name="Folder", subtype="DIR_PATH", default="//report")

    crossings: CollectionProperty(type=GaudiCrossing)
    report_json: StringProperty()
    checks_json: StringProperty()


def _selected(context, kind):
    return [o for o in context.selected_objects if o.get("gaudi_kind") == kind]


class GAUDI_OT_add_pillar(bpy.types.Operator):
    """Add a pillar at the 3D cursor"""
    bl_idname = "gaudi.add_pillar"
    bl_label = "Add pillar at cursor"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        sc.add_pillar(context.scene, context.scene.cursor.location)
        return {"FINISHED"}


class GAUDI_OT_connect(bpy.types.Operator):
    """Hang a chain between the two selected pillars"""
    bl_idname = "gaudi.connect"
    bl_label = "Connect"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        pillars = _selected(context, "pillar")
        if len(pillars) != 2:
            self.report({"ERROR"}, "Select exactly two pillars")
            return {"CANCELLED"}
        return _add_chain(self, context, {"pillar": pillars[0]["gaudi_id"]}, {"pillar": pillars[1]["gaudi_id"]})


class GAUDI_OT_connect_to_chain(bpy.types.Operator):
    """Hang a chain from a selected pillar to a station on a selected chain"""
    bl_idname = "gaudi.connect_to_chain"
    bl_label = "Connect to chain"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        pillars, chains = _selected(context, "pillar"), _selected(context, "chain")
        if len(pillars) != 1 or len(chains) != 1:
            self.report({"ERROR"}, "Select one pillar and one chain")
            return {"CANCELLED"}
        host = {"chain": chains[0]["gaudi_id"], "at": round(context.scene.gaudi.new_at, 5)}
        return _add_chain(self, context, host, {"pillar": pillars[0]["gaudi_id"]})


def _add_chain(operator, context, start, end):
    scene = context.scene
    obj = sc.add_chain(scene, start, end, round(scene.gaudi.new_slack, 5))
    try:
        sc.refresh(scene)
    except ModelError as e:
        bpy.data.objects.remove(obj)
        operator.report({"ERROR"}, str(e))
        return {"CANCELLED"}
    return {"FINISHED"}


class GAUDI_OT_refresh(bpy.types.Operator):
    """Update chain lines, link counts and crossings from the current objects"""
    bl_idname = "gaudi.refresh"
    bl_label = "Refresh"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            sc.refresh(context.scene)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class GAUDI_OT_save_model(bpy.types.Operator, ExportHelper):
    """Save the model file (inputs only)"""
    bl_idname = "gaudi.save_model"
    bl_label = "Save model"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            model = sc.scene_to_model(context.scene)
            sc.validate(model)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        with open(self.filepath, "w", encoding="utf-8", newline="\n") as f:
            f.write(dumps(model))
        self.report({"INFO"}, f"Saved {self.filepath}")
        return {"FINISHED"}


class GAUDI_OT_load_model(bpy.types.Operator, ImportHelper):
    """Load a model file, replacing the pillars, chains and weights in this scene"""
    bl_idname = "gaudi.load_model"
    bl_label = "Load model"
    bl_options = {"REGISTER", "UNDO"}
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            with open(self.filepath, encoding="utf-8") as f:
                model = loads(f.read())
            sc.model_to_scene(context.scene, model)
        except (OSError, ModelError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class GAUDI_OT_solve(bpy.types.Operator):
    """Find the hanging shape. Runs in chunks; press Esc to cancel"""
    bl_idname = "gaudi.solve"
    bl_label = "Solve"
    bl_options = {"REGISTER"}

    warm: BoolProperty(name="Warm start", description="Start from the previous shape", default=False, options={"SKIP_SAVE"})
    running = False

    def _start(self, context):
        scene = context.scene
        model, net = sc.refresh(scene)
        X = tension = None
        if self.warm and sc.solved["net"] is not None:
            X = remap_positions(net, sc.solved["net"], sc.solved["X"])
            tension = sc.solved["tension"]
        self.model, self.net = model, net
        self.relaxer = Relaxer(net, model["settings"], X, tension)

    def _finish(self, context):
        checks = run_checks(self.model, self.net, self.relaxer)
        sc.apply_result(context.scene, self.model, self.net, self.relaxer, checks)
        s = self.relaxer.status
        if s.converged and not s.taut:
            self.report({"INFO"}, f"Shape found in {s.iterations} iterations")
        elif s.taut:
            self.report({"WARNING"}, "Taut chains: " + ", ".join(s.taut))
        else:
            self.report({"WARNING"}, f"Not converged after {s.iterations} iterations")

    def execute(self, context):
        # Blocking form, for scripts and background Blender.
        try:
            self._start(context)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        while not self.relaxer.status.done:
            self.relaxer.step(1000)
        self._finish(context)
        return {"FINISHED"}

    def invoke(self, context, event):
        if GAUDI_OT_solve.running:
            self.report({"WARNING"}, "A solve is already running")
            return {"CANCELLED"}
        try:
            self._start(context)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        GAUDI_OT_solve.running = True
        wm = context.window_manager
        self.timer = wm.event_timer_add(TIMER_SECONDS, window=context.window)
        wm.progress_begin(0, int(self.model["settings"]["max_iterations"]))
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _end(self, context):
        GAUDI_OT_solve.running = False
        wm = context.window_manager
        wm.event_timer_remove(self.timer)
        wm.progress_end()
        context.workspace.status_text_set(None)

    def modal(self, context, event):
        if event.type == "ESC":
            self._end(context)
            self.report({"INFO"}, "Solve cancelled; the previous result is unchanged")
            return {"CANCELLED"}
        if event.type != "TIMER":
            return {"PASS_THROUGH"}
        deadline = time.perf_counter() + CHUNK_SECONDS
        status = self.relaxer.status
        while not status.done and time.perf_counter() < deadline:
            status = self.relaxer.step(100)
        context.window_manager.progress_update(status.iterations)
        context.workspace.status_text_set(
            f"Solving: iteration {status.iterations}, residual {status.residual:.2e}, strain {status.max_strain:.2e}. Esc to cancel")
        if not status.done:
            return {"RUNNING_MODAL"}
        self._end(context)
        self._finish(context)
        return {"FINISHED"}


class GAUDI_OT_add_weight(bpy.types.Operator):
    """Hang a point weight at each node selected on a result mesh, then re-solve from the current shape"""
    bl_idname = "gaudi.add_weight"
    bl_label = "Add weight at selected node(s)"
    bl_options = {"REGISTER", "UNDO"}

    magnitude: FloatProperty(name="Magnitude (link weights)", default=20.0, min=0.0)

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.mode == "EDIT" and obj.name in (sc.INVERTED, sc.HANGING)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        scene = context.scene
        try:
            stations = sc.selected_stations(scene, context.active_object)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if not stations:
            self.report({"ERROR"}, "Select at least one node in Edit Mode")
            return {"CANCELLED"}
        bpy.ops.object.mode_set(mode="OBJECT")
        for chain, at in stations:
            sc.add_weight(scene, chain, round(at, 6), self.magnitude)
        mode = "EXEC_DEFAULT" if bpy.app.background else "INVOKE_DEFAULT"
        bpy.ops.gaudi.solve(mode, warm=True)
        return {"FINISHED"}


class GAUDI_OT_export(bpy.types.Operator, ExportHelper):
    """Export the solved inverted shape"""
    bl_idname = "gaudi.export"
    bl_label = "Export"
    filename_ext = ".obj"
    filter_glob: StringProperty(default="*.obj;*.csv;*.json", options={"HIDDEN"})
    file_format: EnumProperty(name="Format", items=[("OBJ", "OBJ polylines", ""), ("CSV", "Nodes and links, CSV", ""),
                                                    ("JSON", "Nodes and links, JSON", "")],
                              options={"SKIP_SAVE"})

    @classmethod
    def poll(cls, context):
        return sc.solved["net"] is not None

    def invoke(self, context, event):
        self.filename_ext = "." + self.file_format.lower()
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        net, roof = sc.solved["net"], inverted(sc.solved["X"])
        writer = {"OBJ": exports.write_obj, "CSV": exports.write_csv, "JSON": exports.write_json}[self.file_format]
        path = os.path.splitext(self.filepath)[0] + "." + self.file_format.lower()
        try:
            writer(path, net, roof)
        except OSError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Exported {path}")
        return {"FINISHED"}


class GAUDI_OT_render_report(bpy.types.Operator):
    """Render plan, two elevations and a perspective into the report folder"""
    bl_idname = "gaudi.render_report"
    bl_label = "Render report views"

    @classmethod
    def poll(cls, context):
        return sc.solved["net"] is not None

    def execute(self, context):
        scene = context.scene
        folder = bpy.path.abspath(scene.gaudi.report_folder)
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        net = sc.solved["net"]
        roof = inverted(sc.solved["X"])
        centre = Vector(((roof.min(axis=0) + roof.max(axis=0)) / 2).tolist())
        size = float((roof.max(axis=0) - roof.min(axis=0)).max()) * 1.15
        tubes = sc.tube_object(scene, "Gaudi_Report_Tubes", [roof[ids] for ids in net.chain_nodes.values()], size * 0.002)

        camera = bpy.data.objects.new("Gaudi_Report_Camera", bpy.data.cameras.new("Gaudi_Report_Camera"))
        sun = bpy.data.objects.new("Gaudi_Report_Sun", bpy.data.lights.new("Gaudi_Report_Sun", "SUN"))
        sun.rotation_euler = (math.radians(50), 0.0, math.radians(30))
        scene.collection.objects.link(camera)
        scene.collection.objects.link(sun)
        kept = scene.camera, scene.render.filepath
        views = {"plan": (0, 0, 1), "elevation_x": (1, 0, 0), "elevation_y": (0, -1, 0), "perspective": (1, -1.4, 0.8)}
        scene.camera = camera
        try:
            for name, direction in views.items():
                direction = Vector(direction).normalized()
                camera.data.type = "PERSP" if name == "perspective" else "ORTHO"
                camera.data.ortho_scale = size
                camera.data.clip_end = size * 20
                camera.location = centre + direction * size * 2
                camera.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
                scene.render.filepath = os.path.join(folder, f"gaudi_{name}.png")
                scene.render.image_settings.file_format = "PNG"
                bpy.ops.render.render(write_still=True)
        finally:
            scene.camera, scene.render.filepath = kept
            for obj in (camera, sun, tubes):
                data = obj.data
                bpy.data.objects.remove(obj)
                if isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
                elif isinstance(data, bpy.types.Light):
                    bpy.data.lights.remove(data)
                else:
                    bpy.data.curves.remove(data)
        self.report({"INFO"}, f"Wrote {len(views)} images to {folder}")
        return {"FINISHED"}


class _Panel:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Gaudi"


class GAUDI_PT_model(_Panel, bpy.types.Panel):
    bl_label = "Model"

    def draw(self, context):
        g, col = context.scene.gaudi, self.layout.column()
        col.prop(g, "link_length")
        row = col.row(align=True)
        row.prop(g, "site_x")
        row.prop(g, "site_y")
        col.prop(g, "min_height")
        col.prop(g, "pillar_exclusion_radius")
        row = col.row(align=True)
        row.operator("gaudi.save_model")
        row.operator("gaudi.load_model")


class GAUDI_PT_pillars(_Panel, bpy.types.Panel):
    bl_label = "Pillars"

    def draw(self, context):
        self.layout.operator("gaudi.add_pillar")
        self.layout.label(text=f"{len(sc.objects_of_kind(context.scene, 'pillar'))} pillars")


class GAUDI_PT_chains(_Panel, bpy.types.Panel):
    bl_label = "Chains"

    def draw(self, context):
        g, col = context.scene.gaudi, self.layout.column()
        col.prop(g, "new_slack")
        col.operator("gaudi.connect")
        row = col.row(align=True)
        row.prop(g, "new_at")
        row.operator("gaudi.connect_to_chain")
        col.operator("gaudi.refresh")
        links = {r["chain"]: r for r in sc.report(context.scene, "chain")}
        for o in sc.objects_of_kind(context.scene, "chain"):
            row = col.row(align=True)
            row.label(text=o["gaudi_id"])
            row.prop(o, '["slack_ratio"]', text="Slack")
            entry = links.get(o["gaudi_id"])
            # Link count and the actual ratio after rounding to whole links.
            row.label(text=f"{entry['links']} | {entry['actual_slack']:.3f}" if entry else "Refresh")


class GAUDI_PT_weights(_Panel, bpy.types.Panel):
    bl_label = "Weights"

    def draw(self, context):
        col = self.layout.column()
        col.operator("gaudi.add_weight")
        snapped = {r["id"]: r for r in sc.report(context.scene, "weight")}
        for o in sc.objects_of_kind(context.scene, "weight"):
            entry = snapped.get(o["gaudi_id"])
            row = col.row(align=True)
            row.label(text=f"{o['gaudi_id']} on {o['chain']}")
            row.prop(o, '["at"]', text="At")
            row.prop(o, '["magnitude"]', text="Link weights")
            row.label(text=f"node {entry['node']}" if entry else "Refresh")


class GAUDI_PT_junctions(_Panel, bpy.types.Panel):
    bl_label = "Junctions"

    def draw(self, context):
        g, col = context.scene.gaudi, self.layout.column()
        for c in g.crossings:
            col.prop(c, "opted_out", text=f"Opt out {c.chain_a} x {c.chain_b}")
        if not g.crossings:
            col.label(text="No crossings. Refresh after moving pillars.")
        for r in sc.report(context.scene, "warning"):
            col.label(text=r["message"], icon="ERROR")


class GAUDI_PT_solve(_Panel, bpy.types.Panel):
    bl_label = "Solve"

    def draw(self, context):
        col = self.layout.column()
        col.operator("gaudi.solve", icon="PLAY")
        col.row().prop(context.scene.gaudi, "display", expand=True)


class GAUDI_PT_checks(_Panel, bpy.types.Panel):
    bl_label = "Checks"

    def draw(self, context):
        g, col = context.scene.gaudi, self.layout.column()
        if not g.checks_json:
            col.label(text="Not solved yet")
            return
        c = json.loads(g.checks_json)
        tolerance = float(f"{g.residual_tolerance:.6g}")
        strain = float(f"{g.strain_tolerance:.6g}")
        clearance = c["min_clearance"]

        def line(ok, text):
            col.label(text=text, icon="CHECKMARK" if ok else "ERROR")

        line(c["converged"], "Shape found" if c["converged"] else "Not converged")
        line(c["residual"] < tolerance, f"Residual {c['residual']:.2e} of the largest tension")
        line(c["max_strain"] <= strain, f"Max strain {c['max_strain']:.2e}")
        line(not c["taut_chains"], "Taut: " + ", ".join(c["taut_chains"]) if c["taut_chains"] else "No taut chains")
        line(c["clearance_ok"], f"Clearance {clearance:.2f} m" if clearance is not None else "Clearance: no nodes checked")
        line(c["outside_site_nodes"] == 0, f"{c['outside_site_nodes']} nodes outside the site")
        for message in c["warnings"]:
            line(False, message)


class GAUDI_PT_output(_Panel, bpy.types.Panel):
    bl_label = "Export and report"

    def draw(self, context):
        col = self.layout.column()
        row = col.row(align=True)
        for fmt, text in (("OBJ", "OBJ"), ("CSV", "CSV"), ("JSON", "JSON")):
            row.operator("gaudi.export", text=text).file_format = fmt
        col.prop(context.scene.gaudi, "report_folder")
        col.operator("gaudi.render_report")


classes = (
    GaudiCrossing, GaudiSettings,
    GAUDI_OT_add_pillar, GAUDI_OT_connect, GAUDI_OT_connect_to_chain, GAUDI_OT_refresh,
    GAUDI_OT_save_model, GAUDI_OT_load_model, GAUDI_OT_solve, GAUDI_OT_add_weight,
    GAUDI_OT_export, GAUDI_OT_render_report,
    GAUDI_PT_model, GAUDI_PT_pillars, GAUDI_PT_chains, GAUDI_PT_weights, GAUDI_PT_junctions,
    GAUDI_PT_solve, GAUDI_PT_checks, GAUDI_PT_output,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.gaudi = PointerProperty(type=GaudiSettings)


def unregister():
    del bpy.types.Scene.gaudi
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
