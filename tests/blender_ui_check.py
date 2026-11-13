"""Panels and the modal Solve need a real window. Run by:
blender --factory-startup --enable-event-simulate --python tests/blender_ui_check.py -- <model.json> <out_dir>"""
import os
import sys
import traceback

import addon_utils
import bpy

MODULE = "bl_ext.user_default.gaudi_chains"
model_path, out = sys.argv[sys.argv.index("--") + 1:][:2]
os.makedirs(out, exist_ok=True)
log = open(os.path.join(out, "ui.log"), "w", buffering=1)
steps = iter(())
bpy.context.preferences.view.show_splash = False
bpy.context.preferences.view.ui_scale = 0.65


def view3d():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
    return window, area, next(r for r in area.regions if r.type == "WINDOW")


def override():
    window, area, region = view3d()
    return bpy.context.temp_override(window=window, area=area, region=region, scene=window.scene)


def solve_class():
    return sys.modules[MODULE].GAUDI_OT_solve


def script():
    addon = None
    addon_utils.enable(MODULE, default_set=False)
    addon = sys.modules[MODULE]
    # Show our panels in the tab that is open, so their draw code really runs.
    for cls in addon.classes:
        if issubclass(cls, bpy.types.Panel):
            bpy.utils.unregister_class(cls)
            cls.bl_category = "Item"
            if cls.bl_label in ("Model", "Pillars"):  # room for the panels below in the screenshot
                cls.bl_options = {"DEFAULT_CLOSED"}
            bpy.utils.register_class(cls)
    window, area, _ = view3d()
    area.spaces.active.show_region_ui = True
    for region in area.regions:
        if region.type == "UI":
            region.tag_redraw()
    with override():
        bpy.ops.gaudi.load_model(filepath=model_path)
        bpy.ops.view3d.view_all()
    scene = window.scene
    scene.gaudi.display = "INVERTED"
    log.write(f"loaded {len([o for o in scene.objects if o.get('gaudi_kind') == 'chain'])} chains\n")
    yield 1.0

    # Cancel: Esc stops the solve and leaves no result.
    with override():
        assert bpy.ops.gaudi.solve("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
    assert solve_class().running
    yield 0.3
    assert solve_class().running, "should still be solving"
    window.event_simulate(type="ESC", value="PRESS")
    yield 0.5
    assert not solve_class().running, "Esc must stop the solve"
    assert not scene.gaudi.checks_json and bpy.data.objects.get("Gaudi_Inverted") is None
    log.write("cancel ok\n")

    # Solve to the end, with the UI alive.
    with override():
        assert bpy.ops.gaudi.solve("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
    while solve_class().running:
        yield 0.2
    assert scene.gaudi.checks_json and bpy.data.objects.get("Gaudi_Inverted") is not None
    log.write(scene.gaudi.checks_json + "\n")
    for name in ("Cube", "Light"):
        if name in bpy.data.objects:
            bpy.data.objects[name].hide_set(True)
    window.scene.gaudi.crossings[0].opted_out = True  # draws both states of the junction list
    with override():
        bpy.ops.view3d.view_all()
    for region in area.regions:
        region.tag_redraw()
    yield 1.5
    with override():
        bpy.ops.screen.screenshot(filepath=os.path.join(out, "ui.png"))
    log.write("UI OK\n")


def tick():
    global steps
    try:
        return next(steps)
    except StopIteration:
        pass
    except Exception:
        log.write(traceback.format_exc())
    log.close()
    bpy.ops.wm.quit_blender()
    return None


def start():
    global steps
    steps = script()
    bpy.app.timers.register(tick, first_interval=0.1)
    return None


bpy.app.timers.register(start, first_interval=1.0)
