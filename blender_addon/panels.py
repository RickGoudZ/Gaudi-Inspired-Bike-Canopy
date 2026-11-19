"""Sidebar panels in the 3D Viewport, tab "Gaudi"."""
import bpy

from . import scene as sc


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
        col = self.layout.column()
        row = col.row(align=True)
        row.prop(context.scene.gaudi, "new_height")
        row.operator("gaudi.add_pillar")
        for o in sc.objects_of_kind(context.scene, "pillar"):
            row = col.row(align=True)
            row.label(text=o["gaudi_id"])
            row.prop(o, "location", index=0, text="X")
            row.prop(o, "location", index=1, text="Y")
            row.prop(o, "location", index=2, text="Z")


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
        c = sc.parsed(g.checks_json)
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


class GAUDI_PT_infill(_Panel, bpy.types.Panel):
    bl_label = "Infill"

    def draw(self, context):
        g, col = context.scene.gaudi, self.layout.column()
        col.prop(g, "tile_size")
        col.prop(g, "smoothness")
        col.operator("gaudi.build_infill")
        obj = bpy.data.objects.get("Gaudi_Infill")
        if obj is not None:
            col.label(text=f"Max gap {obj['gaudi_gap']:.3f} m")
            if obj.get("gaudi_stale"):
                col.label(text="Out of date: build again", icon="ERROR")


class GAUDI_PT_output(_Panel, bpy.types.Panel):
    bl_label = "Export and report"

    def draw(self, context):
        col = self.layout.column()
        row = col.row(align=True)
        for fmt, text in (("OBJ", "OBJ"), ("CSV", "CSV"), ("JSON", "JSON")):
            row.operator("gaudi.export", text=text).file_format = fmt
        col.prop(context.scene.gaudi, "report_folder")
        col.operator("gaudi.render_report")


