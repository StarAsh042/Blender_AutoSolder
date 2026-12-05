import math

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

GROUP_NAME = "Blender_AutoSolder"
SOCKET_OBJECT_A = "物体 A"
SOCKET_OBJECT_B = "物体 B"
SOCKET_RADIUS = "半径"
SOCKET_RESOLUTION = "截面分段数"
SOCKET_CONTACT_ANGLE = "接触角"
SOCKET_MATERIAL = "材质"
SCHEMA_VERSION = 5
DEFAULT_RADIUS = 0.05
DEFAULT_RESOLUTION = 32
DEFAULT_CONTACT_ANGLE = 40.0
MIN_CONTACT_ANGLE = 5.0
MAX_CONTACT_ANGLE = 90.0
DEGREES = math.pi / 180.0
SEAM_SAMPLES = 64
VOXEL_PER_RADIUS = 4.0
MIN_VOXEL_SIZE = 1e-4
MIN_WEDGE_SINE = 1e-3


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
    angle_socket = group.interface.new_socket(name=SOCKET_CONTACT_ANGLE, in_out="INPUT", socket_type="NodeSocketFloat")
    material_socket = group.interface.new_socket(name=SOCKET_MATERIAL, in_out="INPUT", socket_type="NodeSocketMaterial")
    geometry_socket = group.interface.new_socket(name="几何", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    socket_a.description = "参与计算的两个闭合网格中的第一个。"
    socket_b.description = "参与计算的两个闭合网格中的第二个。"
    radius_socket.description = "焊锡剖面圆弧的半径。"
    resolution_socket.description = "焊锡剖面圆的分段数，越大越圆滑。"
    angle_socket.description = "焊锡表面与壁面在接触线处的夹角，单位为度。"
    material_socket.description = "焊锡环使用的材质。"
    geometry_socket.description = "生成的焊锡环网格。"
    radius_socket.min_value = 0.0
    radius_socket.default_value = DEFAULT_RADIUS
    resolution_socket.min_value = 0
    resolution_socket.default_value = DEFAULT_RESOLUTION
    angle_socket.min_value = MIN_CONTACT_ANGLE
    angle_socket.max_value = MAX_CONTACT_ANGLE
    angle_socket.default_value = DEFAULT_CONTACT_ANGLE

    nodes = group.nodes
    links = group.links
    input_frame = add_frame(nodes, "输入", (0.20, 0.32, 0.48), -1020, 400, 240, 420)
    world_frame = add_frame(nodes, "世界坐标几何", (0.24, 0.40, 0.30), -700, 400, 620, 620)
    seam_frame = add_frame(nodes, "交界线", (0.46, 0.30, 0.18), 0, 400, 700, 700)
    axis_frame = add_frame(nodes, "管轴偏移", (0.40, 0.32, 0.44), 760, 400, 900, 1200)
    tube_frame = add_frame(nodes, "焊锡管", (0.46, 0.22, 0.34), 1740, 400, 620, 520)
    voxel_frame = add_frame(nodes, "体素裁切", (0.30, 0.36, 0.42), 2440, 400, 760, 900)
    output_frame = add_frame(nodes, "输出", (0.28, 0.28, 0.28), 3280, 400, 220, 200)
    frames = {
        input_frame: (-1020, 400),
        world_frame: (-700, 400),
        seam_frame: (0, 400),
        axis_frame: (760, 400),
        tube_frame: (1740, 400),
        voxel_frame: (2440, 400),
        output_frame: (3280, 400),
    }

    layout = {}
    counters = {}

    def place(node, frame, x=None, y=None):
        if x is None:
            index = counters.get(frame, 0)
            counters[frame] = index + 1
            x = (index % 4) * 220
            y = -(index // 4) * 200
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

    def vector_math(frame, operation, operand_a, operand_b=None):
        node = place(nodes.new("ShaderNodeVectorMath"), frame)
        node.operation = operation
        links.new(operand_a, node.inputs[0])
        if operand_b is not None:
            index = 3 if operation == "SCALE" else 1
            links.new(operand_b, node.inputs[index])
        return node

    group_input = place(nodes.new("NodeGroupInput"), input_frame, 40, 260)
    group_output = place(nodes.new("NodeGroupOutput"), output_frame, 40, 40)

    info_a = place(nodes.new("GeometryNodeObjectInfo"), world_frame, 40, 440)
    info_b = place(nodes.new("GeometryNodeObjectInfo"), world_frame, 40, 180)
    info_a.inputs["As Instance"].default_value = False
    info_b.inputs["As Instance"].default_value = False
    transform_a = place(nodes.new("GeometryNodeTransform"), world_frame, 320, 440)
    transform_b = place(nodes.new("GeometryNodeTransform"), world_frame, 320, 180)
    boolean = place(nodes.new("GeometryNodeMeshBoolean"), world_frame, 40, -80)
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    separate = place(nodes.new("GeometryNodeSeparateGeometry"), world_frame, 40, -320)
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

    mesh_to_curve = place(nodes.new("GeometryNodeMeshToCurve"), seam_frame, 40, 520)
    resample = place(nodes.new("GeometryNodeResampleCurve"), seam_frame, 320, 520)
    links.new(separate.outputs["Selection"], mesh_to_curve.inputs["Mesh"])
    links.new(mesh_to_curve.outputs["Curve"], resample.inputs["Curve"])
    resample.inputs["Count"].default_value = SEAM_SAMPLES
    seam = resample.outputs["Curve"]

    position_field = place(nodes.new("GeometryNodeInputPosition"), axis_frame, 40, 1240).outputs[0]
    normal_field = place(nodes.new("GeometryNodeInputNormal"), axis_frame, 40, 1060).outputs["Normal"]

    def surface_normal(frame, geometry):
        node = place(nodes.new("GeometryNodeSampleNearestSurface"), frame)
        node.data_type = "FLOAT_VECTOR"
        links.new(geometry, node.inputs["Mesh"])
        links.new(normal_field, node.inputs["Value"])
        links.new(position_field, node.inputs["Sample Position"])
        return node

    normal_a = surface_normal(axis_frame, transform_a.outputs["Geometry"]).outputs["Value"]
    normal_b = surface_normal(axis_frame, transform_b.outputs["Geometry"]).outputs["Value"]
    normal_dot = vector_math(axis_frame, "DOT_PRODUCT", normal_a, normal_b).outputs["Value"]
    dot_clamped = math_node(
        axis_frame,
        "MINIMUM",
        math_node(axis_frame, "MAXIMUM", normal_dot, -1.0),
        1.0,
    )
    wedge = math_node(axis_frame, "ARCCOSINE", dot_clamped)
    half_wedge = math_node(axis_frame, "MULTIPLY", math_node(axis_frame, "SUBTRACT", math.pi, wedge), 0.5)
    wedge_sine = math_node(axis_frame, "MAXIMUM", math_node(axis_frame, "SINE", half_wedge), MIN_WEDGE_SINE)

    theta = math_node(axis_frame, "MULTIPLY", group_input.outputs[SOCKET_CONTACT_ANGLE], DEGREES)
    theta_cosine = math_node(axis_frame, "COSINE", theta)
    axis_ratio = math_node(axis_frame, "DIVIDE", theta_cosine, wedge_sine)
    axis_reach = math_node(axis_frame, "MULTIPLY", group_input.outputs[SOCKET_RADIUS], axis_ratio)

    bisector = vector_math(axis_frame, "ADD", normal_a, normal_b)
    bisector_unit = vector_math(axis_frame, "NORMALIZE", bisector.outputs["Vector"])
    axis_offset = vector_math(axis_frame, "SCALE", bisector_unit.outputs["Vector"], axis_reach)
    moved_seam = place(nodes.new("GeometryNodeSetPosition"), axis_frame, 40, 640)
    links.new(seam, moved_seam.inputs["Geometry"])
    links.new(axis_offset.outputs["Vector"], moved_seam.inputs["Offset"])

    profile_circle = place(nodes.new("GeometryNodeCurvePrimitiveCircle"), tube_frame, 40, 380)
    links.new(group_input.outputs[SOCKET_RESOLUTION], profile_circle.inputs["Resolution"])
    links.new(group_input.outputs[SOCKET_RADIUS], profile_circle.inputs["Radius"])
    curve_to_mesh = place(nodes.new("GeometryNodeCurveToMesh"), tube_frame, 340, 200)
    links.new(moved_seam.outputs["Geometry"], curve_to_mesh.inputs["Curve"])
    links.new(profile_circle.outputs[0], curve_to_mesh.inputs["Profile Curve"])

    voxel_size = math_node(
        voxel_frame,
        "MAXIMUM",
        math_node(voxel_frame, "DIVIDE", group_input.outputs[SOCKET_RADIUS], VOXEL_PER_RADIUS),
        MIN_VOXEL_SIZE,
    )

    def sdf_grid(frame, geometry, voxel):
        node = place(nodes.new("GeometryNodeMeshToSDFGrid"), frame)
        links.new(geometry, node.inputs["Mesh"])
        links.new(voxel, node.inputs["Voxel Size"])
        return node

    grid_tube = sdf_grid(voxel_frame, curve_to_mesh.outputs["Mesh"], voxel_size)
    grid_a = sdf_grid(voxel_frame, transform_a.outputs["Geometry"], voxel_size)
    grid_b = sdf_grid(voxel_frame, transform_b.outputs["Geometry"], voxel_size)

    minus_a = place(nodes.new("GeometryNodeSDFGridBoolean"), voxel_frame, 40, -240)
    minus_a.operation = "DIFFERENCE"
    links.new(grid_tube.outputs[0], minus_a.inputs[0])
    links.new(grid_a.outputs[0], minus_a.inputs[1])
    minus_b = place(nodes.new("GeometryNodeSDFGridBoolean"), voxel_frame, 320, -240)
    minus_b.operation = "DIFFERENCE"
    links.new(minus_a.outputs[0], minus_b.inputs[0])
    links.new(grid_b.outputs[0], minus_b.inputs[1])

    grid_to_mesh = place(nodes.new("GeometryNodeGridToMesh"), voxel_frame, 40, -500)
    links.new(minus_b.outputs[0], grid_to_mesh.inputs["Grid"])
    grid_to_mesh.inputs["Threshold"].default_value = 0.0
    grid_to_mesh.inputs["Adaptivity"].default_value = 0.0

    set_material = place(nodes.new("GeometryNodeSetMaterial"), output_frame, 40, 120)
    links.new(grid_to_mesh.outputs["Mesh"], set_material.inputs["Geometry"])
    links.new(group_input.outputs[SOCKET_MATERIAL], set_material.inputs["Material"])

    empty_tube = place(nodes.new("GeometryNodeSwitch"), voxel_frame, 40, -740)
    empty_tube.input_type = "GEOMETRY"
    radius_nonpositive = math_node(
        voxel_frame, "LESS_THAN", group_input.outputs[SOCKET_RADIUS], 1e-9
    )
    links.new(radius_nonpositive, empty_tube.inputs["Switch"])
    links.new(set_material.outputs["Geometry"], empty_tube.inputs["False"])
    links.new(empty_tube.outputs["Output"], group_output.inputs["几何"])

    for node in nodes:
        node.parent = None
    for frame, (x, y) in frames.items():
        frame.location = (x, y)
    for node, (frame, x, y) in layout.items():
        node.parent = frame
        node.location = (x, y)
    return group
