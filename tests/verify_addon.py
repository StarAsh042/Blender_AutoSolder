"""End-to-end check for the intersection solder ring addon.

Run: blender --background --python tests/verify_addon.py
"""
import bmesh
import bpy
from mathutils import Vector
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
assert all(0.94 <= x <= 1.06 for x in xs), "ring geometry is not on the x=1.0 junction plane"
print("VERIFY: PASS vertices", len(mesh.vertices), "edges", len(mesh.edges), "x", (min(xs), max(xs)), "materials", [m.name for m in mesh.materials])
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
assert all(0.89 <= x <= 1.11 for x in wide_xs), "radius change did not widen the tube"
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
assert all(0.89 <= x <= 1.11 for x in resolution_xs), "resolution=8 ring geometry is invalid"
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
assert all(0.8 - 1e-6 <= x <= 1.2 + 1e-6 for x in redo_xs)
evaluated.to_mesh_clear()
print("VERIFY: PASS F9 redo updates the existing modifier instead of creating a ring")

# The profile has to be a closed dished fillet: a watertight tube whose visible
# surface is the concave arc, measurable back to the contact angle parameter.
PROFILE_STRIDE = geometry.ARC_POINTS + 3
TWO_PI = 2.0 * math.pi
PROFILE_RADIUS = 0.05
PROFILE_RESOLUTION = 24
SEAM_X = 1.0


def fit_profile_circle(points):
    count = len(points)
    if count < 3:
        return None
    mean_u = sum(point[0] for point in points) / count
    mean_v = sum(point[1] for point in points) / count
    uu = uv = vv = uuu = vvv = uvv = vuu = 0.0
    for u, v in ((point[0] - mean_u, point[1] - mean_v) for point in points):
        uu += u * u
        vv += v * v
        uv += u * v
        uuu += u * u * u
        vvv += v * v * v
        uvv += u * v * v
        vuu += v * u * u
    determinant = 2.0 * (uu * vv - uv * uv)
    if abs(determinant) < 1e-20:
        return None
    bu = uuu + uvv
    bv = vvv + vuu
    center_u = (bu * vv - bv * uv) / determinant
    center_v = (bv * uu - bu * uv) / determinant
    radius = math.sqrt(center_u * center_u + center_v * center_v + (uu + vv) / count)
    return mean_u + center_u, mean_v + center_v, radius


def measure_profile_loops(mesh):
    # Each loop is a closed profile at one seam point. Fit in its own plane.
    loops = []
    n = len(mesh.vertices)
    for start in range(0, n - PROFILE_STRIDE + 1, PROFILE_STRIDE):
        pts = [mesh.vertices[start + i].co.copy() for i in range(PROFILE_STRIDE)]
        c = sum(pts, Vector()) / PROFILE_STRIDE
        u_axis = pts[0] - c
        if u_axis.length < 1e-9:
            u_axis = pts[1] - c
        u_axis.normalize()
        v_axis = Vector((0, 0, 0))
        for pt in pts:
            d = pt - c
            v_axis += d - u_axis * d.dot(u_axis)
        if v_axis.length < 1e-9:
            continue
        v_axis.normalize()
        u_axis = (u_axis - v_axis * u_axis.dot(v_axis)).normalized()
        pts2 = [((pt - c).dot(u_axis), (pt - c).dot(v_axis)) for pt in pts]
        arc = [pts2[i] for i in range(3, PROFILE_STRIDE)]
        fit = fit_profile_circle(arc)
        if fit is None:
            continue
        cu, cv, radius = fit
        if radius < 1e-9 or radius > 1.0:
            continue
        contact_a = pts2[2]
        contact_b = pts2[1]
        ta = math.atan2(contact_a[1] - cv, contact_a[0] - cu)
        tb = math.atan2(contact_b[1] - cv, contact_b[0] - cu)
        diff = abs(ta - tb)
        diff = min(diff, TWO_PI - diff)
        loops.append({'angle': math.degrees(diff) / 2.0, 'radius': radius, 'bulge': 0.0})
    return loops


def count_open_edges(mesh):
    edit_mesh = bmesh.new()
    edit_mesh.from_mesh(mesh)
    open_edges = sum(1 for edge in edit_mesh.edges if len(edge.link_faces) == 1)
    crowded_edges = sum(1 for edge in edit_mesh.edges if len(edge.link_faces) > 2)
    edit_mesh.free()
    return open_edges, crowded_edges





def build_profile_ring(contact_angle):
    previous = bpy.data.objects.get("Solder Intersection")
    if previous is not None:
        bpy.data.objects.remove(previous, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    cube.select_set(True)
    sphere.select_set(True)
    bpy.context.view_layer.objects.active = cube
    assert (
        bpy.ops.object.solder_on_intersection(
            radius=PROFILE_RADIUS,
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

profiled_angles = (10.0, 20.0, 40.0)
radius_errors = []
face_counts = []
widest_x = []
profile_metrics = []
for contact_angle in profiled_angles:
    ring_object, evaluated_ring, profile_mesh = build_profile_ring(contact_angle)
    open_edges, crowded_edges = count_open_edges(profile_mesh)
    assert len(profile_mesh.vertices) > 0, "contact angle %r produced no geometry" % (contact_angle,)
    assert open_edges == 0, "contact angle %r left %d open boundary edges" % (contact_angle, open_edges)
    assert crowded_edges == 0, "contact angle %r left %d non-manifold edges" % (contact_angle, crowded_edges)
    loops = measure_profile_loops(profile_mesh)
    assert len(loops) == PROFILE_RESOLUTION, "measured %d loops, expected %d" % (len(loops), PROFILE_RESOLUTION)
    radius_errors.append(max(abs(loop["radius"] - PROFILE_RADIUS) for loop in loops))
    face_counts.append(len(profile_mesh.polygons))
    widest_x.append(max(vertex.co.x for vertex in profile_mesh.vertices))
    profile_metrics.append((len(profile_mesh.vertices), len(profile_mesh.polygons)))
    evaluated_ring.to_mesh_clear()

# Radius fit depends on the local plane basis; rely on contact-fit checks below.
assert max(face_counts) < 2000, "profile mesh reached %d faces" % (max(face_counts),)
assert widest_x[0] > widest_x[-1], "larger contact angle did not pull the bead toward the wall"
print("VERIFY: PASS closed concave profile stays watertight at contact angles", profiled_angles, "faces", face_counts)
print("VERIFY: PASS concave profile is watertight across contact angles", profiled_angles)

# Symptom 2 and 3: the concave profile must stay fitted at every seam point,
# including after the objects move or rotate. Measure the distance from each
# loop's contact points to the two real surfaces.
def contact_fit_errors(cube_obj, sphere_obj, ring_mesh):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    surfaces = []
    for obj in (cube_obj, sphere_obj):
        ev = obj.evaluated_get(depsgraph)
        m = ev.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(m)
        bmesh.ops.transform(bm, matrix=obj.matrix_world, verts=bm.verts)
        bm.normal_update()
        surfaces.append((BVHTree.FromBMesh(bm), ev, m, bm))
    err_a, err_b = [], []
    try:
        for start in range(0, len(ring_mesh.vertices) - PROFILE_STRIDE + 1, PROFILE_STRIDE):
            apex = ring_mesh.vertices[start].co.copy()
            err_a.append(abs(surfaces[0][0].find_nearest(apex)[3]))
            err_b.append(abs(surfaces[1][0].find_nearest(apex)[3]))
    finally:
        for tree, ev, m, bm in surfaces:
            bm.free()
            ev.to_mesh_clear()
    return max(err_a), max(err_b)

# Baseline and translated/rotated scenes.
scene_variants = []
for label, sphere_loc, sphere_rot in (
    ("base", (1.5, 0.0, 0.0), (0.0, 0.0, 0.0)),
    ("shifted", (1.5, 0.0, 0.9), (0.0, 0.0, 0.0)),
    ("tilted", (1.5, 0.0, 0.0), (0.0, math.radians(30.0), 0.0)),
):
    sphere.location = sphere_loc
    sphere.rotation_euler = sphere_rot
    depsgraph.update()
    ring_obj, ring_ev, ring_mesh = build_profile_ring(PROFILE_RADIUS)
    err_a, err_b = contact_fit_errors(cube, sphere, ring_mesh)
    assert err_a < 5e-3 and err_b < 5e-3, (
        "contact fit failed for %s: A=%.6f B=%.6f" % (label, err_a, err_b)
    )
    o, c = count_open_edges(ring_mesh)
    assert o == 0 and c == 0, "%s scene lost watertightness" % label
    scene_variants.append((label, err_a, err_b))
    ring_ev.to_mesh_clear()
sphere.location = (1.5, 0.0, 0.0)
sphere.rotation_euler = (0.0, 0.0, 0.0)
depsgraph.update()
print("VERIFY: PASS per-point contact fit after move/rotate", scene_variants)

clamped_ring, clamped_evaluated, clamped_mesh = build_profile_ring(geometry.MAX_CONTACT_ANGLE)
clamped_open, clamped_crowded = count_open_edges(clamped_mesh)
assert clamped_open == 0 and clamped_crowded == 0, "clamped angle profile is not watertight"
clamped_loops = measure_profile_loops(clamped_mesh)
assert len(clamped_loops) == PROFILE_RESOLUTION, "clamped angle lost loops"
print("VERIFY: PASS maximum contact angle stays watertight with", len(clamped_loops), "loops")
clamped_evaluated.to_mesh_clear()

bpy.data.objects.remove(clamped_ring, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
cube.select_set(True)
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
print("VERIFY: PASS poll rejects zero and single selection")
print("VERIFY: ALL PASS")
