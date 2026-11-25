"""End-to-end check for the intersection solder ring addon.

Run: blender --background --python tests/verify_addon.py
"""
import bpy
import sys

ADDON_DIR = "D:/VibeCode/blender-plugin/Blender_AutoSolder/addons"
sys.path.insert(0, ADDON_DIR)
import Blender_AutoSolder as addon
import Blender_AutoSolder.geometry as geometry
from Blender_AutoSolder.menu import menu_draw

addon.register()

operator = addon.OBJECT_OT_solder_on_intersection
assert operator.poll(bpy.context) is False

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0))
cube = bpy.context.object
assert operator.poll(bpy.context) is False
bpy.ops.mesh.primitive_cube_add(size=2, location=(4, 0, 0))
assert operator.poll(bpy.context) is False
bpy.data.objects.remove(bpy.context.object, do_unlink=True)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(1.5, 0, 0))
sphere = bpy.context.object
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert operator.poll(bpy.context) is True
assert bpy.ops.object.solder_on_intersection.poll() is True
context_menu_draw_funcs = bpy.types.VIEW3D_MT_object_context_menu.draw._draw_funcs
object_menu_draw_funcs = bpy.types.VIEW3D_MT_object.draw._draw_funcs
assert menu_draw in context_menu_draw_funcs
assert menu_draw not in object_menu_draw_funcs

assert bpy.ops.object.solder_on_intersection() == {"FINISHED"}
ring = bpy.context.object
assert ring.name == "Solder Intersection"
assert [m.type for m in ring.modifiers] == ["NODES"]

depsgraph = bpy.context.evaluated_depsgraph_get()
evaluated = ring.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()
xs = [v.co.x for v in mesh.vertices]
assert len(mesh.vertices) > 0, "solder ring has no geometry"
assert all(0.94 <= x <= 1.06 for x in xs), "ring geometry is not on the x=1.0 junction plane"
print("VERIFY: PASS vertices", len(mesh.vertices), "edges", len(mesh.edges), "x", (min(xs), max(xs)), "materials", [m.name for m in mesh.materials])
evaluated.to_mesh_clear()

radius_id = geometry.socket_identifier(ring.modifiers[0].node_group, "Radius")
getattr(ring.modifiers[0].properties.inputs, radius_id).value = 0.1
ring.update_tag()
depsgraph.update()
evaluated = ring.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()
wide_xs = [v.co.x for v in mesh.vertices]
assert all(0.89 <= x <= 1.11 for x in wide_xs), "radius change did not widen the tube"
print("VERIFY: PASS radius change", (min(wide_xs), max(wide_xs)))
evaluated.to_mesh_clear()

bpy.ops.object.select_all(action="DESELECT")
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
cube.select_set(True)
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
print("VERIFY: PASS poll rejects zero and single selection")
print("VERIFY: ALL PASS")
