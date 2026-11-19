"""Scene settings stored on bpy.types.Scene.gaudi."""
import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import scene as sc
from .solver.model import default_settings

_defaults = default_settings()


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

    new_height: FloatProperty(name="Height", default=0.0, unit="LENGTH",
                              description="Height of the next pillar's support point above the 3D cursor")
    new_slack: FloatProperty(name="Slack ratio", default=1.15, min=1.0, description="Slack ratio of the next chain")
    new_at: FloatProperty(name="Station", default=0.5, min=0.0, max=1.0, description="Where on the host chain to anchor")
    display: EnumProperty(name="Display", update=_display_changed, default="INVERTED", items=[
        ("INVERTED", "Inverted", "The roof form"),
        ("HANGING", "Hanging", "The hanging chains"),
        ("BOTH", "Both", "The roof, with the hanging shape as a ghost"),
    ])
    tile_size: FloatProperty(name="Tile size", default=0.5, min=0.05, unit="LENGTH",
                             description="Target edge length of an infill tile")
    smoothness: FloatProperty(name="Smoothness", default=1.0, min=0.05, unit="LENGTH",
                              description="Width of the best fit: low stays close to the chains, high gives a calmer surface")
    report_folder: StringProperty(name="Folder", subtype="DIR_PATH", default="//report")

    crossings: CollectionProperty(type=GaudiCrossing)
    report_json: StringProperty()
    checks_json: StringProperty()


