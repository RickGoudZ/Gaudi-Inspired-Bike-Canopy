"""Gaudi Chains: Blender front end for the hanging-chain solver (DESIGN 6)."""
import bpy
from bpy.props import PointerProperty

from . import operators as ops, panels, props

classes = (
    props.GaudiCrossing, props.GaudiGroup, props.GaudiSettings,
    ops.GAUDI_OT_add_pillar, ops.GAUDI_OT_connect, ops.GAUDI_OT_connect_to_chain, ops.GAUDI_OT_connect_nodes, ops.GAUDI_OT_group_chains, ops.GAUDI_OT_refresh,
    ops.GAUDI_OT_save_model, ops.GAUDI_OT_load_model, ops.GAUDI_OT_solve, ops.GAUDI_OT_add_weight,
    ops.GAUDI_OT_export, ops.GAUDI_OT_render_report,
    panels.GAUDI_PT_model, panels.GAUDI_PT_pillars, panels.GAUDI_PT_chains, panels.GAUDI_PT_weights,
    panels.GAUDI_PT_junctions, panels.GAUDI_PT_solve, panels.GAUDI_PT_checks, panels.GAUDI_PT_output,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.gaudi = PointerProperty(type=props.GaudiSettings)


def unregister():
    ops.GAUDI_OT_solve.running = False  # a modal solve cut off by unregister must not block the next one
    del bpy.types.Scene.gaudi
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
