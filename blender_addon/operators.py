"""Operators: the actions behind the panel buttons."""
import math
import os
import time

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper
from mathutils import Vector

from . import exports, scene as sc
from .solver import ModelError, Relaxer, adjust_slack, dumps, first_slack, inverted, loads, remap_positions, run_checks
from .solver.peaks import ROUNDS, peaks, rises, settle_counts, tolerance

CHUNK_SECONDS = 0.03
TIMER_SECONDS = 0.05


def _selected(context, kind):
    return [o for o in context.selected_objects if o.get("gaudi_kind") == kind]


class GAUDI_OT_add_pillar(bpy.types.Operator):
    """Add a pillar at the 3D cursor"""
    bl_idname = "gaudi.add_pillar"
    bl_label = "Add pillar at cursor"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        sc.add_pillar(scene, scene.cursor.location + Vector((0.0, 0.0, scene.gaudi.new_height)))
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
    """Hang a chain from a selected pillar or chain to the station on a selected chain; no pillar is made there"""
    bl_idname = "gaudi.connect_to_chain"
    bl_label = "Connect to chain"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        pillars, chains = _selected(context, "pillar"), _selected(context, "chain")
        at = round(context.scene.gaudi.new_at, 5)
        if len(pillars) == 1 and len(chains) == 1:
            return _add_chain(self, context, {"chain": chains[0]["gaudi_id"], "at": at}, {"pillar": pillars[0]["gaudi_id"]})
        if not pillars and len(chains) == 2:
            return _add_chain(self, context, *({"chain": c["gaudi_id"], "at": at} for c in chains))
        self.report({"ERROR"}, "Select one pillar and one chain, or two chains")
        return {"CANCELLED"}


class GAUDI_OT_connect_nodes(bpy.types.Operator):
    """Hang a chain between the two nodes selected on a result mesh; no pillars are made"""
    bl_idname = "gaudi.connect_nodes"
    bl_label = "Connect selected nodes"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.mode == "EDIT" and obj.name in (sc.INVERTED, sc.HANGING)

    def execute(self, context):
        try:
            stations = sc.selected_stations(context.scene, context.active_object)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if len(stations) != 2:
            self.report({"ERROR"}, "Select exactly two nodes in Edit Mode")
            return {"CANCELLED"}
        bpy.ops.object.mode_set(mode="OBJECT")
        return _add_chain(self, context, *({"chain": c, "at": round(at, 6)} for c, at in stations))


def _add_chain(operator, context, start, end):
    scene = context.scene
    if "chain" in start and "chain" in end:  # node to node: height square to the chord between the two nodes
        rise = round(scene.gaudi.new_rise, 5)
        obj = sc.add_chain(scene, start, end, 1.15, rise=rise)
    else:
        peak = round(scene.gaudi.new_peak, 5)
        obj = sc.add_chain(scene, start, end, 1.15, peak_height=peak)
    try:
        _, net = sc.refresh(scene)
        a, b = inverted(net.X0[net.chain_nodes[obj["gaudi_id"]][[0, -1]]])
        height = rise if "rise" in obj else peak - max(a[2], b[2])
        obj["slack_ratio"] = first_slack(float(((a - b)[:2] ** 2).sum() ** 0.5), height)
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

    def _reset(self):
        """Every Solve starts fresh: no rounds or secant history carried over from an earlier one."""
        self.rounds, self.history, self.misses, self.counts, self.recounts = 0, {}, {}, {}, {}

    def _start(self, context):
        scene = context.scene
        model, net = sc.refresh(scene, self.counts)
        X = tension = None
        if self.warm and sc.solved["net"] is not None:
            X = remap_positions(net, sc.solved["net"], sc.solved["X"])
            tension = sc.solved["tension"]
        self.model, self.net = model, net
        self.relaxer = Relaxer(net, model["settings"], X, tension)
        self.rounds += 1

    def _next_round(self, context):
        """Peak heights: nudge slack ratios and re-solve warm until each arch top sits at its target. True if re-solving."""
        changed, self.misses = adjust_slack(self.model, self.net, self.relaxer.X, tolerance(self.model["settings"]), self.history)
        changed = changed or settle_counts(self.model, self.net, self.counts, self.recounts)  # re-fit counts only once heights are met
        self.counts.update({c: len(ids) - 1 for c, ids in self.net.chain_nodes.items() if c not in self.counts})
        if not changed or self.rounds >= ROUNDS or self.relaxer.status.out_of_iterations:  # strained rounds still teach the next
            return False
        slack = {c["id"]: c["slack_ratio"] for c in self.model["chains"]}
        for o in sc.objects_of_kind(context.scene, "chain"):
            o["slack_ratio"] = slack[o["gaudi_id"]]
        sc.solved.update(net=self.net, X=self.relaxer.X.copy(), tension=self.relaxer.tension.copy())
        self.warm = True
        self._start(context)
        return True

    def _finish(self, context):
        checks = run_checks(self.model, self.net, self.relaxer)
        checks["peaks"] = peaks(self.net, self.relaxer.X)
        checks["rises"] = rises(self.net, self.relaxer.X)
        checks["peak_misses"] = self.misses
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
        self._reset()
        try:
            self._start(context)
        except ModelError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        while True:
            while not self.relaxer.status.done:
                self.relaxer.step(1000)
            if not self._next_round(context):
                break
        self._finish(context)
        return {"FINISHED"}

    def invoke(self, context, event):
        if GAUDI_OT_solve.running:
            self.report({"WARNING"}, "A solve is already running")
            return {"CANCELLED"}
        self._reset()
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
        if not status.done or self._next_round(context):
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


class GAUDI_OT_group_chains(bpy.types.Operator):
    """Put the selected chains in a new chain group that shares one peak height"""
    bl_idname = "gaudi.group_chains"
    bl_label = "Group selected chains"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        chains = _selected(context, "chain")
        if len(chains) < 2:
            self.report({"ERROR"}, "Select at least two chains")
            return {"CANCELLED"}
        g = context.scene.gaudi
        taken = {x.name for x in g.groups}
        name = next(f"G{i}" for i in range(1, len(taken) + 2) if f"G{i}" not in taken)
        for o in chains:
            o["group"] = name
        sc.sync_groups(context.scene, peak={name: chains[0].get(sc.height_key(chains[0]), g.new_peak)})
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


