"""Geometry nodes for the revised six-area voxel solder pipeline (PR11).

The six requested functional areas are real nested node groups.  The active
voxel path is curve -> points -> SDF grid -> mesh; the soft-tube path is kept
as a labeled backup group for future live editing work.
"""
import bmesh
import bpy
from mathutils.bvhtree import BVHTree

GROUP_NAME = "Blender_AutoSolder"
SOCKET_OBJECT_A = "物体 A"
SOCKET_OBJECT_B = "物体 B"
SOCKET_RADIUS = "半径"
SOCKET_RESOLUTION = "截面分段数"
SOCKET_CLIMB = "爬锡强度"
SOCKET_MATERIAL = "材质"
SCHEMA_VERSION = 7
DEFAULT_RADIUS = 0.05
DEFAULT_RESOLUTION = 32
DEFAULT_CLIMB = 0.5
SEAM_SAMPLES = 64
VOXEL_SAMPLES = 320
VOXEL_PER_RADIUS = 4.0
MIN_VOXEL_SIZE = 1e-4

# Deterministic node-graph layout: every node snaps to this grid so columns
# and rows line up, and every label gets enough width to render in full.
GRID_STEP = 20
LABEL_CJK_WIDTH = 11
LABEL_ASCII_WIDTH = 7
LABEL_PADDING = 34
NODE_WIDTH_MIN = 150
NODE_WIDTH_MAX = 280
FRAME_PADDING = 40

FRAME_SEAM = "获取物体交界线"
FRAME_CURVE = "清理并改为平滑曲线"
FRAME_VOXEL = "转换为体素（默认为平滑光影）"
FRAME_CLIMB = "控制沿着物体面爬锡"
FRAME_SILHOUETTE = "控制焊锡剪影变化（后续开发）"
FRAME_SURFACE = "控制焊锡表面形态（后续开发）"
FRAME_BACKUP = "备用软管（后续实时编辑优化）"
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
    "子组 获取物体交界线",
    "子组 清理并改为平滑曲线",
    "子组 控制沿着物体面爬锡",
    "子组 转换为体素（默认为平滑光影）",
    "子组 控制焊锡剪影变化（后续开发）",
    "子组 控制焊锡表面形态（后续开发）",
    "子组 备用软管（后续实时编辑优化）",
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


def label_width(label, cap=True):
    """Pixel width that keeps a Chinese/ASCII label on a single line."""
    units = sum(LABEL_CJK_WIDTH if "\u4e00" <= ch <= "\u9fff" else LABEL_ASCII_WIDTH for ch in label)
    width = max(NODE_WIDTH_MIN, units + LABEL_PADDING)
    return min(width, NODE_WIDTH_MAX) if cap else width


def snap(value):
    return int(round(value / GRID_STEP) * GRID_STEP)


def place_node(node, frame, x, y, width=None):
    """Snap a node to the layout grid, attach it to its frame, size its label."""
    node.parent = frame
    node.location = (snap(x), snap(y))
    wanted = width if width is not None else label_width(node.label)
    node.width = max(NODE_WIDTH_MIN, int(-(-wanted // GRID_STEP) * GRID_STEP))
    if hasattr(node, "height"):
        node.height = snap(node.height)
    return node


def frame_bounds(nodes, frame):
    """Return (min_x, min_y, max_x, max_y) of a frame's child nodes."""
    children = [node for node in nodes if node.parent == frame and node.type != "FRAME"]
    xs = [node.location.x for node in children]
    ys = [node.location.y for node in children]
    if not xs:
        return 0, 0, 0, 0
    return (
        min(xs), min(ys),
        max(node.location.x + node.width for node in children),
        max(node.location.y + node.height for node in children),
    )


def grid(col, row):
    """Non-negative local coordinates for a node inside its frame."""
    return (60 + col * 200, 60 + row * 160)


def fit_frame(frame, nodes):
    """Size a frame to contain all child nodes; keep its placement fixed."""
    min_x, min_y, max_x, max_y = frame_bounds(nodes, frame)
    frame.width = snap(max(max_x, 200) + FRAME_PADDING)
    frame.height = snap(max(max_y, 200) + FRAME_PADDING)
    return frame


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
    node_in = label_node(group.nodes.new("NodeGroupInput"), "入口 " + name)
    node_out = label_node(group.nodes.new("NodeGroupOutput"), "出口 " + name)
    frame = add_frame(group.nodes, name, color, -1160, 520, 1800, 1100)
    place_node(node_in, frame, *grid(0, 0))
    place_node(node_out, frame, *grid(8, 0))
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
        if group.name == GROUP_NAME or group.name.startswith("子组 "):
            bpy.data.node_groups.remove(group)


def build_seam_subgroup():
    inputs = (
        (SOCKET_OBJECT_A, "NodeSocketObject", "参与计算的两个闭合网格中的第一个。"),
        (SOCKET_OBJECT_B, "NodeSocketObject", "参与计算的两个闭合网格中的第二个。"),
    )
    outputs = (("几何", "NodeSocketGeometry", "两个网格的交界线与实体几何。"), ("边", "NodeSocketGeometry", "交界线的边几何。"))
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[0], inputs, outputs, (0.46, 0.30, 0.18))
    nodes, links = group.nodes, group.links
    info_a = label_node(nodes.new("GeometryNodeObjectInfo"), "读取物体 A 的世界几何")
    info_b = label_node(nodes.new("GeometryNodeObjectInfo"), "读取物体 B 的世界几何")
    transform_a = label_node(nodes.new("GeometryNodeTransform"), "把物体 A 变换到世界坐标")
    transform_b = label_node(nodes.new("GeometryNodeTransform"), "把物体 B 变换到世界坐标")
    boolean = label_node(nodes.new("GeometryNodeMeshBoolean"), "求两个网格的相交实体与交线")
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    separate = label_node(nodes.new("GeometryNodeSeparateGeometry"), "从相交结果中分离交界边")
    separate.domain = "EDGE"
    for node, x, y in (
        (info_a, *grid(0, 0)), (info_b, *grid(0, 2)),
        (transform_a, *grid(1, 0)), (transform_b, *grid(1, 2)),
        (boolean, *grid(2, 1)), (separate, *grid(3, 1)),
    ):
        place_node(node, frame, x, y)
    fit_frame(frame, nodes)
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
    links.new(boolean.outputs["Mesh"], node_out.inputs["几何"])
    links.new(boolean.outputs["Mesh"], separate.inputs["Geometry"])
    links.new(boolean.outputs["Intersecting Edges"], separate.inputs["Selection"])
    links.new(separate.outputs["Selection"], node_out.inputs["边"])
    return group


def build_curve_subgroup():
    inputs = (("边", "NodeSocketGeometry", "交界线边几何。"),)
    outputs = (("曲线", "NodeSocketGeometry", "清理并平滑后的交界线曲线。"), ("点", "NodeSocketGeometry", "沿曲线均匀采样的点。"))
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[1], inputs, outputs, (0.36, 0.42, 0.22))
    nodes, links = group.nodes, group.links
    to_curve = label_node(nodes.new("GeometryNodeMeshToCurve"), "把交界线边转为曲线")
    resample = label_node(nodes.new("GeometryNodeResampleCurve"), "按固定数量重采样使接缝平滑")
    to_points = label_node(nodes.new("GeometryNodeCurveToPoints"), "把曲线转换为等距采样点供体素使用")
    resample.inputs["Count"].default_value = SEAM_SAMPLES
    to_points.inputs["Count"].default_value = VOXEL_SAMPLES
    for node, x, y in ((to_curve, *grid(0, 1)), (resample, *grid(1, 1)), (to_points, *grid(2, 1))):
        place_node(node, frame, x, y)
    fit_frame(frame, nodes)
    links.new(node_in.outputs["边"], to_curve.inputs["Mesh"])
    links.new(to_curve.outputs["Curve"], resample.inputs["Curve"])
    links.new(resample.outputs["Curve"], node_out.inputs["曲线"])
    links.new(resample.outputs["Curve"], to_points.inputs["Curve"])
    links.new(to_points.outputs["Points"], node_out.inputs["点"])
    return group


def build_climb_subgroup():
    inputs = (
        ("几何", "NodeSocketGeometry", "待爬锡的曲线。"),
        ("物体 A", "NodeSocketObject", "参与计算的第一个物体。"),
        ("物体 B", "NodeSocketObject", "参与计算的第二个物体。"),
        ("半径", "NodeSocketFloat", "焊锡半径，决定爬锡覆盖量。"),
        ("爬锡强度", "NodeSocketFloat", "沿两壁法线爬锡的强度，0 到 1。"),
    )
    outputs = (("几何", "NodeSocketGeometry", "沿两壁爬锡后的曲线。"),)
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[2], inputs, outputs, (0.44, 0.32, 0.40))
    nodes, links = group.nodes, group.links
    info_a = label_node(nodes.new("GeometryNodeObjectInfo"), "读取壁面 A 的世界几何")
    info_b = label_node(nodes.new("GeometryNodeObjectInfo"), "读取壁面 B 的世界几何")
    transform_a = label_node(nodes.new("GeometryNodeTransform"), "把壁面 A 变换到世界坐标")
    transform_b = label_node(nodes.new("GeometryNodeTransform"), "把壁面 B 变换到世界坐标")
    normal_a = label_node(nodes.new("GeometryNodeInputNormal"), "壁面 A 的表面法线")
    normal_b = label_node(nodes.new("GeometryNodeInputNormal"), "壁面 B 的表面法线")
    sample_a = label_node(nodes.new("GeometryNodeSampleNearestSurface"), "在采样点处取壁面 A 法线")
    sample_b = label_node(nodes.new("GeometryNodeSampleNearestSurface"), "在采样点处取壁面 B 法线")
    sample_position = label_node(nodes.new("GeometryNodeInputPosition"), "采样点位置（向量）")
    add_normals = label_node(nodes.new("ShaderNodeVectorMath"), "合成两壁法线方向")
    add_normals.operation = "ADD"
    normalize = label_node(nodes.new("ShaderNodeVectorMath"), "归一化爬锡方向")
    normalize.operation = "NORMALIZE"
    scale = label_node(nodes.new("ShaderNodeVectorMath"), "按半径与爬锡强度缩放偏移")
    scale.operation = "SCALE"
    half = label_node(nodes.new("ShaderNodeMath"), "把爬锡强度限制为半数偏移")
    half.operation = "MULTIPLY"
    half.inputs[1].default_value = 0.5
    amount = label_node(nodes.new("ShaderNodeMath"), "计算实际爬锡偏移量")
    amount.operation = "MULTIPLY"
    set_pos = label_node(nodes.new("GeometryNodeSetPosition"), "将曲线点沿两壁方向偏移形成爬锡")
    positions = (
        (info_a, *grid(0, 0)), (info_b, *grid(0, 2)),
        (transform_a, *grid(1, 0)), (transform_b, *grid(1, 2)),
        (normal_a, *grid(0, 4)), (normal_b, *grid(1, 4)),
        (sample_position, *grid(2, 4)),
        (sample_a, *grid(3, 0)), (sample_b, *grid(3, 2)),
        (add_normals, *grid(4, 1)), (normalize, *grid(5, 1)),
        (half, *grid(4, 3)), (amount, *grid(5, 3)),
        (scale, *grid(6, 1)), (set_pos, *grid(7, 1)),
    )
    for node, x, y in positions:
        place_node(node, frame, x, y)
    fit_frame(frame, nodes)
    info_a.inputs["As Instance"].default_value = False
    info_b.inputs["As Instance"].default_value = False
    links.new(node_in.outputs["物体 A"], info_a.inputs["Object"])
    links.new(node_in.outputs["物体 B"], info_b.inputs["Object"])
    for info, transform in ((info_a, transform_a), (info_b, transform_b)):
        links.new(info.outputs["Geometry"], transform.inputs["Geometry"])
        links.new(info.outputs["Location"], transform.inputs["Translation"])
        links.new(info.outputs["Rotation"], transform.inputs["Rotation"])
        links.new(info.outputs["Scale"], transform.inputs["Scale"])
    links.new(transform_a.outputs["Geometry"], sample_a.inputs["Mesh"])
    links.new(transform_b.outputs["Geometry"], sample_b.inputs["Mesh"])
    links.new(normal_a.outputs["Normal"], sample_a.inputs["Value"])
    links.new(normal_b.outputs["Normal"], sample_b.inputs["Value"])
    links.new(sample_position.outputs["Position"], sample_a.inputs["Sample Position"])
    links.new(sample_position.outputs["Position"], sample_b.inputs["Sample Position"])
    links.new(sample_a.outputs["Value"], add_normals.inputs[0])
    links.new(sample_b.outputs["Value"], add_normals.inputs[1])
    links.new(add_normals.outputs["Vector"], normalize.inputs["Vector"])
    links.new(node_in.outputs["半径"], amount.inputs[0])
    links.new(node_in.outputs["爬锡强度"], half.inputs[0])
    links.new(half.outputs[0], amount.inputs[1])
    links.new(normalize.outputs["Vector"], scale.inputs[0])
    links.new(amount.outputs[0], scale.inputs["Scale"])
    links.new(node_in.outputs["几何"], set_pos.inputs["Geometry"])
    links.new(scale.outputs["Vector"], set_pos.inputs["Offset"])
    links.new(set_pos.outputs["Geometry"], node_out.inputs["几何"])
    return group


def build_voxel_subgroup():
    inputs = (
        ("曲线", "NodeSocketGeometry", "爬锡后的交界线曲线。"),
        ("半径", "NodeSocketFloat", "焊锡点半径与体素尺寸依据。"),
    )
    outputs = (("几何", "NodeSocketGeometry", "由曲线点直接生成的平滑光影体素网格。"),)
    group, node_in, node_out, frame = new_subgroup(SUBGROUP_NAMES[3], inputs, outputs, (0.28, 0.38, 0.44))
    nodes, links = group.nodes, group.links
    to_points = label_node(nodes.new("GeometryNodeCurveToPoints"), "从曲线直接生成等距点，不经过软管")
    to_sdf = label_node(nodes.new("GeometryNodePointsToSDFGrid"), "把点直接转换为 SDF 体素网格")
    to_mesh = label_node(nodes.new("GeometryNodeGridToMesh"), "把 SDF 网格转为实体网格")
    smooth = label_node(nodes.new("GeometryNodeSetShadeSmooth"), "设置平滑光影")
    voxel = label_node(nodes.new("ShaderNodeMath"), "按半径计算体素尺寸")
    voxel.operation = "DIVIDE"
    voxel.inputs[1].default_value = VOXEL_PER_RADIUS
    minimum = label_node(nodes.new("ShaderNodeMath"), "限制最小体素尺寸防止退化")
    minimum.operation = "MAXIMUM"
    minimum.inputs[1].default_value = MIN_VOXEL_SIZE
    for node, x, y in (
        (to_points, *grid(0, 1)), (to_sdf, *grid(1, 1)), (to_mesh, *grid(2, 1)),
        (smooth, *grid(3, 1)), (voxel, *grid(0, 3)), (minimum, *grid(1, 3)),
    ):
        place_node(node, frame, x, y)
    fit_frame(frame, nodes)
    to_points.inputs["Count"].default_value = VOXEL_SAMPLES
    to_mesh.inputs["Threshold"].default_value = 0.0
    to_mesh.inputs["Adaptivity"].default_value = 0.0
    smooth.inputs["Shade Smooth"].default_value = True
    links.new(node_in.outputs["曲线"], to_points.inputs["Curve"])
    links.new(to_points.outputs["Points"], to_sdf.inputs["Points"])
    links.new(node_in.outputs["半径"], to_sdf.inputs["Radius"])
    links.new(node_in.outputs["半径"], voxel.inputs[0])
    links.new(voxel.outputs[0], minimum.inputs[0])
    links.new(minimum.outputs[0], to_sdf.inputs["Voxel Size"])
    links.new(to_sdf.outputs["SDF Grid"], to_mesh.inputs["Grid"])
    links.new(to_mesh.outputs["Mesh"], smooth.inputs["Mesh"])
    links.new(smooth.outputs["Mesh"], node_out.inputs["几何"])
    return group


def build_backup_subgroup():
    inputs = (
        ("几何", "NodeSocketGeometry", "备用曲线。"),
        ("半径", "NodeSocketFloat", "软管截面半径。"),
        ("截面分段数", "NodeSocketInt", "软管截面分段数。"),
    )
    outputs = (("几何", "NodeSocketGeometry", "软管体素结果，仅备用。"),)
    group, node_in, node_out, frame = new_subgroup(BACKUP_SUBGROUP_NAME, inputs, outputs, (0.38, 0.30, 0.46))
    nodes, links = group.nodes, group.links
    circle = label_node(nodes.new("GeometryNodeCurvePrimitiveCircle"), "生成备用软管截面圆")
    sweep = label_node(nodes.new("GeometryNodeCurveToMesh"), "沿曲线扫掠软管")
    to_grid = label_node(nodes.new("GeometryNodeMeshToSDFGrid"), "把软管转为 SDF 网格")
    mesh = label_node(nodes.new("GeometryNodeGridToMesh"), "把 SDF 网格转回网格")
    voxel = label_node(nodes.new("ShaderNodeMath"), "计算备用软管体素尺寸")
    voxel.operation = "DIVIDE"
    voxel.inputs[1].default_value = VOXEL_PER_RADIUS
    minimum = label_node(nodes.new("ShaderNodeMath"), "限制备用最小体素尺寸")
    minimum.operation = "MAXIMUM"
    minimum.inputs[1].default_value = MIN_VOXEL_SIZE
    for node, x, y in (
        (circle, *grid(0, 0)), (sweep, *grid(1, 1)), (to_grid, *grid(2, 1)),
        (mesh, *grid(3, 1)), (voxel, *grid(0, 3)), (minimum, *grid(1, 3)),
    ):
        place_node(node, frame, x, y)
    fit_frame(frame, nodes)
    links.new(node_in.outputs["截面分段数"], circle.inputs["Resolution"])
    links.new(node_in.outputs["半径"], circle.inputs["Radius"])
    links.new(node_in.outputs["几何"], sweep.inputs["Curve"])
    links.new(circle.outputs[0], sweep.inputs["Profile Curve"])
    links.new(sweep.outputs["Mesh"], to_grid.inputs["Mesh"])
    links.new(node_in.outputs["半径"], voxel.inputs[0])
    links.new(voxel.outputs[0], minimum.inputs[0])
    links.new(minimum.outputs[0], to_grid.inputs["Voxel Size"])
    links.new(to_grid.outputs[0], mesh.inputs["Grid"])
    links.new(mesh.outputs["Mesh"], node_out.inputs["几何"])
    return group


def build_passthrough_subgroup(index):
    label = SUBGROUP_NAMES[index]
    inputs = (("几何", "NodeSocketGeometry", "上游焊锡几何。"),)
    outputs = (("几何", "NodeSocketGeometry", "透传给下游的焊锡几何。"),)
    group, node_in, node_out, frame = new_subgroup(label, inputs, outputs, (0.30, 0.30, 0.30))
    note = add_label(group.nodes, "预留节点：后续在此开发" + label, *grid(0, 2), frame)
    note.width = int(-(-label_width(note.label, cap=False) // GRID_STEP) * GRID_STEP)
    note.height = 80
    fit_frame(frame, group.nodes)
    links = group.links
    links.new(node_in.outputs["几何"], node_out.inputs["几何"])
    return group


def get_node_group():
    group = bpy.data.node_groups.get(GROUP_NAME)
    if group is not None and group.get("schema_version") == SCHEMA_VERSION and all(
        bpy.data.node_groups.get(name) is not None for name in SUBGROUP_NAMES
    ):
        return group
    remove_old_groups()

    seam_group = build_seam_subgroup()
    curve_group = build_curve_subgroup()
    climb_group = build_climb_subgroup()
    voxel_group = build_voxel_subgroup()
    silhouette_group = build_passthrough_subgroup(4)
    surface_group = build_passthrough_subgroup(5)
    build_backup_subgroup()
    subgroups = (
        seam_group, curve_group, climb_group, voxel_group,
        silhouette_group, surface_group,
    )

    group = bpy.data.node_groups.new(GROUP_NAME, "GeometryNodeTree")
    group["schema_version"] = SCHEMA_VERSION
    socket_a = group.interface.new_socket(name=SOCKET_OBJECT_A, in_out="INPUT", socket_type="NodeSocketObject")
    socket_b = group.interface.new_socket(name=SOCKET_OBJECT_B, in_out="INPUT", socket_type="NodeSocketObject")
    radius_socket = group.interface.new_socket(name=SOCKET_RADIUS, in_out="INPUT", socket_type="NodeSocketFloat")
    resolution_socket = group.interface.new_socket(name=SOCKET_RESOLUTION, in_out="INPUT", socket_type="NodeSocketInt")
    climb_socket = group.interface.new_socket(name=SOCKET_CLIMB, in_out="INPUT", socket_type="NodeSocketFloat")
    material_socket = group.interface.new_socket(name=SOCKET_MATERIAL, in_out="INPUT", socket_type="NodeSocketMaterial")
    geometry_socket = group.interface.new_socket(name="几何", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    socket_a.description = "参与计算的两个闭合网格中的第一个。"
    socket_b.description = "参与计算的两个闭合网格中的第二个。"
    radius_socket.description = "焊锡半径，同时决定体素尺寸与爬锡覆盖范围。"
    resolution_socket.description = "截面分段数，备用软管使用；当前曲线直出体素路径不消费该值。"
    climb_socket.description = "沿两壁法线的爬锡强度，0 到 1。"
    material_socket.description = "焊锡环使用的材质。"
    geometry_socket.description = "生成的焊锡环网格。"
    socket_a.hide_in_modifier = True
    socket_b.hide_in_modifier = True
    radius_socket.min_value = 0.0
    radius_socket.default_value = DEFAULT_RADIUS
    resolution_socket.min_value = 0
    resolution_socket.default_value = DEFAULT_RESOLUTION
    climb_socket.min_value = 0.0
    climb_socket.max_value = 1.0
    climb_socket.default_value = DEFAULT_CLIMB

    nodes, links = group.nodes, group.links
    frames = []
    FRAME_STEP = 320
    for index, label in enumerate(FRAME_LABELS):
        frames.append(add_frame(nodes, label, (0.42, 0.34, 0.28), -1900 + index * FRAME_STEP, 600, 300, 700))
    group_input = label_node(nodes.new("NodeGroupInput"), "输入：两个物体、半径、分段数、爬锡强度、材质")
    group_output = label_node(nodes.new("NodeGroupOutput"), "输出：焊锡几何")

    def math_node(frame, operation, *operands, label=""):
        node = label_node(nodes.new("ShaderNodeMath"), label or ("数学 " + operation))
        node.operation = operation
        place_node(node, frame, *grid(0, 3))
        for index2, operand in enumerate(operands):
            if isinstance(operand, (int, float)):
                node.inputs[index2].default_value = operand
            else:
                links.new(operand, node.inputs[index2])
        return node.outputs[0]

    place_node(group_input, frames[0], *grid(0, 0))
    place_node(group_output, frames[5], *grid(0, 4))
    instances = []
    for index, (subgroup, frame) in enumerate(zip(subgroups, frames)):
        node = label_node(nodes.new("GeometryNodeGroup"), "调用 " + subgroup.name)
        node.node_tree = subgroup
        place_node(node, frame, *grid(0, 1))
        instances.append(node)

    links.new(group_input.outputs[SOCKET_OBJECT_A], instances[0].inputs[SOCKET_OBJECT_A])
    links.new(group_input.outputs[SOCKET_OBJECT_B], instances[0].inputs[SOCKET_OBJECT_B])
    links.new(instances[0].outputs["边"], instances[1].inputs["边"])
    links.new(instances[1].outputs["曲线"], instances[2].inputs["几何"])
    links.new(group_input.outputs[SOCKET_OBJECT_A], instances[2].inputs["物体 A"])
    links.new(group_input.outputs[SOCKET_OBJECT_B], instances[2].inputs["物体 B"])
    links.new(group_input.outputs[SOCKET_RADIUS], instances[2].inputs["半径"])
    links.new(group_input.outputs[SOCKET_CLIMB], instances[2].inputs["爬锡强度"])
    links.new(instances[2].outputs["几何"], instances[3].inputs["曲线"])
    links.new(group_input.outputs[SOCKET_RADIUS], instances[3].inputs["半径"])
    links.new(instances[3].outputs["几何"], instances[4].inputs["几何"])
    links.new(instances[4].outputs["几何"], instances[5].inputs["几何"])

    set_material = label_node(nodes.new("GeometryNodeSetMaterial"), "设置焊锡材质")
    place_node(set_material, frames[5], *grid(0, 2))
    links.new(instances[5].outputs["几何"], set_material.inputs["Geometry"])
    links.new(group_input.outputs[SOCKET_MATERIAL], set_material.inputs["Material"])

    radius_nonpositive = math_node(
        frames[5], "LESS_THAN", group_input.outputs[SOCKET_RADIUS], 1e-9,
        label="半径非正时输出空几何",
    )
    empty_tube = label_node(nodes.new("GeometryNodeSwitch"), "半径非正时旁通体素计算")
    empty_tube.input_type = "GEOMETRY"
    place_node(empty_tube, frames[5], *grid(0, 3))
    links.new(radius_nonpositive, empty_tube.inputs["Switch"])
    links.new(set_material.outputs["Geometry"], empty_tube.inputs["False"])
    links.new(empty_tube.outputs["Output"], group_output.inputs["几何"])

    for frame in frames:
        fit_frame(frame, nodes)
    nodes.active = None
    return group
