"""End-to-end check for the six-area voxel solder pipeline (PR11).

Run: blender --background --python tests/verify_addon.py
"""
import bmesh
import bpy
from mathutils import Matrix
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
main_group = geometry.get_node_group()
group_frames = [node.label for node in main_group.nodes if node.type == "FRAME"]
assert group_frames == list(geometry.FRAME_LABELS), group_frames
assert len(group_frames) == 8 and len(set(group_frames)) == 8
assert all(any("\u4e00" <= ch <= "\u9fff" for ch in label) for label in group_frames)
subgroups = [node for node in main_group.nodes if node.bl_idname == "GeometryNodeGroup"]
assert [node.node_tree.name for node in subgroups] == list(geometry.ACTIVE_SUBGROUP_NAMES)
assert all(node.node_tree is not None for node in subgroups)
print("VERIFY: PASS real sub-groups", [node.node_tree.name for node in subgroups])
all_groups = [main_group] + [node.node_tree for node in subgroups]
for grp in all_groups:
    unlabeled = [node.name for node in grp.nodes if not node.label or not any("\u4e00" <= ch <= "\u9fff" for ch in node.label)]
    assert not unlabeled, f"{grp.name} has unlabeled nodes: {unlabeled}"
print("VERIFY: PASS node labels")

# Every link in every node group must be valid (no red warning triangles).
for grp in all_groups:
    for link in grp.links:
        assert link.is_valid, (
            f"{grp.name}: invalid link {link.from_node.name}.{link.from_socket.name} "
            f"-> {link.to_node.name}.{link.to_socket.name}"
        )
print("VERIFY: PASS all links valid")


# --- PR11 item 2: deterministic left-to-right pipeline, no frame/node overlap. ---
frame_nodes = [n for n in main_group.nodes if n.type == "FRAME"]
frame_nodes.sort(key=lambda n: n.location.x)
assert [f.label for f in frame_nodes] == list(geometry.FRAME_LABELS)
for left, right in zip(frame_nodes, frame_nodes[1:]):
    assert left.location.x + left.width <= right.location.x, (
        "frame overlap: %s ends %.0f, %s starts %.0f" % (
            left.label, left.location.x + left.width, right.label, right.location.x)
    )
print("VERIFY: PASS frame order and no frame overlap")

overlap_report = []
for grp in all_groups:
    ordinary = [n for n in grp.nodes if n.type != "FRAME"]
    for i in range(len(ordinary)):
        for j in range(i + 1, len(ordinary)):
            a, b = ordinary[i], ordinary[j]
            if a.parent != b.parent:
                continue
            if (a.location.x < b.location.x + b.width and b.location.x < a.location.x + a.width and
                    a.location.y < b.location.y + b.height and b.location.y < a.location.y + a.height):
                overlap_report.append((grp.name, a.name, b.name))
assert not overlap_report, "overlapping nodes: %s" % (overlap_report,)
print("VERIFY: PASS no node overlap")

# --- PR11 item 3: material is its own dedicated subgroup. ---
material_group_name = geometry.SUBGROUP_NAMES[6]
assert material_group_name == "子组 设置焊锡材质"
material_group = bpy.data.node_groups[material_group_name]
assert any(n.bl_idname == "GeometryNodeSetMaterial" for n in material_group.nodes)
mat_instance = subgroups[6] if len(subgroups) > 6 else None
assert mat_instance is not None and mat_instance.node_tree is material_group
mat_link = [link for link in main_group.links if link.to_socket == mat_instance.inputs["材质"]]
assert len(mat_link) == 1 and mat_link[0].from_node.bl_idname == "NodeGroupInput"
print("VERIFY: PASS dedicated material subgroup")

# --- PR11 item 1: physical edge climb structure. ---
climb = bpy.data.node_groups[geometry.SUBGROUP_NAMES[2]]
climb_types = [n.bl_idname for n in climb.nodes]
assert climb_types.count("GeometryNodeSetPosition") == geometry.ARC_LAYERS * 2, (
    f"need {geometry.ARC_LAYERS} climb layers per wall, "
    f"got {climb_types.count('GeometryNodeSetPosition') // 2}"
)
assert "GeometryNodeJoinGeometry" in climb_types
assert "GeometryNodeCurveToPoints" in climb_types

# Orientation independence: the climb direction is built from the two sampled
# world normals only.  The old tangent cross product degenerated whenever the
# tangent and the bisector lined up, so it must be gone.
assert not any(n.bl_idname == "ShaderNodeVectorMath" and n.operation == "CROSS_PRODUCT" for n in climb.nodes), (
    "the tangent cross product is orientation dependent and must not come back"
)
assert any(n.bl_idname == "ShaderNodeVectorMath" and n.operation == "DOT_PRODUCT" for n in climb.nodes)

# Normals are sampled per face and read back by index, in world space.
assert climb_types.count("GeometryNodeSampleNearest") == 2
assert climb_types.count("GeometryNodeSampleIndex") == 2
for node in climb.nodes:
    if node.bl_idname == "GeometryNodeSampleIndex":
        assert node.data_type == "FLOAT_VECTOR" and node.domain == "FACE", node.name
    if node.bl_idname == "GeometryNodeSampleNearest":
        # Default POINT domain returns a vertex index, but the face lookup above
        # consumes a face index.  Mixing the two reads unrelated faces, which is
        # what flattened the climb vectors in the shipped build.
        assert node.domain == "FACE", (
            f"{node.name}: SampleNearest must use FACE domain to feed a FACE SampleIndex, "
            f"got {node.domain}"
        )
for node in climb.nodes:
    if node.bl_idname == "GeometryNodeTransform":
        assert node.inputs["Translation"].is_linked, f"{node.name}: wall must be moved into world space"
        assert node.inputs["Rotation"].is_linked, f"{node.name}: wall rotation must be applied"

# Offsets read buffered attributes, so they cannot feed back into the normals.
assert climb_types.count("GeometryNodeStoreNamedAttribute") == 4
assert climb_types.count("GeometryNodeInputNamedAttribute") == 4 * geometry.ARC_LAYERS
for attribute in (geometry.CLIMB_ATTR_A, geometry.CLIMB_ATTR_B,
                  geometry.LIFT_ATTR_A, geometry.LIFT_ATTR_B):
    stores = [
        n for n in climb.nodes
        if n.bl_idname == "GeometryNodeStoreNamedAttribute"
        and n.inputs["Name"].default_value == attribute
    ]
    assert len(stores) == 1, f"missing stored attribute {attribute}"
    readers = [
        n for n in climb.nodes
        if n.bl_idname == "GeometryNodeInputNamedAttribute"
        and n.inputs["Name"].default_value == attribute
    ]
    assert len(readers) == geometry.ARC_LAYERS, (
        f"{attribute} must be read by {geometry.ARC_LAYERS} layers, got {len(readers)}"
    )

# Physics: the leg ratio must follow the arc fillet relation, not a fixed pair.
assert not hasattr(geometry, "SPREAD_FACTOR") and not hasattr(geometry, "FLATTEN_FACTOR")
assert 0.0 < geometry.CONTACT_ANGLE_DEG < 90.0
assert abs(geometry.CONTACT_SIN - math.sin(math.radians(geometry.CONTACT_ANGLE_DEG))) < 1e-12
assert geometry.LEG_RATIO_MIN < geometry.LEG_RATIO_MAX
assert geometry.THICK_RATIO_MIN < geometry.THICK_RATIO_MAX


def fillet_ratios(psi_deg):
    """Closed form of the arc fillet relation the node tree evaluates."""
    theta = math.radians(geometry.CONTACT_ANGLE_DEG)
    half = math.radians(psi_deg) / 2.0
    leg = math.sin(theta) / math.tan(half)
    thick = math.sin(theta) / math.sin(half)
    leg = min(geometry.LEG_RATIO_MAX, max(geometry.LEG_RATIO_MIN, leg))
    thick = min(geometry.THICK_RATIO_MAX, max(geometry.THICK_RATIO_MIN, thick))
    return leg, thick


# Sharper corners must climb further: that is the thin-to-thick transition.
previous_leg = None
for psi in (150.0, 120.0, 90.0, 60.0, 30.0):
    leg, thick = fillet_ratios(psi)
    if previous_leg is not None:
        assert leg > previous_leg, f"leg must grow as psi shrinks (psi={psi})"
    previous_leg = leg
leg_90, thick_90 = fillet_ratios(90.0)
assert abs(thick_90 / leg_90 - math.sqrt(2.0)) < 1e-6, "thick/leg must equal sec(psi/2)"

# The emitted cross-section itself: the old profile put the interior outside the
# chord (a convex bulge), so these properties are what a real meniscus has.
profile = geometry.arc_profile()
assert len(profile) == geometry.ARC_LAYERS
assert profile[0][0] == 1.0 and profile[0][1] == 0.0, "must anchor at the wall contact point"
assert profile[-1][0] == 0.0 and profile[-1][1] == 1.0, "must anchor at the board contact point"
assert all(profile[i][0] > profile[i + 1][0] for i in range(len(profile) - 1)), "along must fall monotonically"
assert all(profile[i][1] < profile[i + 1][1] for i in range(len(profile) - 1)), "across must rise monotonically"
assert all(0.0 <= along <= 1.0 and 0.0 <= across <= 1.0 for along, across in profile)
inner = profile[1:-1]
assert max(along + across for along, across in inner) < 1.0 - 1e-6, (
    "interior layers must sit inside the chord; a value of 1.0 or more is the convex bulge bug"
)
assert min(along + across for along, across in inner) > 0.5, "interior must not collapse onto the corner"
for index, (along, across) in enumerate(profile):
    mirror_along, mirror_across = profile[len(profile) - 1 - index]
    assert abs(across - mirror_along) < 1e-9 and abs(along - mirror_across) < 1e-9, (
        f"layer {index} must mirror layer {len(profile) - 1 - index} across the wedge bisector"
    )

# The node tree constants must match that closed form.
for operation, constant in (("MULTIPLY", geometry.CONTACT_SIN), ("MAXIMUM", geometry.LEG_RATIO_MIN),
                            ("MINIMUM", geometry.LEG_RATIO_MAX), ("MAXIMUM", geometry.THICK_RATIO_MIN),
                            ("MINIMUM", geometry.THICK_RATIO_MAX)):
    matches = [
        n for n in climb.nodes
        if n.bl_idname == "ShaderNodeMath" and n.operation == operation
        and any(
            abs(socket.default_value - constant) < 1e-6
            for socket in n.inputs if socket.type == "VALUE" and not socket.is_linked
        )
    ]
    assert matches, f"climb graph is missing a {operation} node pinned to {constant}"
voxel = bpy.data.node_groups[geometry.SUBGROUP_NAMES[3]]
assert "点" in [item.name for item in voxel.interface.items_tree if item.item_type == "SOCKET" and item.in_out == "INPUT"]
print(f"VERIFY: PASS physical edge climb structure (leg/R at 90 deg = {leg_90:.4f})")

# The climb subgroup's Sample Position inputs must be fed by a vector output,
# never by geometry (Geometry -> Vector is the red-link bug from the screenshot).
climb_group = bpy.data.node_groups[geometry.SUBGROUP_NAMES[2]]
for sample in [
    n for n in climb_group.nodes
    if n.bl_idname in {"GeometryNodeSampleNearest", "GeometryNodeSampleNearestSurface"}
]:
    sample_links = [link for link in climb_group.links if link.to_socket == sample.inputs["Sample Position"]]
    assert len(sample_links) == 1, f"{sample.name} must have exactly one Sample Position link"
    source = sample_links[0].from_socket
    assert source.bl_idname == "NodeSocketVector", (
        f"{sample.name}: Sample Position source is {source.bl_idname}, expected NodeSocketVector"
    )
    assert sample_links[0].from_node.bl_idname == "GeometryNodeInputPosition", (
        f"{sample.name}: Sample Position must come from GeometryNodeInputPosition"
    )
print("VERIFY: PASS climb sample position vector")

# Node layout: every ordinary child of a frame snaps to the deterministic grid.
GRID = geometry.GRID_STEP
for grp in all_groups:
    for node in grp.nodes:
        if node.type == "FRAME":
            continue
        x, y = node.location.x, node.location.y
        assert abs(x - round(x / GRID) * GRID) <= 1, f"{grp.name}/{node.name}: x={x} off grid"
        assert abs(y - round(y / GRID) * GRID) <= 1, f"{grp.name}/{node.name}: y={y} off grid"
        assert node.width >= geometry.NODE_WIDTH_MIN, f"{grp.name}/{node.name}: width {node.width} too small"
print("VERIFY: PASS node layout grid")

# Labels must fit inside the node width (no truncated Chinese labels).
for grp in all_groups:
    for node in grp.nodes:
        if node.type == "FRAME":
            continue
        needed = geometry.label_width(node.label, cap=False)
        assert node.width >= needed, (
            f"{grp.name}/{node.name}: label {node.label!r} needs width {needed}, got {node.width}"
        )
print("VERIFY: PASS full node labels")

operator_props = bpy.ops.object.solder_on_intersection.get_rna_type().properties
assert bpy.types.OBJECT_OT_solder_on_intersection.bl_description == "沿两个选中的闭合网格的交界线创建焊锡环。"
assert bpy.types.OBJECT_OT_solder_on_intersection.bl_label == "交界线焊锡"
assert not any("角" in prop.name for prop in operator_props)
material_enum = solder_operator.material_items(None, None)
assert material_enum[0] == ("DEFAULT", "默认（焊锡）", "使用默认焊锡材质。"), material_enum[0]
print("VERIFY: PASS operator labels, descriptions and enum text are localized")
assert issubclass(panel, bpy.types.Panel)
assert "Blender_AutoSolder" in str(sys.modules[panel.__module__].__file__)


class PanelRecorder:
    def __init__(self):
        self.operators = []
        self.props = []
        self.labels = []

    def label(self, text="", **kwargs):
        self.labels.append(text)

    def operator(self, idname, **kwargs):
        self.operators.append(idname)
        return type("Props", (), {})()

    def prop(self, data, name, **kwargs):
        self.props.append((data, name))


class FakePanel:
    def __init__(self):
        self.layout = PanelRecorder()


fake_panel = FakePanel()
panel.draw(fake_panel, bpy.context)
assert fake_panel.layout.operators == ["object.solder_on_intersection"]
assert [name for _, name in fake_panel.layout.props] == ["solder_radius", "solder_resolution", "solder_climb", "solder_material_name"]
assert all(data == bpy.context.scene for data, _ in fake_panel.layout.props)
assert not hasattr(operator, "invoke") or operator.invoke == bpy.types.Operator.invoke
print("VERIFY: PASS inline panel params")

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
assert group["schema_version"] == geometry.SCHEMA_VERSION
# The climb subgroup changed shape (face-domain sampling, concave meniscus
# profile, narrower field radius), so every cached graph from an older schema
# must be rebuilt instead of reused.
assert geometry.SCHEMA_VERSION >= 9, "climb layout changed, schema version must be bumped"
interface_item_by_name = {
    item.name: item
    for item in group.interface.items_tree
    if item.item_type == "SOCKET"
}
assert set(interface_item_by_name) == {
    geometry.SOCKET_OBJECT_A,
    geometry.SOCKET_OBJECT_B,
    geometry.SOCKET_RADIUS,
    geometry.SOCKET_RESOLUTION,
    geometry.SOCKET_CLIMB,
    geometry.SOCKET_MATERIAL,
    "几何",
}
assert interface_item_by_name[geometry.SOCKET_RADIUS].min_value == 0.0
assert interface_item_by_name[geometry.SOCKET_RESOLUTION].min_value == 0
assert interface_item_by_name[geometry.SOCKET_CLIMB].min_value == 0.0
assert interface_item_by_name[geometry.SOCKET_CLIMB].max_value == 1.0
assert interface_item_by_name[geometry.SOCKET_OBJECT_A].hide_in_modifier is True
assert interface_item_by_name[geometry.SOCKET_OBJECT_B].hide_in_modifier is True
assert interface_item_by_name[geometry.SOCKET_RADIUS].hide_in_modifier is False
assert interface_item_by_name[geometry.SOCKET_RESOLUTION].hide_in_modifier is False
assert interface_item_by_name[geometry.SOCKET_MATERIAL].hide_in_modifier is False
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
node_types = [node.bl_idname for node in group.nodes]
assert not any("GridBoolean" in name for name in node_types)
assert any(node.bl_idname == "GeometryNodeSetShadeSmooth" for grp in all_groups for node in grp.nodes)
print("VERIFY: PASS key parameters exposed")

voxel_group = bpy.data.node_groups[geometry.SUBGROUP_NAMES[3]]
voxel_types = [node.bl_idname for node in voxel_group.nodes]
assert "GeometryNodePointsToSDFGrid" in voxel_types
assert "GeometryNodeCurveToMesh" not in voxel_types
print("VERIFY: PASS direct curve voxel")
backup = bpy.data.node_groups.get(geometry.BACKUP_SUBGROUP_NAME)
assert backup is not None
assert "GeometryNodeCurveToMesh" in [node.bl_idname for node in backup.nodes]
assert all(node.node_tree is not backup for node in subgroups)
print("VERIFY: PASS soft tube backup")
climb_group = bpy.data.node_groups[geometry.SUBGROUP_NAMES[2]]
climb_types = [node.bl_idname for node in climb_group.nodes]
assert "GeometryNodeSampleNearest" in climb_types
assert "GeometryNodeSetPosition" in climb_types
print("VERIFY: PASS climb sub-group")
reserved = [bpy.data.node_groups[geometry.SUBGROUP_NAMES[i]] for i in (4, 5)]
for grp in reserved:
    node_types_local = [node.bl_idname for node in grp.nodes]
    assert node_types_local.count("NodeGroupInput") == 1 and node_types_local.count("NodeGroupOutput") == 1
    assert any(node.type == "FRAME" for node in grp.nodes)
print("VERIFY: PASS reserved sub-groups")
print("VERIFY: PASS six-area graph has no internal cut or contact angle")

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
assert all(0.80 <= x <= 1.20 for x in xs), "ring geometry is not near the x=1.0 junction plane"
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
assert all(0.70 <= x <= 1.30 for x in wide_xs), "radius change did not widen the tube"
assert (max(wide_xs) - min(wide_xs)) > (default_ring_x_range[1] - default_ring_x_range[0]), "radius change did not widen the tube"
print("VERIFY: PASS radius change", (min(wide_xs), max(wide_xs)))
evaluated.to_mesh_clear()

bpy.data.objects.remove(ring, do_unlink=True)
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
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
print("VERIFY: PASS disjoint meshes produce no ring")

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
assert all(0.70 <= x <= 1.30 for x in resolution_xs), "resolution=8 ring geometry is invalid"
evaluated.to_mesh_clear()
print("VERIFY: PASS resolution property sets modifier input and ring geometry")

bpy.data.objects.remove(ring, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection(radius=0.05) == {"FINISHED"}
ring = bpy.context.object
initial_evaluated = ring.evaluated_get(depsgraph)
initial_mesh = initial_evaluated.to_mesh()
initial_xs = [v.co.x for v in initial_mesh.vertices]
assert initial_xs, "radius=0.05 ring has no geometry"
initial_span = max(initial_xs) - min(initial_xs)
initial_evaluated.to_mesh_clear()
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
# The redo must rebuild the bead at the new radius, not merely keep the old one.
# Measured on this scene: radius 0.05 spans ~0.10, radius 0.2 spans ~0.69 (fresh
# build [0.5132, 1.2112], in-place redo [0.4881, 1.2105]).  Assert the physical
# relations rather than a run-specific envelope.
redo_span = max(redo_xs) - min(redo_xs)
assert all(0.30 - 1e-6 <= x <= 1.60 + 1e-6 for x in redo_xs), (min(redo_xs), max(redo_xs))
assert redo_span > 2.0 * initial_span, (
    f"radius 0.05 span {initial_span:.4f} did not grow to radius 0.2 span {redo_span:.4f}"
)
assert 0.80 <= (min(redo_xs) + max(redo_xs)) / 2.0 <= 1.30, "the bead must stay centred on the seam"
evaluated.to_mesh_clear()
print("VERIFY: PASS F9 redo updates the existing modifier instead of creating a ring")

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


def build_bead(radius=PROFILE_RADIUS, climb=0.5):
    previous = bpy.data.objects.get("Solder Intersection")
    if previous is not None:
        bpy.data.objects.remove(previous, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    cube.select_set(True)
    sphere.select_set(True)
    bpy.context.view_layer.objects.active = cube
    assert (
        bpy.ops.object.solder_on_intersection(radius=radius, resolution=PROFILE_RESOLUTION, climb=climb)
        == {"FINISHED"}
    )
    ring_object = bpy.context.object
    ring_object.update_tag()
    depsgraph.update()
    evaluated_ring = ring_object.evaluated_get(depsgraph)
    return ring_object, evaluated_ring, evaluated_ring.to_mesh()


scene_variants = []
for label, sphere_loc, sphere_rot in (
    ("base", (1.5, 0.0, 0.0), (0.0, 0.0, 0.0)),
    ("shifted", (1.5, 0.0, 0.9), (0.0, 0.0, 0.0)),
    ("tilted", (1.5, 0.0, 0.0), (0.0, math.radians(30.0), 0.0)),
):
    sphere.location = sphere_loc
    sphere.rotation_euler = sphere_rot
    depsgraph.update()
    ring_obj, ring_ev, ring_mesh = build_bead()
    assert len(ring_mesh.vertices) > 0, f"{label} produced no geometry"
    open_edges, crowded_edges = count_open_edges(ring_mesh)
    assert open_edges == 0, f"{label} lost watertightness: {open_edges} open edges"
    assert crowded_edges == 0, f"{label} has {crowded_edges} non-manifold edges"
    islands = count_islands(ring_mesh)
    assert islands == 1, f"{label} produced {islands} islands"
    _, near_a, near_b = bead_report(cube, sphere, ring_mesh)
    assert near_a > 0 and near_b > 0, f"{label} bead does not touch both walls ({near_a}/{near_b})"
    smooth_count = sum(1 for poly in ring_mesh.polygons if poly.use_smooth)
    assert smooth_count == len(ring_mesh.polygons), f"{label} voxel bead is not smooth shaded"
    scene_variants.append((label, len(ring_mesh.vertices), islands, near_a, near_b, smooth_count))
    ring_ev.to_mesh_clear()
sphere.location = (1.5, 0.0, 0.0)
sphere.rotation_euler = (0.0, 0.0, 0.0)
depsgraph.update()
print("VERIFY: PASS watertight single smooth voxel bead", scene_variants)

# Zero radius must return an empty result quickly instead of triggering a huge grid.
bpy.data.objects.remove(bpy.context.object, do_unlink=True)
cube.select_set(True)
sphere.select_set(True)
bpy.context.view_layer.objects.active = cube
assert bpy.ops.object.solder_on_intersection(radius=0.0) == {"FINISHED"}
zero_ring = bpy.context.object
zero_ring.update_tag()
depsgraph.update()
zero_ev = zero_ring.evaluated_get(depsgraph)
zero_mesh = zero_ev.to_mesh()
assert len(zero_mesh.vertices) == 0, "radius=0 should produce empty geometry"
zero_ev.to_mesh_clear()
bpy.data.objects.remove(zero_ring, do_unlink=True)
print("VERIFY: PASS zero radius returns empty geometry without voxel work")

# A wider radius must widen the bead.
thin_ring, thin_ev, thin_mesh = build_bead(radius=0.05)
thin_span = max(v.co.x for v in thin_mesh.vertices) - min(v.co.x for v in thin_mesh.vertices)
thin_ev.to_mesh_clear()
bpy.data.objects.remove(thin_ring, do_unlink=True)
fat_ring, fat_ev, fat_mesh = build_bead(radius=0.10)
fat_span = max(v.co.x for v in fat_mesh.vertices) - min(v.co.x for v in fat_mesh.vertices)
fat_ev.to_mesh_clear()
bpy.data.objects.remove(fat_ring, do_unlink=True)
assert fat_span > thin_span, "radius 0.10 spread %.4f, radius 0.05 spread %.4f" % (
    fat_span,
    thin_span,
)
print("VERIFY: PASS radius widens the bead", (round(thin_span, 4), round(fat_span, 4)))

# The fillet must meet the wall at roughly the measured contact angle.  Node
# counts and closed forms all passed while the shipped build rendered a fat
# cylinder at 75.9 deg, so this measures the real voxel surface instead.
CONTACT_TOLERANCE_DEG = 8.0
wall_ring, wall_ev, wall_mesh = build_bead(radius=0.05, climb=0.5)
wall_band = PROFILE_RADIUS / 8.0
wall_faces = [poly for poly in wall_mesh.polygons if abs(poly.center.x - 1.0) <= wall_band]
assert wall_faces, "no faces found next to the cube wall"
wall_normal_x = min(poly.normal.x for poly in wall_faces)
measured_contact = 180.0 - math.degrees(math.acos(max(-1.0, min(1.0, wall_normal_x))))
assert abs(measured_contact - geometry.CONTACT_ANGLE_DEG) <= CONTACT_TOLERANCE_DEG, (
    f"fillet meets the wall at {measured_contact:.1f} deg, "
    f"target {geometry.CONTACT_ANGLE_DEG} +/- {CONTACT_TOLERANCE_DEG}"
)
wall_reach = max(v.co.x for v in wall_mesh.vertices if v.co.x >= 1.0) - 1.0
wall_reach_ratio = wall_reach / 0.05
wall_ev.to_mesh_clear()
bpy.data.objects.remove(wall_ring, do_unlink=True)
print(
    "VERIFY: PASS fillet contact angle",
    (round(measured_contact, 1), round(wall_reach_ratio, 3)),
)

low_ring, low_ev, low_mesh = build_bead(radius=0.10, climb=0.0)
low_span = max(v.co.x for v in low_mesh.vertices) - min(v.co.x for v in low_mesh.vertices)
low_ev.to_mesh_clear()
bpy.data.objects.remove(low_ring, do_unlink=True)
high_ring, high_ev, high_mesh = build_bead(radius=0.10, climb=1.0)
high_span = max(v.co.x for v in high_mesh.vertices) - min(v.co.x for v in high_mesh.vertices)
high_ev.to_mesh_clear()
bpy.data.objects.remove(high_ring, do_unlink=True)
assert abs(high_span - low_span) > 1e-4, "climb strength did not change bead geometry (%.6f vs %.6f)" % (low_span, high_span)
print("VERIFY: PASS climb response", (round(low_span, 4), round(high_span, 4)))

# PR11 item 1: the climb must adapt to the orientation of the faces that form
# the joint.  Rotating both solids together leaves the bead identical in the
# pair's own frame; the old tangent cross product did not survive that, because
# it collapsed whenever the tangent and the wedge bisector lined up.
def bead_extents_in_pair_frame(rotation):
    """Ring extents expressed in the frame of the two rotated solids."""
    previous = bpy.data.objects.get("Solder Intersection")
    if previous is not None:
        bpy.data.objects.remove(previous, do_unlink=True)
    base_cube = cube.matrix_world.copy()
    base_sphere = sphere.matrix_world.copy()
    try:
        cube.matrix_world = rotation @ base_cube
        sphere.matrix_world = rotation @ base_sphere
        depsgraph.update()
        bead_ring, bead_ev, bead_mesh = build_bead()
        inverse = rotation.inverted()
        coords = [inverse @ vertex.co for vertex in bead_mesh.vertices]
        extents = (
            max(co.x for co in coords) - min(co.x for co in coords),
            max(co.y for co in coords) - min(co.y for co in coords),
            max(co.z for co in coords) - min(co.z for co in coords),
        )
        open_edges, crowded_edges = count_open_edges(bead_mesh)
        islands = count_islands(bead_mesh)
        bead_ev.to_mesh_clear()
        bpy.data.objects.remove(bead_ring, do_unlink=True)
        return extents, open_edges, crowded_edges, islands
    finally:
        cube.matrix_world = base_cube
        sphere.matrix_world = base_sphere
        depsgraph.update()


identity = Matrix.Identity(4)
rot_z = Matrix.Rotation(math.radians(37.0), 4, "Z")
rot_x = Matrix.Rotation(math.radians(21.0), 4, "X")
base_extents, *_ = bead_extents_in_pair_frame(identity)
orientation_rows = [("identity", base_extents)]
for tag, rotation in (("rotZ37", rot_z), ("rotX21", rot_x),
                      ("rotXYZ", rot_z @ rot_x)):
    extents, open_edges, crowded_edges, islands = bead_extents_in_pair_frame(rotation)
    assert open_edges == 0, f"{tag}: orientation change broke watertightness ({open_edges})"
    assert crowded_edges == 0, f"{tag}: orientation change created non-manifold edges"
    assert islands == 1, f"{tag}: orientation change split the bead into {islands} islands"
    for axis, (got, want) in enumerate(zip(extents, base_extents)):
        assert abs(got - want) <= max(0.02, 0.03 * want), (
            f"{tag}: bead extent on axis {axis} changed with object orientation "
            f"({got:.4f} vs {want:.4f}); the climb still depends on world orientation"
        )
    orientation_rows.append((tag, extents))
print("VERIFY: PASS climb adapts to face orientation", [
    (tag, tuple(round(value, 3) for value in extents)) for tag, extents in orientation_rows
])

bpy.ops.object.select_all(action="DESELECT")
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
cube.select_set(True)
assert operator.poll(bpy.context) is False
assert bpy.ops.object.solder_on_intersection.poll() is False
print("VERIFY: PASS poll rejects zero and single selection")
print("VERIFY: ALL PASS")
