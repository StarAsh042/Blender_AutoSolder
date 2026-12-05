"""End-to-end check for the six-area voxel solder pipeline (PR11).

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
assert panel.bl_category == "ç„Šé”¡"
main_group = geometry.get_node_group()
group_frames = [node.label for node in main_group.nodes if node.type == "FRAME"]
assert group_frames == list(geometry.FRAME_LABELS), group_frames
assert len(group_frames) == 7 and len(set(group_frames)) == 7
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
operator_props = bpy.ops.object.solder_on_intersection.get_rna_type().properties
assert bpy.types.OBJECT_OT_solder_on_intersection.bl_description == "æ²¿ä¸¤ä¸ªé€‰ä¸­çš„é—­åˆç½‘æ ¼çš„äº¤ç•Œçº¿åˆ›å»ºç„Šé”¡çŽ¯ã€‚"
assert bpy.types.OBJECT_OT_solder_on_intersection.bl_label == "äº¤ç•Œçº¿ç„Šé”¡"
assert not any("è§’" in prop.name for prop in operator_props)
material_enum = solder_operator.material_items(None, None)
assert material_enum[0] == ("DEFAULT", "é»˜è®¤ï¼ˆç„Šé”¡ï¼‰", "ä½¿ç”¨é»˜è®¤ç„Šé”¡æè´¨ã€‚"), material_enum[0]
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
assert group["schema_version"] == geometry.SCHEMA_VERSION == 7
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
    "å‡ ä½•",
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
assert "GeometryNodeSampleNearestSurface" in climb_types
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
cubŸùé¼­zÊ&ŠÛ^vwG2ÂfÆÆ&6µöÖFW&–Åö–B’çfÇVRÓÒ6öÆFW%öÖFW&–À§&–çB‚%dU$”e“¢52FVfVÇB6öÆFW"ÖFW&–ÂfÆÆ&6²" ¦'’æFFæö&¦V7G2ç&VÖ÷fR‡&–ærÂFõ÷VæÆ–æ³ÕG'VR§6öÆFW%öÖFW&–ÂææÖRÒ$vVæW&FVB6öÆFW" ¦W†—7F–æu÷6öÆFW"Ò'’æFFæÖFW&–Ç2ææWr‚$W†—7F–ær6öÆFW""¦W†—7F–æu÷6öÆFW"ææöFU÷G&VRææöFW2æ6ÆV"‚¦W†—7F–æuö÷WGWBÒW†—7F–æu÷6öÆFW"ææöFU÷G&VRææöFW2ææWr‚%6†FW$æöFT÷WGWDÖFW&–Â"¦W†—7F–æu÷&–æ6—ÆVBÒW†—7F–æu÷6öÆFW"ææöFU÷G&VRææöFW2ææWr‚%6†FW$æöFT'6Fe&–æ6—ÆVB"¦W†—7F–æu÷&–æ6—ÆVBæ–çWG5²$ÖWFÆÆ–2%ÒæFVfVÇE÷fÇVRÒã#P¦W†—7F–æu÷&–æ6—ÆVBæ–çWG5²%&÷Vv†æW72%ÒæFVfVÇE÷fÇVRÒãsP¦W†—7F–æu÷6öÆFW"ææöFU÷G&VRæÆ–æ·2ææWr†W†—7F–æu÷&–æ6—ÆVBæ÷WGWG5²$%4Db%ÒÂW†—7F–æuö÷WGWBæ–çWG5²%7W&f6R%Ò¦W†—7F–æu÷6öÆFW"ææÖRÒ%6öÆFW" ¦W†—7F–æu÷6öÆFW%÷ö–çFW"ÒW†—7F–æu÷6öÆFW"æ5÷ö–çFW"‚¦76W'B'’æFFæÖFW&–Ç2ævWB‚%6öÆFW""’—2W†—7F–æu÷6öÆFW ¦76W'B'’æFFæÖFW&–Ç2ævWB‚%6öÆFW""’—2æ÷B6öÆFW%öÖFW&–À¦7V&Rç6VÆV7E÷6WB…G'VR§7†W&Rç6VÆV7E÷6WB…G'VR¦'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‚’ÓÒ²$d”ä•4„TB'Ð§&–ærÒ'’æ6öçFW‡Bæö&¦V7@¦ÖFW&–Åö–BÒvVöÖWG'’ç6ö6¶WEö–FVçF–f–W"‡&–æræÖöF–f–W'5³ÒææöFUöw&÷WÂvVöÖWG'’å4ô4´UEôÔDU$”Â¦–çWG2Ò&–æræÖöF–f–W'5³Òç&÷W'F–W2æ–çWG0¦76W'BvWFGG"†–çWG2ÂÖFW&–Åö–B’çfÇVRÓÒW†—7F–æu÷6öÆFW ¦76W'BW†—7F–æu÷&–æ6—ÆVBæ–çWG5²$ÖWFÆÆ–2%ÒæFVfVÇE÷fÇVRÓÒã#P¦76W'BW†—7F–æu÷&–æ6—ÆVBæ–çWG5²%&÷Vv†æW72%ÒæFVfVÇE÷fÇVRÓÒãsP¦76W'B'’æFFæÖFW&–Ç2ævWB‚%6öÆFW""’æ5÷ö–çFW"‚’ÓÒW†—7F–æu÷6öÆFW%÷ö–çFW ¦76W'B'’æFFæÖFW&–Ç2ævWB‚$vVæW&FVB6öÆFW""’æ5÷ö–çFW"‚’ÒW†—7F–æu÷6öÆFW%÷ö–çFW §&–çB‚%dU$”e“¢52W†—7F–ær6öÆFW"ÖFW&–Â—2&W6W'fVB" ¦'’æFFæö&¦V7G2ç&VÖ÷fR‡&–ærÂFõ÷VæÆ–æ³ÕG'VR¦'’æ÷2æö&¦V7Bç6VÆV7EöÆÂ†7F–öãÒ$DU4TÄT5B"§7†W&RæÆö6F–öâÒƒ#ÂÂ¦'’æ6öçFW‡Bçf–WuöÆ–W"çWFFR‚¦7V&Rç6VÆV7E÷6WB…G'VR§7†W&Rç6VÆV7E÷6WB…G'VR¦'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¦76W'B÷W&F÷"çöÆÂ†'’æ6öçFW‡B’—2G'VP¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâçöÆÂ‚’—2G'VP§G'“ ¢&V¦V7F–öå÷&W7VÇBÒ'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‚¦W†6WB'VçF–ÖTW'&÷"2W†3 ¢76W'B.h˜˜ž{ÙjÎk*iÈžy»ŽKªN8""–â7G"†W†2¦VÇ6S ¢76W'B&V¦V7F–öå÷&W7VÇBÓÒ²$4ä4TÄÄTB'Ð¦76W'B'’æFFæö&¦V7G2ævWB‚%6öÆFW"–çFW'6V7F–öâ"’—2æöæP§&–çB‚%dU$”e“¢52F—6¦ö–çBÖW6†W2&öGV6Ræò&–ær" §7†W&RæÆö6F–öâÒƒãRÂÂ¦'’æ6öçFW‡Bçf–WuöÆ–W"çWFFR‚¦7V&Rç6VÆV7E÷6WB…G'VR§7†W&Rç6VÆV7E÷6WB…G'VR¦'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‡&W6öÇWF–öãÓ‚’ÓÒ²$d”ä•4„TB'Ð§&–ærÒ'’æ6öçFW‡Bæö&¦V7@¦76W'B&–ærææÖRÓÒ%6öÆFW"–çFW'6V7F–öâ §&W6öÇWF–öåö–BÒvVöÖWG'’ç6ö6¶WEö–FVçF–f–W"‡&–æræÖöF–f–W'5³ÒææöFUöw&÷WÂvVöÖWG'’å4ô4´UEõ$U4ôÅUD”ôâ§&W6öÇWF–öåö–çWG2Ò&–æræÖöF–f–W'5³Òç&÷W'F–W2æ–çWG0¦76W'BvWFGG"‡&W6öÇWF–öåö–çWG2Â&W6öÇWF–öåö–B’çfÇVRÓÒ€§&–ærçWFFU÷Fr‚¦FW6w&‚çWFFR‚¦WfÇVFVBÒ&–æræWfÇVFVEövWB†FW6w&‚¦ÖW6‚ÒWfÇVFVBçFõöÖW6‚‚§&W6öÇWF–öå÷‡2Ò·bæ6òç‚f÷"b–âÖW6‚çfW'F–6W5Ð¦76W'BÆVâ‡&W6öÇWF–öå÷‡2’âÂ'&W6öÇWF–öãÓ‚&–ær†2æòvVöÖWG'’ ¦76W'BÆÂƒãƒRÃÒ‚ÃÒã#Rf÷"‚–â&W6öÇWF–öå÷‡2’Â'&W6öÇWF–öãÓ‚&–ærvVöÖWG'’—2–çfÆ–B ¦WfÇVFVBçFõöÖW6…ö6ÆV"‚§&–çB‚%dU$”e“¢52&W6öÇWF–öâ&÷W'G’6WG2ÖöF–f–W"–çWBæB&–ærvVöÖWG'’" ¦'’æFFæö&¦V7G2ç&VÖ÷fR‡&–ærÂFõ÷VæÆ–æ³ÕG'VR¦'’æ÷2æö&¦V7Bç6VÆV7EöÆÂ†7F–öãÒ$DU4TÄT5B"¦7V&Rç6VÆV7E÷6WB…G'VR§7†W&Rç6VÆV7E÷6WB…G'VR¦'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‡&F—W3ÓãR’ÓÒ²$d”ä•4„TB'Ð§&–ærÒ'’æ6öçFW‡Bæö&¦V7@¦76W'BÆVâ…¶òf÷"ò–â'’æFFæö&¦V7G2–bòææÖRç7F'G7v—F‚‚%6öÆFW"–çFW'6V7F–öâ"•Ò’ÓÒ¦76W'B&–ærævWB‚'6öÆFW%öö&¦V7Eö"’ÓÒ7V&RææÖP¦76W'B&–ærævWB‚'6öÆFW%öö&¦V7Eö""’ÓÒ7†W&RææÖP¦'’æ÷2æö&¦V7Bç6VÆV7EöÆÂ†7F–öãÒ$DU4TÄT5B"¦7V&Rç6VÆV7E÷6WB…G'VR§7†W&Rç6VÆV7E÷6WB…G'VR¦'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‡&F—W3Óã"’ÓÒ²$d”ä•4„TB'Ð¦76W'BÆVâ…¶òf÷"ò–â'’æFFæö&¦V7G2–bòææÖRç7F'G7v—F‚‚%6öÆFW"–çFW'6V7F–öâ"•Ò’ÓÒ¦76W'B'’æ6öçFW‡Bæö&¦V7BÓÒ&–æp§&VFõö–çWG2Ò&–æræÖöF–f–W'5³Òç&÷W'F–W2æ–çWG0§&VFõ÷&F—W5ö–BÒvVöÖWG'’ç6ö6¶WEö–FVçF–f–W"‡&–æræÖöF–f–W'5³ÒææöFUöw&÷WÂvVöÖWG'’å4ô4´UEõ$D•U2¦76W'B'2†vWFGG"‡&VFõö–çWG2Â&VFõ÷&F—W5ö–B’çfÇVRÒã"’ÂRÓ`§&–ærçWFFU÷Fr‚¦FW6w&‚çWFFR‚¦WfÇVFVBÒ&–æræWfÇVFVEövWB†FW6w&‚¦ÖW6‚ÒWfÇVFVBçFõöÖW6‚‚§&VFõ÷‡2Ò·bæ6òç‚f÷"b–âÖW6‚çfW'F–6W5Ð¦76W'BÆVâ‡&VFõ÷‡2’â ¦76W'BÆÂƒãrÒRÓbÃÒ‚ÃÒãB²RÓbf÷"‚–â&VFõ÷‡2¦WfÇVFVBçFõöÖW6…ö6ÆV"‚§&–çB‚%dU$”e“¢52c’&VFòWFFW2F†RW†—7F–ærÖöF–f–W"–ç7FVBöb7&VF–ær&–ær" ¥$ôd”ÄUõ$D•U2ÒãP¥$ôd”ÄUõ$U4ôÅUD”ôâÒ#@¥4ôÄ”EôtÒRÓ0  ¦FVb6÷VçEö÷VåöVFvW2†ÖW6‚“ ¢VF—EöÖW6‚Ò&ÖW6‚ææWr‚¢VF—EöÖW6‚æg&öÕöÖW6‚†ÖW6‚¢÷VåöVFvW2Ò7VÒƒf÷"VFvR–âVF—EöÖW6‚æVFvW2–bÆVâ†VFvRæÆ–æµöf6W2’ÓÒ¢7&÷vFVEöVFvW2Ò7VÒƒf÷"VFvR–âVF—EöÖW6‚æVFvW2–bÆVâ†VFvRæÆ–æµöf6W2’â"¢VF—EöÖW6‚æg&VR‚¢&WGW&â÷VåöVFvW2Â7&÷vFVEöVFvW0  ¦FVb6÷VçEö—6ÆæG2†ÖW6‚“ ¢VF—EöÖW6‚Ò&ÖW6‚ææWr‚¢VF—EöÖW6‚æg&öÕöÖW6‚†ÖW6‚¢VF—EöÖW6‚çfW'G2æVç7W&UöÆöö·W÷F&ÆR‚¢6VVâÒ6WB‚¢—6ÆæG2Ò ¢f÷"7F'B–âVF—EöÖW6‚çfW'G3 ¢–b7F'Bæ–æFW‚–â6VVã ¢6öçF–çVP¢—6ÆæG2³Ò¢7F6²Ò·7F'EÐ¢v†–ÆR7F6³ ¢7W'&VçBÒ7F6²ç÷‚¢–b7W'&VçBæ–æFW‚–â6VVã ¢6öçF–çVP¢6VVâæFB†7W'&VçBæ–æFW‚¢f÷"VFvR–â7W'&VçBæÆ–æµöVFvW3 ¢÷F†W"ÒVFvRæ÷F†W%÷fW'B†7W'&VçB¢–b÷F†W"æ–æFW‚æ÷B–â6VVã ¢7F6²æVæB†÷F†W"¢VF—EöÖW6‚æg&VR‚¢&WGW&â—6ÆæG0  ¦FVb7W&f6U÷G&VW2‚¦ö&¦V7G2“ ¢G&VW2ÒµÐ¢f÷"ö&¢–âö&¦V7G3 ¢WbÒö&¢æWfÇVFVEövWB†FW6w&‚¢'V–ÇBÒWbçFõöÖW6‚‚¢&ÒÒ&ÖW6‚ææWr‚¢&Òæg&öÕöÖW6‚†'V–ÇB¢&ÖW6‚æ÷2çG&ç6f÷&Ò†&ÒÂÖG&—ƒÖö&¢æÖG&—…÷v÷&ÆBÂfW'G3Ö&ÒçfW'G2¢&Òææ÷&ÖÅ÷WFFR‚¢G&VW2æVæB‚„%d…G&VRäg&öÔ$ÖW6‚†&Ò’ÂWbÂ&Ò’¢&WGW&âG&VW0  ¦FVb&VÆV6R‡G&VW2“ ¢f÷"G&VRÂWbÂ&Ò–âG&VW3 ¢&Òæg&VR‚¢WbçFõöÖW6…ö6ÆV"‚  ¦FVb&VE÷&W÷'B†7V&Uöö&¢Â7†W&Uöö&¢Â&–æuöÖW6‚“ ¢G&VW2Ò7W&f6U÷G&VW2†7V&Uöö&¢Â7†W&Uöö&¢¢G'“ ¢7V&U÷G&VRÂ7†W&U÷G&VRÒG&VW5³Õ³ÒÂG&VW5³Õ³Ð¢FVWW7BÒã ¢æV%öÒæV%ö"Ò ¢f÷"fW'FW‚–â&–æuöÖW6‚çfW'F–6W3 ¢6òÒfW'FW‚æ6ð¢FÒ7V&U÷G&VRæf–æEöæV&W7B†6ò•³5Ð¢F"Ò7†W&U÷G&VRæf–æEöæV&W7B†6ò•³5Ð¢FVWW7BÒÖ–â†FVWW7BÂFÂF"¢–b'2†F’Â4ôÄ”Eôt ¢æV%ö³Ò¢–b'2†F"’Â4ôÄ”Eôt ¢æV%ö"³Ò¢f–æÆÇ“ ¢&VÆV6R‡G&VW2¢&WGW&âFVWW7BÂæV%öÂæV%ö   ¦FVb'V–ÆEö&VB‡&F—W3Õ$ôd”ÄUõ$D•U2Â6Æ–Ö#ÓãR“ ¢&Wf–÷W2Ò'’æFFæö&¦V7G2ævWB‚%6öÆFW"–çFW'6V7F–öâ"¢–b&Wf–÷W2—2æ÷BæöæS ¢'’æFFæö&¦V7G2ç&VÖ÷fR‡&Wf–÷W2ÂFõ÷VæÆ–æ³ÕG'VR¢'’æ÷2æö&¦V7Bç6VÆV7EöÆÂ†7F–öãÒ$DU4TÄT5B"¢7V&Rç6VÆV7E÷6WB…G'VR¢7†W&Rç6VÆV7E÷6WB…G'VR¢'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¢76W'B€¢'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‡&F—W3×&F—W2Â&W6öÇWF–öãÕ$ôd”ÄUõ$U4ôÅUD”ôâÂ6Æ–Ö#Ö6Æ–Ö"¢ÓÒ²$d”ä•4„TB'Ð¢¢&–æuöö&¦V7BÒ'’æ6öçFW‡Bæö&¦V7@¢&–æuöö&¦V7BçWFFU÷Fr‚¢FW6w&‚çWFFR‚¢WfÇVFVE÷&–ærÒ&–æuöö&¦V7BæWfÇVFVEövWB†FW6w&‚¢&WGW&â&–æuöö&¦V7BÂWfÇVFVE÷&–ærÂWfÇVFVE÷&–ærçFõöÖW6‚‚  §66VæU÷f&–çG2ÒµÐ¦f÷"Æ&VÂÂ7†W&UöÆö2Â7†W&U÷&÷B–â€¢‚&&6R"ÂƒãRÂãÂã’ÂƒãÂãÂã’’À¢‚'6†–gFVB"ÂƒãRÂãÂã’’ÂƒãÂãÂã’’À¢‚'F–ÇFVB"ÂƒãRÂãÂã’ÂƒãÂÖF‚ç&F–ç2ƒ3ã’Âã’’À¢“ ¢7†W&RæÆö6F–öâÒ7†W&UöÆö0¢7†W&Rç&÷FF–öåöWVÆW"Ò7†W&U÷&÷@¢FW6w&‚çWFFR‚¢&–æuöö&¢Â&–æuöWbÂ&–æuöÖW6‚Ò'V–ÆEö&VB‚¢76W'BÆVâ‡&–æuöÖW6‚çfW'F–6W2’âÂb'¶Æ&VÇÒ&öGV6VBæòvVöÖWG'’ ¢÷VåöVFvW2Â7&÷vFVEöVFvW2Ò6÷VçEö÷VåöVFvW2‡&–æuöÖW6‚¢76W'B÷VåöVFvW2ÓÒÂb'¶Æ&VÇÒÆ÷7BvFW'F–v‡FæW73¢¶÷VåöVFvW7Ò÷VâVFvW2 ¢76W'B7&÷vFVEöVFvW2ÓÒÂb'¶Æ&VÇÒ†2¶7&÷vFVEöVFvW7ÒæöâÖÖæ–föÆBVFvW2 ¢—6ÆæG2Ò6÷VçEö—6ÆæG2‡&–æuöÖW6‚¢76W'B—6ÆæG2ÓÒÂb'¶Æ&VÇÒ&öGV6VB¶—6ÆæG7Ò—6ÆæG2 ¢òÂæV%öÂæV%ö"Ò&VE÷&W÷'B†7V&RÂ7†W&RÂ&–æuöÖW6‚¢76W'BæV%öâæBæV%ö"âÂb'¶Æ&VÇÒ&VBFöW2æ÷BF÷V6‚&÷F‚vÆÇ2‡¶æV%öÒ÷¶æV%ö'Ò’ ¢6Öö÷F…ö6÷VçBÒ7VÒƒf÷"öÇ’–â&–æuöÖW6‚çöÇ–vöç2–böÇ’çW6U÷6Öö÷F‚¢76W'B6Öö÷F…ö6÷VçBÓÒÆVâ‡&–æuöÖW6‚çöÇ–vöç2’Âb'¶Æ&VÇÒf÷†VÂ&VB—2æ÷B6Öö÷F‚6†FVB ¢66VæU÷f&–çG2æVæB‚†Æ&VÂÂÆVâ‡&–æuöÖW6‚çfW'F–6W2’Â—6ÆæG2ÂæV%öÂæV%ö"Â6Öö÷F…ö6÷VçB’¢&–æuöWbçFõöÖW6…ö6ÆV"‚§7†W&RæÆö6F–öâÒƒãRÂãÂã§7†W&Rç&÷FF–öåöWVÆW"ÒƒãÂãÂã¦FW6w&‚çWFFR‚§&–çB‚%dU$”e“¢52vFW'F–v‡B6–ævÆR6Öö÷F‚f÷†VÂ&VB"Â66VæU÷f&–çG2 ¢2¦W&ò&F—W2×W7B&WGW&ââV×G’&W7VÇBV–6¶Ç’–ç7FVBöbG&–vvW&–ær‡VvRw&–Bà¦'’æFFæö&¦V7G2ç&VÖ÷fR†'’æ6öçFW‡Bæö&¦V7BÂFõ÷VæÆ–æ³ÕG'VR¦7V&Rç6VÆV7E÷6WB…G'VR§7†W&Rç6VÆV7E÷6WB…G'VR¦'’æ6öçFW‡Bçf–WuöÆ–W"æö&¦V7G2æ7F—fRÒ7V&P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâ‡&F—W3Óã’ÓÒ²$d”ä•4„TB'Ð§¦W&õ÷&–ærÒ'’æ6öçFW‡Bæö&¦V7@§¦W&õ÷&–ærçWFFU÷Fr‚¦FW6w&‚çWFFR‚§¦W&õöWbÒ¦W&õ÷&–æræWfÇVFVEövWB†FW6w&‚§¦W&õöÖW6‚Ò¦W&õöWbçFõöÖW6‚‚¦76W'BÆVâ‡¦W&õöÖW6‚çfW'F–6W2’ÓÒÂ'&F—W3Ó6†÷VÆB&öGV6RV×G’vVöÖWG'’ §¦W&õöWbçFõöÖW6…ö6ÆV"‚¦'’æFFæö&¦V7G2ç&VÖ÷fR‡¦W&õ÷&–ærÂFõ÷VæÆ–æ³ÕG'VR§&–çB‚%dU$”e“¢52¦W&ò&F—W2&WGW&ç2V×G’vVöÖWG'’v—F†÷WBf÷†VÂv÷&²" ¢2v–FW"&F—W2×W7Bv–FVâF†R&VBà§F†–å÷&–ærÂF†–åöWbÂF†–åöÖW6‚Ò'V–ÆEö&VB‡&F—W3ÓãR§F†–å÷7âÒÖ‚‡bæ6òç‚f÷"b–âF†–åöÖW6‚çfW'F–6W2’ÒÖ–â‡bæ6òç‚f÷"b–âF†–åöÖW6‚çfW'F–6W2§F†–åöWbçFõöÖW6…ö6ÆV"‚¦'’æFFæö&¦V7G2ç&VÖ÷fR‡F†–å÷&–ærÂFõ÷VæÆ–æ³ÕG'VR¦fE÷&–ærÂfEöWbÂfEöÖW6‚Ò'V–ÆEö&VB‡&F—W3Óã¦fE÷7âÒÖ‚‡bæ6òç‚f÷"b–âfEöÖW6‚çfW'F–6W2’ÒÖ–â‡bæ6òç‚f÷"b–âfEöÖW6‚çfW'F–6W2¦fEöWbçFõöÖW6…ö6ÆV"‚¦'’æFFæö&¦V7G2ç&VÖ÷fR†fE÷&–ærÂFõ÷VæÆ–æ³ÕG'VR¦76W'BfE÷7ââF†–å÷7âÂ'&F—W2ã7&VBRãFbÂ&F—W2ãR7&VBRãFb"R€¢fE÷7âÀ¢F†–å÷7âÀ¢§&–çB‚%dU$”e“¢52&F—W2v–FVç2F†R&VB"Â‡&÷VæB‡F†–å÷7âÂB’Â&÷VæB†fE÷7âÂB’’ ¦Æ÷u÷&–ærÂÆ÷uöWbÂÆ÷uöÖW6‚Ò'V–ÆEö&VB‡&F—W3ÓãÂ6Æ–Ö#Óã¦Æ÷u÷7âÒÖ‚‡bæ6òç‚f÷"b–âÆ÷uöÖW6‚çfW'F–6W2’ÒÖ–â‡bæ6òç‚f÷"b–âÆ÷uöÖW6‚çfW'F–6W2¦Æ÷uöWbçFõöÖW6…ö6ÆV"‚¦'’æFFæö&¦V7G2ç&VÖ÷fR†Æ÷u÷&–ærÂFõ÷VæÆ–æ³ÕG'VR¦†–v…÷&–ærÂ†–v…öWbÂ†–v…öÖW6‚Ò'V–ÆEö&VB‡&F—W3ÓãÂ6Æ–Ö#Óã¦†–v…÷7âÒÖ‚‡bæ6òç‚f÷"b–â†–v…öÖW6‚çfW'F–6W2’ÒÖ–â‡bæ6òç‚f÷"b–â†–v…öÖW6‚çfW'F–6W2¦†–v…öWbçFõöÖW6…ö6ÆV"‚¦'’æFFæö&¦V7G2ç&VÖ÷fR††–v…÷&–ærÂFõ÷VæÆ–æ³ÕG'VR¦76W'B'2††–v…÷7âÒÆ÷u÷7â’âRÓBÂ&6Æ–Ö"7G&VæwF‚F–Bæ÷B6†ævR&VBvVöÖWG'’‚Rãfbg2Rãfb’"R†Æ÷u÷7âÂ†–v…÷7â§&–çB‚%dU$”e“¢526Æ–Ö"&W7öç6R"Â‡&÷VæB†Æ÷u÷7âÂB’Â&÷VæB††–v…÷7âÂB’’ ¦'’æ÷2æö&¦V7Bç6VÆV7EöÆÂ†7F–öãÒ$DU4TÄT5B"¦76W'B÷W&F÷"çöÆÂ†'’æ6öçFW‡B’—2fÇ6P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâçöÆÂ‚’—2fÇ6P¦7V&Rç6VÆV7E÷6WB…G'VR¦76W'B÷W&F÷"çöÆÂ†'’æ6öçFW‡B’—2fÇ6P¦76W'B'’æ÷2æö&¦V7Bç6öÆFW%ööåö–çFW'6V7F–öâçöÆÂ‚’—2fÇ6P§&–çB‚%dU$”e“¢52öÆÂ&V¦V7G2¦W&òæB6–ævÆR6VÆV7F–öâ"§&–çB‚%dU$”e“¢ÄÂ52" 