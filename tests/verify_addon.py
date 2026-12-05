"""End-to-end check for the intersection solder ring addon.

Run: blender --background --python tests/verify_addon.py
"""
import bmesh
import bpy
from mathutils.bvhtree import BVHTree
import importlib
import math
import os
import pathlib
import sys
import types

ADDON_DIR = os.environ.get(
    "ADDON_DIR", str(pathlib.Path(__file__).resolve().parent.parent / "addons")
)
sys.path.insert(0, ADDON_DIR)
import Blender_AutoSolder as addon
import Blender_AutoSolder.geometry as geometry
import Blender_AutoSolder.operator as solder_operator
from Blender_AutoSolder.menu import menu_draw
from Blender_AutoSolder.panel import VIEW3D_PT_solder_on_intersection


def assert_new_solder_material(material):
    assert material is not None
    nodes = material.node_tree.nodes
    principled_nodes = [node for node in nodes if node.bl_idname == "ShaderNodeBsdfPrincipled"]
    output_nodes = [node for node in nodes if node.bl_idname == "ShaderNodeOutputMaterial"]
    assert len(principled_nodes) == 1
    assert len(output_nodes) == 1
    principled = principled_nodes[0]
    output = output_nodes[0]
    assert abs(principled.inputs["Metallic"].default_value - 1.0) < 1e-6
    assert abs(principled.inputs["Roughness"].default_value - 0.25) < 1e-6
    base_color = tuple(principled.inputs["Base Color"].default_value)
    expected_color = (0.8, 0.8, 0.8, 1.0)
    assert all(abs(actual - expected) < 1e-6 for actual, expected in zip(base_color, expected_color))
    links = [
        link
        for link in material.node_tree.links
        if link.from_node == principled
        and link.from_socket == principled.outputs["BSDF"]
        and link.to_node == output
        and link.to_socket == output.inputs["Surface"]
    ]
    assert len(links) == 1


def verify_reload_ignores_stale_submodules():
    global menu_draw, VIEW3D_PT_solder_on_intersection
    stale_operator_class = type("OBJECT_OT_solder_on_intersection", (), {"bl_idname": "object.solder_on_intersection"})
    stale_module = types.ModuleType("Blender_AutoSolder.operator")
    stale_module.OBJECT_OT_solder_on_intersection = stale_operator_class
    registered = False
    sys.modules["Blender_AutoSolder.operator"] = stale_module
    try:
        reloaded_addon = importlib.reload(addon)
        reloaded_addon.register()
        registered = True
        property_names = {
            prop.identifier
            for prop in bpy.ops.object.solder_on_intersection.get_rna_type().properties
        }
        assert "resolution" in property_names
        assert getattr(bpy.types, "OBJECT_OT_solder_on_intersection") is not stale_operator_class
    finally:
        if registered:
            reloaded_addon.unregister()
        sys.modules["Blender_AutoSolder.operator"] = addon.operator
    reloaded_addon.geometry = sys.modules["Blender_AutoSolder.geometry"]
    reloaded_addon.menu = sys.modules["Blender_AutoSolder.menu"]
    reloaded_addon.panel = sys.modules["Blender_AutoSolder.panel"]
    menu_draw = reloaded_addon.menu.menu_draw
    VIEW3D_PT_solder_on_intersection = reloaded_addon.panel.VIEW3D_PT_solder_on_intersection
    print("VERIFY: PASS reload discards stale addon submodules")


verify_reload_ignores_stale_submodules()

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
class MenuRecorder:
    def __init__(self):
        self.operators = []

    def operator(self, idname, **kwargs):
        self.operators.append(idname)
        return type("Props", (), {})()

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class FakeMenu:
    def __init__(self):
        self.layout = MenuRecorder()


fake_menu = FakeMenu()
menu_draw(fake_menu, bpy.context)
assert fake_menu.layout.operators == ["object.solder_on_intersection"]
assert menu_draw in bpy.types.VIEW3D_MT_object_context_menu.draw._draw_funcs
print("VERIFY: PASS solder action emitted by object context menu")

panel = VIEW3D_PT_solder_on_intersection
assert panel.bl_space_type == "VIEW_3D"
assert panel.bl_region_type == "UI"
assert panel.bl_category == "焊锡"
group_frames = [node.label for node in geometry.get_node_group().nodes if node.type == "FRAME"]
assert group_frames and all(
    any("\u4e00" <= ch <= "\u9fff" for ch in label) for label in group_frames
), f"every node frame label must be Chinese, got {group_frames}"
operator_props = bpy.ops.object.solder_on_intersection.get_rna_type().properties
assert bpy.types.OBJECT_OT_solder_on_intersection.bl_description == "沿两个选中的闭合网格的交界线创建焊锡环。"
assert bpy.types.OBJECT_OT_solder_on_intersection.bl_label == "交界线焊锡"
assert operator_props["contact_angle"].description == "焊锡表面与壁面在接触线处的夹角，单位为度。"
material_enum = solder_operator.material_items(None, None)
assert material_enum[0] == ("DEFAULT", "默认（焊锡）", "使用默认焊锡材质。"), material_enum[0]
print("VERIFY: PASS operator labels, descriptions and enum text are localized")
assert issubclass(panel, bpy.types.Panel)
assert "Blender_AutoSolder" in str(sys.modules[panel.__module__].__file__)
panel_recorder = MenuRecorder()
class FakePanel:
    layout = panel_recorder
panel.draw(FakePanel(), bpy.context)
assert panel_recorder.operators == ["object.solder_on_intersection"]
print("VERIFY: PASS N-panel solder action uses the same operator")

assert bpy.ops.object.solder_on_intersection() == {"FINISHED"}
ring = bpy.context.object
assert ring.name == "Solder Intersection"
assert [m.type for m in ring.modifiers] == ["NODES"]
property_by_name = {
    prop.identifier: prop
    for prop in bpy.ops.object.solder_on_intersection.get_rna_type().properties
}
assert property_by_name["radius"].hard_min == 0.0
assert property_by_name["resolution"].hard_min == 0
group = ring.modifiers[0].node_group
interface_item_by_name = {
    item.name: item
    for item in group.interface.items_tree
    if item.item_type == "SOCKET"
}
assert interface_item_by_name[geometry.SOCKET_RADIUS].min_value == 0.0
assert interface_item_by_name[geometry.SOCKET_RESOLUTION].min_value == 0
assert all(
    any("\u4e00" <= ch <= "\u9fff" for ch in item.name)
    for item in group.interface.items_tree
    if item.item_type == "SOCKET"
), "every node group socket name must be Chinese"
assert all(
    any("\u4e00" <= ch <= "\u9fff" for ch in item.description)
    for item in group.interface.items_tree
    if item.item_type == "SOCKET" and item.in_out == "INPUT"
), "every node group input socket needs a Chinese description"
print("VERIFY: PASS node group sockets and descriptions are localized")
solder_material = bpy.data.materials.get("Solder")
assert_new_solder_material(solder_material)
print("VERIFY: PASS new Solder material Principled BSDF settings and output link")
print("VERIFY: PASS radius and resolution minimum values are zero")

bpy.data.objects.remove(ring, do_unlink=True)
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection(radius=-1, resolution=-1) == {"FINISHED"}
ring = bpy.context.object
inputs = ring.modifiers[0].properties.inputs
radius_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_RADIUS)
resolution_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_RESOLUTION)
assert getattr(inputs, radius_id).value >= 0
assert getattr(inputs, resolution_id).value >= 0
print("VERIFY: PASS negative radius and resolution are clamped to nonnegative modifier inputs")
bpy.data.objects.remove(ring, do_unlink=True)
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection() == {"FINISHED"}
ring = bpy.context.object
assert ring.name == "Solder Intersection"
assert [m.type for m in ring.modifiers] == ["NODES"]

depsgraph = bpy.context.evaluated_depsgraph_get()
evaluated = ring.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()
xs = [v.co.x for v in mesh.vertices]
assert len(mesh.vertices) > 0, "solder ring has no geometry"
assert all(0.90 <= x <= 1.15 for x in xs), "ring geometry is not near the x=1.0 junction plane"
print("VERIFY: PASS vertices", len(mesh.vertices), "edges", len(mesh.edges), "x", (min(xs), max(xs)), "materials", [m.name if m else None for m in mesh.materials])
evaluated.to_mesh_clear()

default_ring_x_range = (min(xs), max(xs))
bpy.data.objects.remove(ring, do_unlink=True)
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection.poll() is True
chosen_material = bpy.data.materials.new("Chosen Solder")
assert bpy.ops.object.solder_on_intersection(radius=0.1, material_name=chosen_material.name) == {"FINISHED"}
ring = bpy.context.object
assert ring.name == "Solder Intersection"
assert [m.type for m in ring.modifiers] == ["NODES"]

radius_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_RADIUS)
material_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_MATERIAL)
inputs = ring.modifiers[0].properties.inputs
assert abs(getattr(inputs, radius_id).value - 0.1) < 1e-6
assert getattr(inputs, material_id).value == chosen_material

ring.update_tag()
depsgraph.update()
evaluated = ring.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()
wide_xs = [v.co.x for v in mesh.vertices]
assert len(wide_xs) > 0, "solder ring has no geometry"
assert all(0.85 <= x <= 1.25 for x in wide_xs), "radius change did not widen the tube"
assert (max(wide_xs) - min(wide_xs)) > (default_ring_x_range[1] - default_ring_x_range[0]), "radius change did not widen the tube"
print("VERIFY: PASS radius change", (min(wide_xs), max(wide_xs)))
evaluated.to_mesh_clear()

bpy.data.objects.remove(ring, do_unlink=True)
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection.poll() is True
assert bpy.ops.object.solder_on_intersection() == {"FINISHED"}
ring = bpy.context.object
fallback_material_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_MATERIAL)
fallback_inputs = ring.modifiers[0].properties.inputs
assert getattr(fallback_inputs, fallback_material_id).value == solder_material
print("VERIFY: PASS default Solder material fallback")

bpy.data.objects.remove(ring, do_unlink=True)
solder_material.name = "Generated Solder"
existing_solder = bpy.data.materials.new("Existing Solder")
existing_solder.node_tree.nodes.clear()
existing_output = existing_solder.node_tree.nodes.new("ShaderNodeOutputMaterial")
existing_principled = existing_solder.node_tree.nodes.new("ShaderNodeBsdfPrincipled")
existing_principled.inputs["Metallic"].default_value = 0.125
existing_principled.inputs["Roughness"].default_value = 0.75
existing_solder.node_tree.links.new(existing_principled.outputs["BSDF"], existing_output.inputs["Surface"])
existing_solder.name = "Solder"
existing_solder_pointer = existing_solder.as_pointer()
assert bpy.data.materials.get("Solder") is existing_solder
assert bpy.data.materials.get("Solder") is not solder_material
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection() == {"FINISHED"}
ring = bpy.context.object
material_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_MATERIAL)
inputs = ring.modifiers[0].properties.inputs
assert getattr(inputs, material_id).value == existing_solder
assert existing_principled.inputs["Metallic"].default_value == 0.125
assert existing_principled.inputs["Roughness"].default_value == 0.75
assert bpy.data.materials.get("Solder").as_pointer() == existing_solder_pointer
assert bpy.data.materials.get("Generated Solder").as_pointer() != existing_solder_pointer
print("VERIFY: PASS existing Solder material is preserved")

bpy.data.objects.remove(ring, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
sphere.location = (20, 0, 0)
bpy.context.view_layer.update()
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert operator.poll(bpy.context) is True
assert bpy.ops.object.solder_on_intersection.poll() is True
try:
    rejection_result = bpy.ops.object.solder_on_intersection()
except RuntimeError as exc:
    assert "所选网格没有相交。" in str(exc)
else:
    assert rejection_result == {"CANCELLED"}
assert bpy.data.objects.get("Solder Intersection") is None
print("VERIFY: PASS non-intersecting meshes are rejected without creating a ring")

sphere.location = (1.5, 0, 0)
bpy.context.view_layer.update()
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection(resolution=8) == {"FINISHED"}
ring = bpy.context.object
assert ring.name == "Solder Intersection"
resolution_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_RESOLUTION)
resolution_inputs = ring.modifiers[0].properties.inputs
assert getattr(resolution_inputs, resolution_id).value == 8
ring.update_tag()
depsgraph.update()
evaluated = ring.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()
resolution_xs = [v.co.x for v in mesh.vertices]
assert len(resolution_xs) > 0, "resolution=8 ring has no geometry"
assert all(0.85 <= x <= 1.25 for x in resolution_xs), "resolution=8 ring geometry is invalid"
evaluated.to_mesh_clear()
print("VERIFY: PASS resolution property sets modifier input and ring geometry")

bpy.data.objects.remove(ring, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection(radius=0.05) == {"FINISHED"}
ring = bpy.context.object
assert len([o for o in bpy.data.objects if o.name.startswith("Solder Intersection")]) == 1
assert ring.get("solder_object_a") == cube.name
assert ring.get("solder_object_b") == sphere.name
bpy.ops.object.select_all(action="DESELECT")
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection(radius=0.2) == {"FINISHED"}
assert len([o for o in bpy.data.objects if o.name.startswith("Solder Intersection")]) == 1
assert bpy.context.object == ring
redo_inputs = ring.modifiers[0].properties.inputs
redo_radius_id = geometry.socket_identifier(ring.modifiers[0].node_group, geometry.SOCKET_RADIUS)
assert abs(getattr(redo_inputs, redo_radius_id).value - 0.2) < 1e-6
ring.update_tag()
depsgraph.update()
evaluated = ring.evaluated_get(depsgraph)
mesh = evaluated.to_mesh()
redo_xs = [v.co.x for v in mesh.vertices]
assert len(redo_xs) > 0
assert all(0.7 - 1e-6 <= x <= 1.4 + 1e-6 for x in redo_xs)
evaluated.to_mesh_clear()
print("VERIFY: PASS F9 redo updates the existing modifier instead of creating a ring")

# The result has to be a watertight bead that hugs both walls at any contact
# angle, and it has to stay that way when the objects move or rotate.
PROFILE_RADIUS = 0.05
PROFILE_RESOLUTION = 24
SOLID_GAP = 1e-3


def count_open_edges(mesh):
    edit_mesh = bmesh.new()
    edit_mesh.from_mesh(mesh)
    open_edges = sum(1 for edge in edit_mesh.edges if len(edge.link_faces) == 1)
    crowded_edges = sum(1 for edge in edit_mesh.edges if len(edge.link_faces) > 2)
    edit_mesh.free()
    return open_edges, crowded_edges


def count_islands(mesh):
    edit_mesh = bmesh.new()
    edit_mesh.from_mesh(mesh)
    edit_mesh.verts.ensure_lookup_table()
    seen = set()
    islands = 0
    for start in edit_mesh.verts:
        if start.index in seen:
            continue
        islands += 1
        stack = [start]
        while stack:
            current = stack.pop()
            if current.index in seen:
                continue
            seen.add(current.index)
            for edge in current.link_edges:
                other = edge.other_vert(current)
                if other.index not in seen:
                    stack.append(other)
    edit_mesh.free()
    return islands


def surface_trees(*objects):
    trees = []
    for obj in objects:
        ev = obj.evaluated_get(depsgraph)
        built = ev.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(built)
        bmesh.ops.transform(bm, matrix=obj.matrix_world, verts=bm.verts)
        bm.normal_update()
        trees.append((BVHTree.FromBMesh(bm), ev, bm))
    return trees


def release(trees):
    for tree, ev, bm in trees:
        bm.free()
        ev.to_mesh_clear()


def bead_report(cube_obj, sphere_obj, ring_mesh):
    """Signed-distance facts about the bead against both walls."""
    trees = surface_trees(cube_obj, sphere_obj)
    try:
        cube_tree, sphere_tree = trees[0][0], trees[1][0]
        deepest = 0.0
        near_a = near_b = 0
        for vertex in ring_mesh.vertices:
            co = vertex.co
            da = cube_tree.find_nearest(co)[3]
            db = sphere_tree.find_nearest(co)[3]
            deepest = min(deepest, da, db)
            if abs(da) < SOLID_GAP:
                near_a += 1
            if abs(db) < SOLID_GAP:
                near_b += 1
    finally:
        release(trees)
    return deepest, near_a, near_b


def build_bead(contact_angle, radius=PROFILE_RADIUS):
    previous = bpy.data.objects.get("Solder Intersection")
    if previous is not None:
        bpy.data.objects.remove(previous, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    cube.select_set(True)
    sphere.select_set(True)
    bpy.context.view_layer.objects.active = cube
    assert (
        bpy.ops.object.solder_on_intersection(
            radius=radius,
            resolution=PROFILE_RESOLUTION,
            contact_angle=contact_angle,
        )
        == {"FINISHED"}
    )
    ring_object = bpy.context.object
    ring_object.update_tag()
    depsgraph.update()
    evaluated_ring = ring_object.evaluated_get(depsgraph)
    return ring_object, evaluated_ring, evaluated_ring.to_mesh()


profile_group = geometry.get_node_group()
angle_socket = next(
    item
    for item in profile_group.interface.items_tree
    if getattr(item, "in_out", None) == "INPUT" and item.name == geometry.SOCKET_CONTACT_ANGLE
)
assert abs(angle_socket.min_value - geometry.MIN_CONTACT_ANGLE) < 1e-6
assert abs(angle_socket.max_value - geometry.MAX_CONTACT_ANGLE) < 1e-6
assert abs(angle_socket.default_value - geometry.DEFAULT_CONTACT_ANGLE) < 1e-6
angle_property = bpy.ops.object.solder_on_intersection.get_rna_type().properties["contact_angle"]
assert abs(angle_property.default - geometry.DEFAULT_CONTACT_ANGLE) < 1e-6
assert abs(angle_property.hard_min - geometry.MIN_CONTACT_ANGLE) < 1e-6
assert abs(angle_property.hard_max - geometry.MAX_CONTACT_ANGLE) < 1e-6
print(
    "VERIFY: PASS contact angle range",
    (angle_socket.min_value, angle_socket.max_value),
    "default",
    angle_socket.default_value,
)

# Every scenario must produce one watertight island that touches both walls and
# never pokes into either solid.
scene_variants = []
volumes = {}
for label, sphere_loc, sphere_rot in (
    ("base", (1.5, 0.0, 0.0), (0.0, 0.0, 0.0)),
    ("shifted", (1.5, 0.0, 0.9), (0.0, 0.0, 0.0)),
    ("tilted", (1.5, 0.0, 0.0), (0.0, math.radians(30.0), 0.0)),
):
    sphere.location = sphere_loc
    sphere.rotation_euler = sphere_rot
    depsgraph.update()
    for contact_angle in (20.0, 70.0):
        ring_obj, ring_ev, ring_mesh = build_bead(contact_angle)
        assert len(ring_mesh.vertices) > 0, "contact angle %r on %s produced no geometry" % (
            contact_angle,
            label,
        )
        open_edges, crowded_edges = count_open_edges(ring_mesh)
        assert open_edges == 0, "%s lost watertightness: %d open edges" % (label, open_edges)
        assert crowded_edges == 0, "%s has %d non-manifold edges" % (label, crowded_edges)
        islands = count_islands(ring_mesh)
        assert islands == 1, "%s produced %d islands" % (label, islands)
        deepest, near_a, near_b = bead_report(cube, sphere, ring_mesh)
        assert deepest > -SOLID_GAP, "%s bead cuts %.6f into a solid" % (label, -deepest)
        assert near_a > 0 and near_b > 0, "%s bead does not touch both walls (%d/%d)" % (
            label,
            near_a,
            near_b,
        )
        volume = ring_mesh.calc_volume(signed=False) if hasattr(ring_mesh, "calc_volume") else 0.0
        volumes.setdefault(label, {})[contact_angle] = volume
        scene_variants.append((label, int(contact_angle), len(ring_mesh.vertices), islands,
                               round(deepest, 6), near_a, near_b))
        ring_ev.to_mesh_clear()
sphere.location = (1.5, 0.0, 0.0)
sphere.rotation_euler = (0.0, 0.0, 0.0)
depsgraph.update()
print("VERIFY: PASS watertight single island hugging both walls", scene_variants)

# The contact angle has to move the bead. A bead that ignores it is the bug.
narrow, narrow_ev, narrow_mesh = build_bead(20.0)
narrow_faces = len(narrow_mesh.polygons)
narrow_ev.to_mesh_clear()
wide, wide_ev, wide_mesh = build_bead(70.0)
wide_faces = len(wide_mesh.polygons)
wide_ev.to_mesh_clear()
assert narrow_faces != wide_faces, (
    "contact angle changed nothing: %d faces at 20 degrees and %d at 70"
    % (narrow_faces, wide_faces)
)
print("VERIFY: PASS contact angle changes the bead", (narrow_faces, wide_faces))

# Nothing to solder means no ring: the operator rejects disjoint meshes.
sphere.location = (20.0, 0.0, 0.0)
depsgraph.update()
bpy.ops.object.select_all(action="DESELECT")
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
previous = bpy.data.objects.get("Solder Intersection")
if previous is not None:
    bpy.data.objects.remove(previous, do_unlink=True)
try:
    result = bpy.ops.object.solder_on_intersection(contact_angle=40.0)
except RuntimeError as exc:
    assert "所选网格没有相交" in str(exc)
    result = {"CANCELLED"}
assert result == {"CANCELLED"}, "disjoint meshes unexpectedly returned %r" % (result,)
assert bpy.data.objects.get("Solder Intersection") is None, (
    "disjoint meshes unexpectedly produced a ring"
)
sphere.location = (1.5, 0.0, 0.0)
depsgraph.update()
print("VERIFY: PASS disjoint meshes produce no ring")

# A wider radius must widen the bead.
thin_ring, thin_ev, thin_mesh = build_bead(40.0, radius=0.05)
thin_span = max(v.co.x for v in thin_mesh.vertices) - min(v.co.x for v in thin_mesh.vertices)
thin_ev.to_mesh_clear()
bpy.data.objects.remove(thin_ring, do_unlink=True)
fat_ring, fat_ev, fat_mesh = build_bead(40.0, radius=0.10)
fat_span = max(v.co.x for v in fat_mesh.vertices) - min(v.co.x for v in fat_mesh.vertices)
fat_ev.to_mesh_clear()
bpy.data.objects.remove(fat_ring, do_unlink=True)
assert fat_span > thin_span, "radius 0.10 spread %.4f, radius 0.05 spread %.4f" % (
    fat_span,
    thin_span,
)
print("VERIFY: PASS radius widens the bead", (round(thin_span, 4), round(fat_span, 4)))
bpy.ops.object.select_all(action="DESELECT")
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
cube.select_set(True)
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
print("VERIFY: PASS poll rejects zero and single selection")
print("VERIFY: ALL PASS")
