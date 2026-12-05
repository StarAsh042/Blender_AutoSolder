"""Geometry nodes for the six-area voxel solder pipeline (PR11).

Areas:
1. 获取物体交界线
2. 清理并改为平滑曲线
3. 转换为体素（默认为平滑光影）
4. 控制沿着物体面爬锡
5. 控制焊锡剪影变化（后续开发）
6. 控制焊锡表面形态（后续开发）

Contact angle and source-object SDF cuts were removed in 0.9.0. The tube is
swept directly from the intersection seam and voxelized without cutting into
the source solids.
"""
import bmesh
import bpy
from mathutils.bvhtree import BVHTree

GROUP_NAME = "Blender_AutoSolder"
SOCKET_OBJECT_A = "物体 A"
SOCKET_OBJECT_B = "物体 B"
SOCKET_RADIUS = "半径"
SOCKET_RESOLUTION = "截面分段数"
SOCKET_MATERIAL = "材质"
SCHEMA_VERSION = 6
DEFAULT_RADIUS = 0.05
DEFAULT_RESOLUTION = 32
SEAM_SAMPLES = 64
VOXEL_PER_RADIUS = 4.0
MIN_VOXEL_SIZE = 1e-4

FRAME_SEAM = "获取物体交界线"
FRAME_CURVE = "清理并改为平滑曲线"
FRAME_VOXEL = "转换为体素（默认为平滑光影）"
FRAME_CLIMB = "控制沿着物体面爬锡"
FRAME_SILHOUETTE = "控制焊锡剪影变化（后续开发）"
FRAME_SURFACE = "控制焊锡表面形态（后续开发）"
FRAME_LABELS = (
    FRAME_SEAM,
    FRAME_CURVE,
    FRAME_VOXEL,
    FRAME_CLIMB,
    FRAME_SILHOUETTE,
    FRAME_SURFACE,
)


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


def get_node_group():
    group = bpy.data.node_groups.get(GROUP_NAME)
    if group is not None and group.get("schema_version") == SCHEMA_VERSION:
        return group
    if group is not None:
        bpy.data.node_groups.remove(group)

    group = bpy.data.node_groups.new(GROUP_NAME, "GeometryNodeTree")
    group["schema_version"] = SCHEMA_VERSION
    socket_a = group.interface.new_socket(name=SOCKET_OBJECT_A, in_out="INPUT", socket_type="NodeSocketObject")
    socket_b = group.interface.new_socket(name=SOCKET_OBJECT_B, in_out="INPUT", socket_type="NodeSocketObject")
    radius_socket = group.interface.new_socket(name=SOCKET_RADIUS, in_out="INPUT", socket_type="NodeSocketFloat")
    resolution_socket = group.interface.new_socket(name=SOCKET_RESOLUTION, in_out="INPUT", socket_type="NodeSocketInt")
    material_socket = group.interface.new_socket(name=SOCKET_MATERIAL, in_out="INPUT", socket_type="NodeSocketMaterial")
    geometry_socket = group.interface.new_socket(name="几何", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    socket_a.description = "参与计算的两个闭合网格中的第一个。"
    socket_b.description = "参与计算的两个闭合网格中的第二个。"
    radius_socket.description = "焊锡剖面圆弧的半径，同时决定爬锡覆盖范围。"
    resolution_socket.description = "焊锡剖面圆的分段数，越大越圆滑。"
    material_socket.description = "焊锡环使用的材质。"
    geometry_socket.description = "生成的焊锡环网格。"
    socket_a.hide_in_modifier = True
    socket_b.hide_in_modifier = True
    radius_socket.min_value = 0.0
    radius_socket.default_value = DEFAULT_RADIUS
    resolution_socket.min_value = 0
    resolution_socket.default_value = DEFAULT_RESOLUTION

    nodes = group.nodes
    links = group.links
    colors = (
        (0.46, 0.30, 0.18),
        (0.36, 0.42, 0.22),
        (0.28, 0.38, 0.44),
        (0.44, 0.32, 0.40),
        (0.38, 0.30, 0.46),
        (0.30, 0.30, 0.30),
    )
    frame_specs = (
        (-1420, 420, 560, 900),
        (-780, 420, 460, 520),
        (-240, 420, 820, 1080),
        (660, 420, 380, 360),
        (1120, 420, 380, 360),
        (1580, 420, 460, 620),
    )
    frames = {}
    for label, color, spec in zip(FRAME_LABELS, colors, frame_specs):
        frames[label] = add_frame(nodes, label, color, *spec)

    layout = {}
    counters = {}

    def place(node, frame, x=None, y=None):
        if x is None:
            index = counters.get(frame, 0)
            counters[frame] = index + 1
            x = (index % 4) * 210
            y = -(index // 4) * 210
        layout[node] = (frame, x, y)
        return node

    def math_node(frame, operation, *operands):
        node = place(nodes.new("ShaderNodeMath"), frame)
        node.operation = operation
        for index, operand in enumerate(operands):
            if operand is None:
                continue
            if isinstance(operand, (int, float)):
                node.inputs[index].default_value = float(operand)
            else:
                links.new(operand, node.inputs[index])
        return node.outputs[0]

    # 1. 获取物体交界线
    group_input = place(nodes.new("NodeGroupInput"), FRAME_SEAM, 30, 500)
    info_a = place(nodes.new("GeometryNodeObjectInfo"), FRAME_SEAM, 30, 220)
    info_b = place(nodes.new("GeometryNodeObjectInfo"), FRAME_SEAM, 30, -40)
    info_a.inputs["As Instance"].default_value = False
    info_b.inputs["As Instance"].default_value = False
    transform_a = place(nodes.new("GeometryNodeTransform"), FRAME_SEAM, 270, 220)
    transform_b = place(nodes.new("GeometryNodeTransform"), FRAME_SEAM, 270, -40)
    boolean = place(nodes.new("GeometryNodeMeshBoolean"), FRAME_SEAM, 30, -360)
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    separate = place(nodes.new("GeometryNodeSeparateGeometry"), FRAME_SEAM, 270, -360)
    separate.domain = "EDGE"

    links.new(group_input.outputs[SOCKET_OBJECT_A], info_a.inputs["Object"])
    links.new(group_input.outputs[SOCKET_OBJECT_B], info_b.inputs["Object"])
    for info, transform in ((info_a, transform_a), (info_b, transform_b)):
        links.new(info.outputs["Geometry"], transform.inputs["Geometry"])
        links.new(info.outputs["Location"], transform.inputs["Translation"])
        links.new(info.outputs["Rotation"], transform.inputs["Rotation"])
        links.new(info.outputs["Scale"], transform.inputs["Scale"])
    links.new(transform_a.outputs["Geometry"], boolean.inputs[1])
    links.new(transform_b.outputs["Geometry"], boolean.inputs[1])
    links.new(boolean.outputs["Mesh"], separate.inputs["Geometry"])
    links.new(boolean.outputs["Intersecting Edges"], separate.inputs["Selection"])

    # 2. 清理并改为平滑曲线
    mesh_to_curve = place(nodes.new("GeometryNodeMeshToCurve"), FRAME_CURVE, 30, 260)
    resample = place(nodes.new("GeometryNodeResampleCurve"), FRAME_CURVE, 250, 260)
    links.new(separate.outputs["Selection"], mesh_to_curve.inputs["Mesh"])
    links.new(mesh_to_curve.outputs["Curve"], resample.inputs["Curve"])
    resample.inputs["Count"].default_value = SEAM_SAMPLES
    seam = resample.outputs["Curve"]

    # 3. 转换为体素（默认为平滑光影）
    profile_circle = place(nodes.new("GeometryNodeCurvePrimitiveCircle"), FRAME_VOXEL, 30, 620)
    links.new(group_input.outputs[SOCKET_RESOLUTION], profile_circle.inputs["Resolution"])
    links.new(group_input.outputs[SOCKET_RADIUS], profile_circle.inputs["Radius"])
    curve_to_mesh = place(nodes.new("GeometryNodeCurveToMesh"), FRAME_VOXEL, 280, 620)
    links.new(seam, curve_to_mesh.inputs["Curve"])
    links.new(profile_circle.outputs[0], curve_to_mesh.inputs["Profile Curve"])

    voxel_size = math_node(
        FRAME_VOXEL,
        "MAXIMUM",
        math_node(FRAME_VOXEL, "DIVIDE", group_input.outputs[SOCKET_RADIUS], VOXEL_PER_RADIUS),
        MIN_VOXEL_SIZE,
    )
    grid = place(nodes.new("GeometryNodeMeshToSDFGrid"), FRAME_VOXEL, 30, 260)
    links.new(curve_to_mesh.outputs["Mesh"], grid.inputs["Mesh"])
    links.new(voxel_size, grid.inputs["Voxel Size"])
    grid_to_mesh = place(nodes.new("GeometryNodeGridToMesh"), FRAME_VOXEL, 280, 260)
    links.new(grid.outputs[0], grid_to_mesh.inputs["Grid"])
    grid_to_mesh.inputs["Threshold"].default_value = 0.0
    grid_to_mesh.inputs["Adaptivity"].default_value = 0.0
    shade_smooth = place(nodes.new("GeometryNodeSetShadeSmooth"), FRAME_VOXEL, 530, 260)
    links.new(grid_to_mesh.outputs["Mesh"], shade_smooth.inputs["Mesh"])
    shade_smooth.inputs["Shade Smooth"].default_value = True
    voxel_solid = shade_smooth.outputs["Mesh"]

    # 4. 控制沿着物体面爬锡（当前由半径决定，不对源物体做内部裁切）
    climb = place(nodes.new("NodeReroute"), FRAME_CLIMB, 30, 100)
    climb.label = "沿交界线爬锡：由半径控制覆盖范围"
    links.new(voxel_solid, climb.inputs[0])

    # 5. 控制焊锡剪影变化（后续开发）
    silhouette = place(nodes.new("NodeReroute"), FRAME_SILHOUETTE, 30, 100)
    silhouette.label = "剪影控制：后续开发"
    links.new(climb.outputs[0], silhouette.inputs[0])

    # 6. 控制焊锡表面形态（后续开发）
    set_material = place(nodes.new("GeometryNodeSetMaterial"), FRAME_SURFACE, 30, 300)
    links.new(silhouette.outputs[0], set_material.inputs["Geometry"])
    links.new(group_input.outputs[SOCKET_MATERIAL], set_material.inputs["Material"])

    radius_nonpositive = math_node(
        FRAME_SURFACE, "LESS_THAN", group_input.outputs[SOCKET_RADIUS], 1e-9
    )
    empty_tube = place(nodes.new("GeometryNodeSwitch"), FRAME_SURFACE, 30, 20)
    empty_tube.input_type = "GEOMETRY"
    links.new(radius_nonpositive, empty_tube.inputs["Switch"])
    links.new(set_material.outputs["Geometry"], empty_tube.inputs["False"])
    group_output = place(nodes.new("NodeGroupOutput"), FRAME_SURFACE, 280, 20)
    links.new(empty_tube.outputs["Output"], group_output.inputs["几何"])

    for node in nodes:
        node.parent = None
    for label, frame in frames.items():
        x, y, width, height = frame_specs[FRAME_LABELS.index(label)]
        frame.location = (x, y)
        frame.width = width
        frame.height = height
    for node, (label, x, y) in layout.items():
        node.parent = frames[label]
        node.location = (x, y)
    return group
