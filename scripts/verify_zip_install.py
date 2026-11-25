"""Verify a freshly built addon zip exposes the solder operator."""
import sys

import bpy

archive = sys.argv[sys.argv.index("--") + 1]
assert bpy.ops.preferences.addon_install(filepath=archive, overwrite=True) == {"FINISHED"}
assert bpy.ops.preferences.addon_enable(module="Blender_AutoSolder") == {"FINISHED"}
import Blender_AutoSolder as addon
props = {p.identifier for p in bpy.ops.object.solder_on_intersection.get_rna_type().properties}
assert {"radius", "material_name", "resolution"} <= props, props
assert isinstance(bpy.ops.object.solder_on_intersection.poll(), bool)
assert addon.menu_draw in bpy.types.VIEW3D_MT_object_context_menu.draw._draw_funcs
print("ZIP_VERIFY: ALL PASS", bpy.app.version_string)
