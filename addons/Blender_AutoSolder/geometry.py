"""Geometry nodes for the revised six-area voxel solder pipeline (PR11).

The six requested functional areas are real nested node groups.  The active
voxel path is curve -> points -> SDF grid -> mesh; the soft-tube path is kept
as a labeled backup group for future live editing work.
"""
import bmesh
import bpy
from mathutils.bvhtree import BVHTree

GROUP_NAME = "Blender_AutoSolder"
SOCKET_OBJECT_A = "ç‰©ä½“ A"
SOCKET_OBJECT_B = "ç‰©ä½“ B"
SOCKET_RADIUS = "åŠå¾„"
SOCKET_RESOLUTION = "æˆªé¢åˆ†æ®µæ•°"
SOCKET_CLIMB = "çˆ¬é”¡å¼ºåº¦"
SOCKET_MATERIAL = "æè´¨"
SCHEMA_VERSION = 7
DEFAULT_RADIUS = 0.05
DEFAULT_RESOLUTION = 32
DEFAULT_CLIMB = 0.5
SEAM_SAMPLES = 64
VOXEL_SAMPLES = 320
VOXEL_PER_RADIUS = 4.0
MIN_VOXEL_SIZE = 1e-4

FRAME_SEAM = "èŽ·å–ç‰©ä½“äº¤ç•Œçº¿"
FRAME_CURVE = "æ¸…ç†å¹¶æ”¹ä¸ºå¹³æ»‘æ›²çº¿"
FRAME_VOXEL = "è½¬æ¢ä¸ºä½“ç´ ï¼ˆé»˜è®¤ä¸ºå¹³æ»‘å…‰å½±ï¼‰"
FRAME_CLIMB = "æŽ§åˆ¶æ²¿ç€ç‰©ä½“é¢çˆ¬é”¡"
FRAME_SILHOUETTE = "æŽ§åˆ¶ç„Šé”¡å‰ªå½±å˜åŒ–ï¼ˆåŽç»­å¼€å‘ï¼‰"
FRAME_SURFACE = "æŽ§åˆ¶ç„Šé”¡è¡¨é¢å½¢æ€ï¼ˆåŽç»­å¼€å‘ï¼‰"
FRAME_BACKUP = "å¤‡ç”¨è½¯ç®¡ï¼ˆåŽç»­å®žæ—¶ç¼–è¾‘ä¼˜åŒ–ï¼‰"
FRAME_LABELS = (
    FRAME_SEAM,
    FRAME_CURVE,
    FRAME_CLIMB,
    FRAME_VOXEL,
    FRAME_SILHOUETTE,
    FRAME_SURFACE,
    FRAME_BACKUP,
)
SUBGROUP_NAMES = (
    "å­ç»„ èŽ·å–ç‰©ä½“äº¤ç•Œçº¿",
    "å­ç»„ æ¸…ç†å¹¶æ”¹ä¸ºå¹³æ»‘æ›²çº¿",
    "å­ç»„ æŽ§åˆ¶æ²¿ç€ç‰©ä½“é¢çˆ¬é”¡",
    "å­ç»„ è½¬æ¢ä¸ºä½“ç´ ï¼ˆé»˜è®¤ä¸ºå¹³æ»‘å…‰å½±ï¼‰",
    "å­ç»„ æŽ§åˆ¶ç„Šé”¡å‰ªå½±å˜åŒ–ï¼ˆåŽç»­å¼€å‘ï¼‰",
    "å­ç»„ æŽ§åˆ¶ç„Šé”¡è¡¨é¢å½¢æ€ï¼ˆåŽç»­å¼€å‘ï¼‰",
    "å­ç»„ å¤‡ç”¨è½¯ç®¡ï¼ˆåŽç»­å®žæ—¶ç¼–è¾‘ä¼˜åŒ–ï¼‰",
)
ACTIVE_SUBGROUP_NAMES = SUBGROUP_NAMES[:6]
BACKUP_SUBGROUP_NAME = SUBGROUP_NAMES[6]


def socket_identifier(group, name):
    for item in group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == name:
            return item.identifier
    raise RuntimeError(f"Missing node group input {name!r}.")


def add_frame(nodes, label, color, x, y, width, height):
    frame = nodes.new("NodeFrame")
    frame.label = label
    frame.name = label
    frame.use_custom_color = True
    frame.color = color
    frame.shrink = False
    frame.location = (x, y)
    frame.width = width
    frame.height = height
    return frame


def label_node(node, label):
    node.label = label
    node.name = label
    return node


def add_label(nodes, label, x, y, parent=None):
    note = nodes.new("NodeFrame")
    note.label = label
    note.name = label
    note.shrink = True
    note.location = (x, y)
    if parent is not None:
        note.parent = parent
    return note


def add_interface(group, items, outputs):
    for name, socket_type, description in items:
        socket = group.interface.new_socket(name=name, in_out="INPUT", socket_type=socket_type)
        socket.description = description
    for name, socket_type, description in outputs:
        socket = group.interface.new_socket(name=name, in_out="OUTPUT", socket_type=socket_type)
        socket.description = description


def new_subgroup(name, inputs, outputs, color):
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group["schema_version"] = SCHEMA_VERSION
    group.use_fake_user = True
    add_interface(group, inputs, outputs)
    node_in = label_node(group.nodes.new("NodeGroupInput"), "å…¥å£ " + name)
    node_out = label_node(group.nodes.new("NodeGroupOutput"), "å‡ºå£ " + name)
    node_in.location = (-600, 0)
    node_out.location = (900, 0)
    frame = add_frame(group.nodes, name, color, -820, 160, 1800, 900)
    for node in (node_in, node_out):
        node.parent = frame
    return group, node_in, node_out, frame


def is_closed_manifold(obj):
    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return bool(bm.edges) and all(len(edge.link_faces) == 2 for edge in bm.edges)
    finally:
        bm.free()


def has_intersection(obj_a, obj_b):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    bmeshes = []
    try:
        for obj in (obj_a, obj_b):
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            bm = bmesh.new()
            bmeshes.append((evaluated, mesh, bm))
            bm.from_mesh(mesh)
            if not bm.faces:
                return False
            bmesh.ops.transform(bm, matrix=obj.matrix_world, verts=bm.verts)
            bm.normal_update()
        ta = BVHTree.FromBMesh(bmeshes[0][2])
        tb = BVHTree.FromBMesh(bmeshes[1][2])
        return bool(ta.overlap(tb))
    finally:
        for evaluated, mesh, bm in bmeshes:
            bm.free()
            evaluated.to_mesh_clear()


def remove_old_groups():
    for group in list(bpy.data.node_groups):
        if group.name == GROUP_NAME or group.name.startswith("å­ç»„ "):
            bpy.data.node_groups.remove(group)


def build_seam_subgroup():
    inputs = (
        (SOCKET_OBJECT_A, "NodeSocketObject", "å‚ä¸Žè®¡ç®—çš„ä¸¤ä¸ªé—­åˆç½‘æ ¼ä¸­çš„ç¬¬ä¸€ä¸ªã€‚"),
        (SOCKET_OBJECT_B, "NodeSocketObject", "å‚ä¸Žè®¡ç®—çš„ä¸¤ä¸ªé—­åˆç½‘æ ¼ä¸­çš„ç¬¬äºŒä¸ªã€‚"),
    )
    outputs = (("å‡ ä½•", "NodeSocketGeometry", "ä¸¤ä¸ªç½‘æ ¼çš„äº¤ç•Œçº¿ä¸Žå®žä½“å‡ ä½•ã€‚"), ("è¾¹", "NodeSocketGeometry", "äº¤ç•Œçº¿çš„è¾¹å‡ ä½•ã€‚"))
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[0], inputs, outputs, (0.46, 0.30, 0.18))
    nodes, links = group.nodes, group.links
    info_a = label_node(nodes.new("GeometryNodeObjectInfo"), "è¯»å–ç‰©ä½“ A çš„ä¸–ç•Œå‡ ä½•")
    info_b = label_node(nodes.new("GeometryNodeObjectInfo"), "è¯»å–ç‰©ä½“ B çš„ä¸–ç•Œå‡ ä½•")
    transform_a = label_node(nodes.new("GeometryNodeTransform"), "æŠŠç‰©ä½“ A å˜æ¢åˆ°ä¸–ç•Œåæ ‡")
    transform_b = label_node(nodes.new("GeometryNodeTransform"), "æŠŠç‰©ä½“ B å˜æ¢åˆ°ä¸–ç•Œåæ ‡")
    boolean = label_node(nodes.new("GeometryNodeMeshBoolean"), "æ±‚ä¸¤ä¸ªç½‘æ ¼çš„ç›¸äº¤å®žä½“ä¸Žäº¤çº¿")
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    separate = label_node(nodes.new("GeometryNodeSeparateGeometry"), "ä»Žç›¸äº¤ç»“æžœä¸­åˆ†ç¦»äº¤ç•Œè¾¹")
    separate.domain = "EDGE"
    for node, x, y in (
        (info_a, -360, 260), (info_b, -360, -60),
        (transform_a, -100, 260), (transform_b, -100, -60),
        (boolean, 160, 100), (separate, 420, 100),
    ):
        node.parent = frame
        node.location = (x, y)
    info_a.inputs["As Instance"].default_value = False
    info_b.inputs["As Instance"].default_value = False
    links.new(node_in.outputs[SOCKET_OBJECT_A], info_a.inputs["Object"])
    links.new(node_in.outputs[SOCKET_OBJECT_B], info_b.inputs["Object"])
    for info, transform in ((info_a, transform_a), (info_b, transform_b)):
        links.new(info.outputs["Geometry"], transform.inputs["Geometry"])
        links.new(info.outputs["Location"], transform.inputs["Translation"])
        links.new(info.outputs["Rotation"], transform.inputs["Rotation"])
        links.new(info.outputs["Scale"], transform.inputs["Scale"])
    links.new(transform_a.outputs["Geometry"], boolean.inputs[1])
    links.new(transform_b.outputs["Geometry"], boolean.inputs[1])
    links.new(boolean.outputs["Mesh"], node_out.inputs["å‡ ä½•"])
    links.new(boolean.outputs["Mesh"], separate.inputs["Geometry"])
    links.new(boolean.outputs["Intersecting Edges"], separate.inputs["Selection"])
    links.new(separate.outputs["Selection"], node_out.inputs["è¾¹"])
    return group


def build_curve_subgroup():
    inputs = (("è¾¹", "NodeSocketGeometry", "äº¤ç•Œçº¿è¾¹å‡ ä½•ã€‚"),)
    outputs = (("æ›²çº¿", "NodeSocketGeometry", "æ¸…ç†å¹¶å¹³æ»‘åŽçš„äº¤ç•Œçº¿æ›²çº¿ã€‚"), ("ç‚¹", "NodeSocketGeometry", "æ²¿æ›²çº¿å‡åŒ€é‡‡æ ·çš„ç‚¹ã€‚"))
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[1], inputs, outputs, (0.36, 0.42, 0.22))
    nodes, links = group.nodes, group.links
    to_curve = label_node(nodes.new("GeometryNodeMeshToCurve"), "æŠŠäº¤ç•Œçº¿è¾¹è½¬ä¸ºæ›²çº¿")
    resample = label_node(nodes.new("GeometryNodeResampleCurve"), "æŒ‰å›ºå®šæ•°é‡é‡é‡‡æ ·ä½¿æŽ¥ç¼å¹³æ»‘")
    to_points = label_node(nodes.new("GeometryNodeCurveToPoints"), "æŠŠæ›²çº¿è½¬æ¢ä¸ºç­‰è·é‡‡æ ·ç‚¹ä¾›ä½“ç´ ä½¿ç”¨")
    resample.inputs["Count"].default_value = SEAM_SAMPLES
    to_points.inputs["Count"].default_value = VOXEL_SAMPLES
    for node, x, y in ((to_curve, -300, 120), (resample, 0, 120), (to_points, 300, 120)):
        node.parent = frame
        node.location = (x, y)
    links.new(node_in.outputs["è¾¹"], to_curve.inputs["Mesh"])
    links.new(to_curve.outputs["Curve"], resample.inputs["Curve"])
    links.new(resample.outputs["Curve"], node_out.inputs["æ›²çº¿"])
    links.new(resample.outputs["Curve"], to_points.inputs["Curve"])
    links.new(to_points.outputs["Points"], node_out.inputs["ç‚¹"])
    return group


def build_climb_subgroup():
    inputs = (
        ("å‡ ä½•", "NodeSocketGeometry", "å¾…çˆ¬é”¡çš„æ›²çº¿ã€‚"),
        ("ç‰©ä½“ A", "NodeSocketObject", "å‚ä¸Žè®¡ç®—çš„ç¬¬ä¸€ä¸ªç‰©ä½“ã€‚"),
        ("ç‰©ä½“ B", "NodeSocketObject", "å‚ä¸Žè®¡ç®—çš„ç¬¬äºŒä¸ªç‰©ä½“ã€‚"),
        ("åŠå¾„", "NodeSocketFloat", "ç„Šé”¡åŠå¾„ï¼Œå†³å®šçˆ¬é”¡è¦†ç›–é‡ã€‚"),
        ("çˆ¬é”¡å¼ºåº¦", "NodeSocketFloat", "æ²¿ä¸¤å£æ³•çº¿çˆ¬é”¡çš„å¼ºåº¦ï¼Œ0 åˆ° 1ã€‚"),
    )
    outputs = (("å‡ ä½•", "NodeSocketGeometry", "æ²¿ä¸¤å£çˆ¬é”¡åŽçš„æ›²çº¿ã€‚"),)
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[2], inputs, outputs, (0.44, 0.32, 0.40))
    nodes, links = group.nodes, group.links
    info_a = label_node(nodes.new("GeometryNodeObjectInfo"), "è¯»å–å£é¢ A çš„ä¸–ç•Œå‡ ä½•")
    info_b = label_node(nodes.new("GeometryNodeObjectInfo"), "è¯»å–å£é¢ B çš„ä¸–ç•Œå‡ ä½•")
    transform_a = label_node(nodes.new("GeometryNodeTransform"), "æŠŠå£é¢ A å˜æ¢åˆ°ä¸–ç•Œåæ ‡")
    transform_b = label_node(nodes.new("GeometryNodeTransform"), "æŠŠå£é¢ B å˜æ¢åˆ°ä¸–ç•Œåæ ‡")
    normal_a = label_node(nodes.new("GeometryNodeInputNormal"), "å£é¢ A çš„è¡¨é¢æ³•çº¿")
    normal_b = label_node(nodes.new("GeometryNodeInputNormal"), "å£é¢ B çš„è¡¨é¢æ³•çº¿")
    sample_a = label_node(nodes.new("GeometryNodeSampleNearestSurface"), "åœ¨é‡‡æ ·ç‚¹å¤„å–å£é¢ A æ³•çº¿")
    sample_b = label_node(nodes.new("GeometryNodeSampleNearestSurface"), "åœ¨é‡‡æ ·ç‚¹å¤„å–å£é¢ B æ³•çº¿")
    add_normals = label_node(nodes.new("ShaderNodeVectorMath"), "åˆæˆä¸¤å£æ³•çº¿æ–¹å‘")
    add_normals.operation = "ADD"
    normalize = label_node(nodes.new("ShaderNodeVectorMath"), "å½’ä¸€åŒ–çˆ¬é”¡æ–¹å‘")
    normalize.operation = "NORMALIZE"
    scale = label_node(nodes.new("ShaderNodeVectorMath"), "æŒ‰åŠå¾„ä¸Žçˆ¬é”¡å¼ºåº¦ç¼©æ”¾åç§»")
    scale.operation = "SCALE"
    half = label_node(nodes.new("ShaderNodeMath"), "æŠŠçˆ¬é”¡å¼ºåº¦é™åˆ¶ä¸ºåŠæ•°åç§»")
    half.operation = "MULTIPLY"
    half.inputs[1].default_value = 0.5
    amount = label_node(nodes.new("ShaderNodeMath"), "è®¡ç®—å®žé™…çˆ¬é”¡åç§»é‡")
    amount.operation = "MULTIPLY"
    set_pos = label_node(nodes.new("GeometryNodeSetPosition"), "å°†æ›²çº¿ç‚¹æ²¿ä¸¤å£æ–¹å‘åç§»å½¢æˆçˆ¬é”¡")
    positions = (
        (info_a, -900, 320), (info_b, -900, 40),
        (transform_a, -660, 320), (transform_b, -660, 40),
        (normal_a, -900, -260), (normal_b, -660, -260),
        (sample_a, -420, 280), (sŸm=é¼­zÊ&ŠÛ^vw5³Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².xŠÎ™J[Ë®[ªb%ÒÂ†Æbæ–çWG5³Ò¢Æ–æ·2ææWr††Æbæ÷WGWG5³ÒÂÖ÷VçBæ–çWG5³Ò¢Æ–æ·2ææWr†æ÷&ÖÆ—¦Ræ÷WGWG5²%fV7F÷"%ÒÂ66ÆRæ–çWG5³Ò¢Æ–æ·2ææWr†Ö÷VçBæ÷WGWG5³ÒÂ66ÆRæ–çWG5²%66ÆR%Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XzKÙR%ÒÂ6WE÷÷2æ–çWG5²$vVöÖWG'’%Ò¢Æ–æ·2ææWr‡66ÆRæ÷WGWG5²%fV7F÷"%ÒÂ6WE÷÷2æ–çWG5²$öfg6WB%Ò¢Æ–æ·2ææWr‡6WE÷÷2æ÷WGWG5²$vVöÖWG'’%ÒÂæöFUö÷WBæ–çWG5².XzKÙR%Ò¢&WGW&âw&÷W   ¦FVb'V–ÆE÷f÷†VÅ÷7V&w&÷W‚“ ¢–çWG2Ò€¢‚.i».{«ò"Â$æöFU6ö6¶WDvVöÖWG'’"Â.xŠÎ™JYîy¨NKªNyXÎ{«þi».{«þ8""’À¢‚.XØ®[èB"Â$æöFU6ö6¶WDfÆöB"Â.xH®™Jx+žXØ®[èNKˆîKÙ>{J[®ZûŽKéÞhÚî8""’À¢¢÷WGWG2Ò‚‚.XzKÙR"Â$æöFU6ö6¶WDvVöÖWG'’"Â.yKi».{«þx+žy»Nhê^yIþh‰y¨N[›>k¹XXž[ÛKÙ>{J{ÙjÎ8""’Â¢w&÷WÂæöFUö–âÂæöFUö÷WBÂg&ÖRÒæWu÷7V&w&÷W…5T$u$õUôäÔU5³5ÒÂ–çWG2Â÷WGWG2Âƒã#‚Âã3‚ÂãCB’¢æöFW2ÂÆ–æ·2Òw&÷WææöFW2Âw&÷WæÆ–æ·0¢Fõ÷ö–çG2ÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFT7W'fUFõö–çG2"’Â.K¸îi».{«þy»Nhê^yIþh‰zØž‹yÞx+žûÈÎKˆÞ{¸þ‹ø~‹Úþzê"¢Fõ÷6FbÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFUö–çG5Fõ4Ddw&–B"’Â.h¨®x+žy»Nhê^‹ÚÎhÚ.K‹¢4DbKÙ>{J{ÙjÂ"¢FõöÖW6‚ÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFTw&–EFôÖW6‚"’Â.h¨¢4Db{ÙjÎ‹ÚÎK‹®ZéîKÙ>{ÙjÂ"¢6Öö÷F‚ÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFU6WE6†FU6Öö÷F‚"’Â.Šëî{Úî[›>k¹XXž[Û"¢f÷†VÂÒÆ&VÅöæöFR†æöFW2ææWr‚%6†FW$æöFTÖF‚"’Â.hÈžXØ®[èNŠêzé~KÙ>{J[®Zû‚"¢f÷†VÂæ÷W&F–öâÒ$D•d”DR ¢f÷†VÂæ–çWG5³ÒæFVfVÇE÷fÇVRÒdõ„TÅõU%õ$D•U0¢Ö–æ–×VÒÒÆ&VÅöæöFR†æöFW2ææWr‚%6†FW$æöFTÖF‚"’Â.™™X‹niÈ[þKÙ>{J[®ZûŽ™‹.jÚ.˜XÉb"¢Ö–æ–×VÒæ÷W&F–öâÒ$Ô„”ÕTÒ ¢Ö–æ–×VÒæ–çWG5³ÒæFVfVÇE÷fÇVRÒÔ”åõdõ„TÅõ4•¤P¢f÷"æöFRÂ‚Â’–â€¢‡Fõ÷ö–çG2ÂÓ3cÂ#’Â‡Fõ÷6FbÂÓƒÂ#’Â‡FõöÖW6‚Â#Â#’À¢‡6Öö÷F‚ÂCƒÂ#’Â‡f÷†VÂÂÓ3cÂÓ#’Â†Ö–æ–×VÒÂÓƒÂÓ#’À¢“ ¢æöFRç&VçBÒg&ÖP¢æöFRæÆö6F–öâÒ‡‚Â’¢Fõ÷ö–çG2æ–çWG5²$6÷VçB%ÒæFVfVÇE÷fÇVRÒdõ„TÅõ4ÕÄU0¢FõöÖW6‚æ–çWG5²%F‡&W6†öÆB%ÒæFVfVÇE÷fÇVRÒã ¢FõöÖW6‚æ–çWG5²$FF—f—G’%ÒæFVfVÇE÷fÇVRÒã ¢6Öö÷F‚æ–çWG5²%6†FR6Öö÷F‚%ÒæFVfVÇE÷fÇVRÒG'VP¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².i».{«ò%ÒÂFõ÷ö–çG2æ–çWG5²$7W'fR%Ò¢Æ–æ·2ææWr‡Fõ÷ö–çG2æ÷WGWG5²%ö–çG2%ÒÂFõ÷6Fbæ–çWG5²%ö–çG2%Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XØ®[èB%ÒÂFõ÷6Fbæ–çWG5²%&F—W2%Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XØ®[èB%ÒÂf÷†VÂæ–çWG5³Ò¢Æ–æ·2ææWr‡f÷†VÂæ÷WGWG5³ÒÂÖ–æ–×VÒæ–çWG5³Ò¢Æ–æ·2ææWr†Ö–æ–×VÒæ÷WGWG5³ÒÂFõ÷6Fbæ–çWG5²%f÷†VÂ6—¦R%Ò¢Æ–æ·2ææWr‡Fõ÷6Fbæ÷WGWG5²%4Dbw&–B%ÒÂFõöÖW6‚æ–çWG5²$w&–B%Ò¢Æ–æ·2ææWr‡FõöÖW6‚æ÷WGWG5²$ÖW6‚%ÒÂ6Öö÷F‚æ–çWG5²$ÖW6‚%Ò¢Æ–æ·2ææWr‡6Öö÷F‚æ÷WGWG5²$ÖW6‚%ÒÂæöFUö÷WBæ–çWG5².XzKÙR%Ò¢&WGW&âw&÷W   ¦FVb'V–ÆEö&6·W÷7V&w&÷W‚“ ¢–çWG2Ò€¢‚.XzKÙR"Â$æöFU6ö6¶WDvVöÖWG'’"Â.ZH~yJŽi».{«þ8""’À¢‚.XØ®[èB"Â$æöFU6ö6¶WDfÆöB"Â.‹ÚþzêhŠ®™Ú.XØ®[èN8""’À¢‚.hŠ®™Ú.Xˆnjë^i["Â$æöFU6ö6¶WD–çB"Â.‹ÚþzêhŠ®™Ú.Xˆnjë^i[8""’À¢¢÷WGWG2Ò‚‚.XzKÙR"Â$æöFU6ö6¶WDvVöÖWG'’"Â.‹ÚþzêKÙ>{J{¹>iéÎûÈÎK¸^ZH~yJŽ8""’Â¢w&÷WÂæöFUö–âÂæöFUö÷WBÂg&ÖRÒæWu÷7V&w&÷W„$4µUõ5T$u$õUôäÔRÂ–çWG2Â÷WGWG2Âƒã3‚Âã3ÂãCb’¢æöFW2ÂÆ–æ·2Òw&÷WææöFW2Âw&÷WæÆ–æ·0¢6—&6ÆRÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFT7W'fU&–Ö—F—fT6—&6ÆR"’Â.yIþh‰ZH~yJŽ‹ÚþzêhŠ®™Ú.YÈb"¢7vVWÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFT7W'fUFôÖW6‚"’Â.k+þi».{«þhš¾hê‹Úþzê"¢w&–BÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFTÖW6…Fõ4Ddw&–B"’Â.h¨®‹Úþzê‹ÚÎK‹¢4Db{ÙjÂ"¢ÖW6‚ÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFTw&–EFôÖW6‚"’Â.h¨¢4Db{ÙjÎ‹ÚÎY¹î{ÙjÂ"¢f÷†VÂÒÆ&VÅöæöFR†æöFW2ææWr‚%6†FW$æöFTÖF‚"’Â.Šêzé~ZH~yJŽ‹ÚþzêKÙ>{J[®Zû‚"¢f÷†VÂæ÷W&F–öâÒ$D•d”DR ¢f÷†VÂæ–çWG5³ÒæFVfVÇE÷fÇVRÒdõ„TÅõU%õ$D•U0¢Ö–æ–×VÒÒÆ&VÅöæöFR†æöFW2ææWr‚%6†FW$æöFTÖF‚"’Â.™™X‹nZH~yJŽiÈ[þKÙ>{J[®Zû‚"¢Ö–æ–×VÒæ÷W&F–öâÒ$Ô„”ÕTÒ ¢Ö–æ–×VÒæ–çWG5³ÒæFVfVÇE÷fÇVRÒÔ”åõdõ„TÅõ4•¤P¢f÷"æöFRÂ‚Â’–â€¢†6—&6ÆRÂÓC#Â3#’Â‡7vVWÂÓCÂ#’Â†w&–BÂCÂ#’À¢†ÖW6‚ÂC#Â#’Â‡f÷†VÂÂÓC#ÂÓ#’Â†Ö–æ–×VÒÂÓCÂÓ#’À¢“ ¢æöFRç&VçBÒg&ÖP¢æöFRæÆö6F–öâÒ‡‚Â’¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².hŠ®™Ú.Xˆnjë^i[%ÒÂ6—&6ÆRæ–çWG5²%&W6öÇWF–öâ%Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XØ®[èB%ÒÂ6—&6ÆRæ–çWG5²%&F—W2%Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XzKÙR%ÒÂ7vVWæ–çWG5²$7W'fR%Ò¢Æ–æ·2ææWr†6—&6ÆRæ÷WGWG5³ÒÂ7vVWæ–çWG5²%&öf–ÆR7W'fR%Ò¢Æ–æ·2ææWr‡7vVWæ÷WGWG5²$ÖW6‚%ÒÂw&–Bæ–çWG5²$ÖW6‚%Ò¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XØ®[èB%ÒÂf÷†VÂæ–çWG5³Ò¢Æ–æ·2ææWr‡f÷†VÂæ÷WGWG5³ÒÂÖ–æ–×VÒæ–çWG5³Ò¢Æ–æ·2ææWr†Ö–æ–×VÒæ÷WGWG5³ÒÂw&–Bæ–çWG5²%f÷†VÂ6—¦R%Ò¢Æ–æ·2ææWr†w&–Bæ÷WGWG5³ÒÂÖW6‚æ–çWG5²$w&–B%Ò¢Æ–æ·2ææWr†ÖW6‚æ÷WGWG5²$ÖW6‚%ÒÂæöFUö÷WBæ–çWG5².XzKÙR%Ò¢&WGW&âw&÷W   ¦FVb'V–ÆE÷77F‡&÷Vv…÷7V&w&÷W†–æFW‚“ ¢Æ&VÂÒ5T$u$õUôäÔU5¶–æFW…Ð¢–çWG2Ò‚‚.XzKÙR"Â$æöFU6ö6¶WDvVöÖWG'’"Â.Kˆ®k‹ŽxH®™JXzKÙ^8""’Â¢÷WGWG2Ò‚‚.XzKÙR"Â$æöFU6ö6¶WDvVöÖWG'’"Â.˜þKÊ{¹žKˆ¾k‹Žy¨NxH®™JXzKÙ^8""’Â¢w&÷WÂæöFUö–âÂæöFUö÷WBÂg&ÖRÒæWu÷7V&w&÷W†Æ&VÂÂ–çWG2Â÷WGWG2Âƒã3Âã3Âã3’¢æ÷FRÒFEöÆ&VÂ†w&÷WææöFW2Â.š(NyYžˆ¨.x+žûÉ®Yî{ºÞYÊŽjÚN[ÈXù"²Æ&VÂÂÓ#ÂÓ#Âg&ÖR¢æ÷FRçv–GF‚Ò3# ¢æ÷FRæ†V–v‡BÒƒ ¢Æ–æ·2Òw&÷WæÆ–æ·0¢Æ–æ·2ææWr†æöFUö–âæ÷WGWG5².XzKÙR%ÒÂæöFUö÷WBæ–çWG5².XzKÙR%Ò¢&WGW&âw&÷W   ¦FVbvWEöæöFUöw&÷W‚“ ¢w&÷WÒ'’æFFææöFUöw&÷W2ævWB„u$õUôäÔR¢–bw&÷W—2æ÷BæöæRæBw&÷WævWB‚'66†VÖ÷fW'6–öâ"’ÓÒ44„TÔõdU%4”ôâæBÆÂ€¢'’æFFææöFUöw&÷W2ævWB†æÖR’—2æ÷BæöæRf÷"æÖR–â5T$u$õUôäÔU0¢“ ¢&WGW&âw&÷W ¢&VÖ÷fUööÆEöw&÷W2‚ ¢6VÕöw&÷WÒ'V–ÆE÷6VÕ÷7V&w&÷W‚¢7W'fUöw&÷WÒ'V–ÆEö7W'fU÷7V&w&÷W‚¢6Æ–Ö%öw&÷WÒ'V–ÆEö6Æ–Ö%÷7V&w&÷W‚¢f÷†VÅöw&÷WÒ'V–ÆE÷f÷†VÅ÷7V&w&÷W‚¢6–Æ†÷VWGFUöw&÷WÒ'V–ÆE÷77F‡&÷Vv…÷7V&w&÷WƒB¢7W&f6Uöw&÷WÒ'V–ÆE÷77F‡&÷Vv…÷7V&w&÷WƒR¢'V–ÆEö&6·W÷7V&w&÷W‚¢7V&w&÷W2Ò€¢6VÕöw&÷WÂ7W'fUöw&÷WÂ6Æ–Ö%öw&÷WÂf÷†VÅöw&÷WÀ¢6–Æ†÷VWGFUöw&÷WÂ7W&f6Uöw&÷WÀ¢ ¢w&÷WÒ'’æFFææöFUöw&÷W2ææWr„u$õUôäÔRÂ$vVöÖWG'”æöFUG&VR"¢w&÷W²'66†VÖ÷fW'6–öâ%ÒÒ44„TÔõdU%4”ôà¢6ö6¶WEöÒw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÕ4ô4´UEôô$¤T5EôÂ–åö÷WCÒ$”åUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WDö&¦V7B"¢6ö6¶WEö"Òw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÕ4ô4´UEôô$¤T5Eô"Â–åö÷WCÒ$”åUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WDö&¦V7B"¢&F—W5÷6ö6¶WBÒw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÕ4ô4´UEõ$D•U2Â–åö÷WCÒ$”åUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WDfÆöB"¢&W6öÇWF–öå÷6ö6¶WBÒw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÕ4ô4´UEõ$U4ôÅUD”ôâÂ–åö÷WCÒ$”åUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WD–çB"¢6Æ–Ö%÷6ö6¶WBÒw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÕ4ô4´UEô4Ä”Ô"Â–åö÷WCÒ$”åUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WDfÆöB"¢ÖFW&–Å÷6ö6¶WBÒw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÕ4ô4´UEôÔDU$”ÂÂ–åö÷WCÒ$”åUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WDÖFW&–Â"¢vVöÖWG'•÷6ö6¶WBÒw&÷Wæ–çFW&f6RææWu÷6ö6¶WB†æÖSÒ.XzKÙR"Â–åö÷WCÒ$õUEUB"Â6ö6¶WE÷G—SÒ$æöFU6ö6¶WDvVöÖWG'’"¢6ö6¶WEöæFW67&—F–öâÒ.Xø.KˆîŠêzé~y¨NKŠNKŠ®™zÞYŽ{ÙjÎKŠÞy¨NzÊÎKˆKŠ®8" ¢6ö6¶WEö"æFW67&—F–öâÒ.Xø.KˆîŠêzé~y¨NKŠNKŠ®™zÞYŽ{ÙjÎKŠÞy¨NzÊÎK¨ÎKŠ®8" ¢&F—W5÷6ö6¶WBæFW67&—F–öâÒ.xH®™JXØ®[èNûÈÎYÎi{nXk>Zé®KÙ>{J[®ZûŽKˆîxŠÎ™JŠhny¹nˆÈ>Y»N8" ¢&W6öÇWF–öå÷6ö6¶WBæFW67&—F–öâÒ.hŠ®™Ú.Xˆnjë^i[ûÈÎZH~yJŽ‹ÚþzêKÛþyJŽûÉ¾[Ù>X˜Þi».{«þy»NX{®KÙ>{J‹zþ[èNKˆÞkhŽ‹KžŠú^XÎ8" ¢6Æ–Ö%÷6ö6¶WBæFW67&—F–öâÒ.k+þKŠNZ8k9^{«þy¨NxŠÎ™J[Ë®[ªnûÈÃX‹8" ¢ÖFW&–Å÷6ö6¶WBæFW67&—F–öâÒ.xH®™JxêþKÛþyJŽy¨NiÙ‹JŽ8" ¢vVöÖWG'•÷6ö6¶WBæFW67&—F–öâÒ.yIþh‰y¨NxH®™Jxêþ{ÙjÎ8" ¢6ö6¶WEöæ†–FUö–åöÖöF–f–W"ÒG'VP¢6ö6¶WEö"æ†–FUö–åöÖöF–f–W"ÒG'VP¢&F—W5÷6ö6¶WBæÖ–å÷fÇVRÒã ¢&F—W5÷6ö6¶WBæFVfVÇE÷fÇVRÒDTdTÅEõ$D•U0¢&W6öÇWF–öå÷6ö6¶WBæÖ–å÷fÇVRÒ ¢&W6öÇWF–öå÷6ö6¶WBæFVfVÇE÷fÇVRÒDTdTÅEõ$U4ôÅUD”ôà¢6Æ–Ö%÷6ö6¶WBæÖ–å÷fÇVRÒã ¢6Æ–Ö%÷6ö6¶WBæÖ…÷fÇVRÒã ¢6Æ–Ö%÷6ö6¶WBæFVfVÇE÷fÇVRÒDTdTÅEô4Ä”Ô  ¢æöFW2ÂÆ–æ·2Òw&÷WææöFW2Âw&÷WæÆ–æ·0¢g&ÖW2ÒµÐ¢f÷"–æFW‚ÂÆ&VÂ–âVçVÖW&FR„e$ÔUôÄ$TÅ2“ ¢g&ÖW2æVæB†FEög&ÖR†æöFW2ÂÆ&VÂÂƒãC"Âã3BÂã#‚’ÂÓƒ²–æFW‚¢3ƒÂSÂ3CÂSc’¢w&÷Wö–çWBÒÆ&VÅöæöFR†æöFW2ææWr‚$æöFTw&÷W–çWB"’Â.‹é>XZ^ûÉ®KŠNKŠ®xšžKÙ>8XØ®[èN8Xˆnjë^i[8xŠÎ™J[Ë®[ªn8iÙ‹J‚"¢w&÷Wö–çWBç&VçBÒg&ÖW5³Ð¢w&÷Wö–çWBæÆö6F–öâÒƒ3Â#¢w&÷Wö÷WGWBÒÆ&VÅöæöFR†æöFW2ææWr‚$æöFTw&÷W÷WGWB"’Â.‹é>X{®ûÉ®xH®™JXzKÙR"¢w&÷Wö÷WGWBç&VçBÒg&ÖW5³UÐ¢w&÷Wö÷WGWBæÆö6F–öâÒƒ##ÂÓ#c ¢FVbÖF…öæöFR†g&ÖRÂ÷W&F–öâÂ¦÷W&æG2ÂÆ&VÃÒ""“ ¢æöFRÒÆ&VÅöæöFR†æöFW2ææWr‚%6†FW$æöFTÖF‚"’ÂÆ&VÂ÷"‚.i[ZÚb"²÷W&F–öâ’¢æöFRæ÷W&F–öâÒ÷W&F–öà¢æöFRç&VçBÒg&ÖP¢æöFRæÆö6F–öâÒƒ3ÂÓ#c¢f÷"–æFWƒ"Â÷W&æB–âVçVÖW&FR†÷W&æG2“ ¢–b—6–ç7Fæ6R†÷W&æBÂ†–çBÂfÆöB’“ ¢æöFRæ–çWG5¶–æFWƒ%ÒæFVfVÇE÷fÇVRÒ÷W&æ@¢VÇ6S ¢Æ–æ·2ææWr†÷W&æBÂæöFRæ–çWG5¶–æFWƒ%Ò¢&WGW&âæöFRæ÷WGWG5³Ð ¢–ç7Fæ6W2ÒµÐ¢f÷"–æFW‚Â‡7V&w&÷WÂg&ÖR’–âVçVÖW&FR‡¦—‡7V&w&÷W2Âg&ÖW2’“ ¢æöFRÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFTw&÷W"’Â.‹>yJ‚"²7V&w&÷WææÖR¢æöFRææöFU÷G&VRÒ7V&w&÷W ¢æöFRç&VçBÒg&ÖP¢æöFRæÆö6F–öâÒƒ3Â#¢–ç7Fæ6W2æVæB†æöFR ¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEôô$¤T5EôÒÂ–ç7Fæ6W5³Òæ–çWG5µ4ô4´UEôô$¤T5EôÒ¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEôô$¤T5Eô%ÒÂ–ç7Fæ6W5³Òæ–çWG5µ4ô4´UEôô$¤T5Eô%Ò¢Æ–æ·2ææWr†–ç7Fæ6W5³Òæ÷WGWG5².‹ë’%ÒÂ–ç7Fæ6W5³Òæ–çWG5².‹ë’%Ò¢Æ–æ·2ææWr†–ç7Fæ6W5³Òæ÷WGWG5².i».{«ò%ÒÂ–ç7Fæ6W5³%Òæ–çWG5².XzKÙR%Ò¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEôô$¤T5EôÒÂ–ç7Fæ6W5³%Òæ–çWG5².xšžKÙ2%Ò¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEôô$¤T5Eô%ÒÂ–ç7Fæ6W5³%Òæ–çWG5².xšžKÙ2"%Ò¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEõ$D•U5ÒÂ–ç7Fæ6W5³%Òæ–çWG5².XØ®[èB%Ò¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEô4Ä”Ô%ÒÂ–ç7Fæ6W5³%Òæ–çWG5².xŠÎ™J[Ë®[ªb%Ò¢Æ–æ·2ææWr†–ç7Fæ6W5³%Òæ÷WGWG5².XzKÙR%ÒÂ–ç7Fæ6W5³5Òæ–çWG5².i».{«ò%Ò¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEõ$D•U5ÒÂ–ç7Fæ6W5³5Òæ–çWG5².XØ®[èB%Ò¢Æ–æ·2ææWr†–ç7Fæ6W5³5Òæ÷WGWG5².XzKÙR%ÒÂ–ç7Fæ6W5³EÒæ–çWG5².XzKÙR%Ò¢Æ–æ·2ææWr†–ç7Fæ6W5³EÒæ÷WGWG5².XzKÙR%ÒÂ–ç7Fæ6W5³UÒæ–çWG5².XzKÙR%Ò ¢6WEöÖFW&–ÂÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFU6WDÖFW&–Â"’Â.Šëî{ÚîxH®™JiÙ‹J‚"¢6WEöÖFW&–Âç&VçBÒg&ÖW5³UÐ¢6WEöÖFW&–ÂæÆö6F–öâÒƒ3ÂÓc¢Æ–æ·2ææWr†–ç7Fæ6W5³UÒæ÷WGWG5².XzKÙR%ÒÂ6WEöÖFW&–Âæ–çWG5²$vVöÖWG'’%Ò¢Æ–æ·2ææWr†w&÷Wö–çWBæ÷WGWG5µ4ô4´UEôÔDU$”ÅÒÂ6WEöÖFW&–Âæ–çWG5²$ÖFW&–Â%Ò ¢&F—W5öæöç÷6—F—fRÒÖF…öæöFR€¢g&ÖW5³UÒÂ$ÄU55õD„â"Âw&÷Wö–çWBæ÷WGWG5µ4ô4´UEõ$D•U5ÒÂRÓ’À¢Æ&VÃÒ.XØ®[èN™ÙîjÚ>i{n‹é>X{®z›®XzKÙR"À¢¢V×G•÷GV&RÒÆ&VÅöæöFR†æöFW2ææWr‚$vVöÖWG'”æöFU7v—F6‚"’Â.XØ®[èN™ÙîjÚ>i{nix˜	®KÙ>{JŠêzér"¢V×G•÷GV&Ræ–çWE÷G—RÒ$tTôÔUE%’ ¢V×G•÷GV&Rç&VçBÒg&ÖW5³UÐ¢V×G•÷GV&RæÆö6F–öâÒƒ3ÂÓ#¢Æ–æ·2ææWr‡&F—W5öæöç÷6—F—fRÂV×G•÷GV&Ræ–çWG5²%7v—F6‚%Ò¢Æ–æ·2ææWr‡6WEöÖFW&–Âæ÷WGWG5²$vVöÖWG'’%ÒÂV×G•÷GV&Ræ–çWG5²$fÇ6R%Ò¢Æ–æ·2ææWr†V×G•÷GV&Ræ÷WGWG5²$÷WGWB%ÒÂw&÷Wö÷WGWBæ–çWG5².XzKÙR%Ò¢&WGW&âw&÷W  