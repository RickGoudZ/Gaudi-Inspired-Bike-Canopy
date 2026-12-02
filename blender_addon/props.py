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


def _group_peak_changed(self, context):
    for o in sc.objects_of_kind(context.scene, "chain"):
        if o.get("group") == self.name:
            o[sc.height_key(o)] = self.peak_height


class GaudiGroup(bpy.types.PropertyGroup):
    """Chains that share one peak height, so repeated sides of a module stay identical."""
    peak_height: FloatProperty(name="Peak height", unit="LENGTH", update=_group_peak_changed,
                               description="Shared height of every chain in this group: world Z of the arch top, or rise for node-to-node chains")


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
    new_rise: FloatProperty(name="Rise", default=1.0, min=0.001, unit="LENGTH",
                            description="Height of the next node-to-node chain, square to the line between its two nodes")
    graded: BoolProperty(name="Graded links", description="Vary link length along each chain between Min and Max")
    link_min: FloatProperty(name="Min length", default=0.15, min=0.001, unit="LENGTH")
    link_max: FloatProperty(name="Max length", default=0.4, min=0.001, unit="LENGTH")
    link_spread: FloatProperty(name="Spread", default=0.5, min=0.01, max=1.0, subtype="FACTOR",
                               description="How far from each end the change from one length to the other reaches, as a share of half the chain")
    short_ends: BoolProperty(name="Short at ends", default=True,
                             description="On: short links at the ends, long in the middle. Off: the reverse")
    new_peak: FloatProperty(name="Peak height", default=3.0, unit="LENGTH",
                            description="World Z of the next chain's arch top; Solve sets its slack to reach it")
    new_at: FloatProperty(name="Station", default=0.5, min=0.0, max=1.0, description="Where on the host chain to anchor")
    display: EnumProperty(name="Display", update=_display_changed, default="INVERTED", items=[
        ("INVERTED", "Inverted", "The roof form"),
        ("HANGING", "Hanging", "The hanging chains"),
        ("BOTH", "Both", "The roof, with the hanging shape as a ghost"),
    ])
    report_folder: StringProperty(name="Folder", subtype="DIR_PATH", default="//report")

    crossings: CollectionProperty(type=GaudiCrossing)
    groups: CollectionProperty(type=GaudiGroup)
    report_json: StringProperty()
    checks_json: StringProperty()


