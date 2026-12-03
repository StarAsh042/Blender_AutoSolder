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
SCHEMA_VERSION = 3
DEFAULT_RADIUS = 0.05
DEFAULT_RESOLUTION = 32
DEFAULT_CONTACT_ANGLE = 40.0
MIN_CONTACT_ANGLE = 5.0
MAX_CONTACT_ANGLE = 90.0
ARC_POINTS = 12
INNER_BITE = 1e-3
MIN_WEDGE_SINE = 1e-3
DEGREES = math.pi / 180.0
TWO_PI = 2.0 * math.pi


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
    socket_a = group.interface.new_socket(name="物体 A", in_out="INPUT", socket_type="NodeSocketObject")
    socket_b = group.interface.new_socket(name="物体 B", in_out="INPUT", socket_type="NodeSocketObject")
    radius_socket = group.interface.new_socket(name="半径", in_out="INPUT", socket_type="NodeSocketFloat")
    resolution_socket = group.interface.new_socket(name="截面分段数", in_out="INPUT", socket_type="NodeSocketInt")
    angle_socket = group.interface.new_socket(name="接触角", in_out="INPUT", socket_type="NodeSocketFloat")
    material_socket = group.interface.new_socket(name="材质", in_out="INPUT", socket_type="NodeSocketMaterial")
    geometry_socket = group.interface.new_socket(name="几何", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    socket_a.description = "参与计算的两个闭合网格中的第一个。"
    socket_b.description = "参与计算的两个闭合网格中的第二个。"
    radius_socket.description = "焊锡剖面圆弧的半径。"
    resolution_socket.description = "沿交界线方向的分段数，越大越平滑。"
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
    world_frame = add_frame(nodes, "世界坐标几何", (0.24, 0.40, 0.30), -700, 400, 900, 800)
    junction_frame = add_frame(nodes, "交界线", (0.46, 0.30, 0.18), 260, 400, 900, 900)
    profile_frame = add_frame(nodes, "焊锡截面", (0.46, 0.22, 0.34), 1240, 400, 1240, 1600)
    ring_frame = add_frame(nodes, "焊锡环", (0.52, 0.26, 0.30), 2560, 400, 520, 520)
    output_frame = add_frame(nodes, "输出", (0.28, 0.28, 0.28), 3160, 400, 220, 200)
    frames = {
        input_frame: (-1020, 400),
        world_frame: (-700, 400),
        junction_frame: (260, 400),
        profile_frame: (1240, 400),
        ring_frame: (2560, 400),
        output_frame: (3160, 400),
    }

    layout = {}
    counters = {}

    def place(node, frame, x=None, y=None):
        if x is None:
            index = counters.get(frame, 0)
            counters[frame] = index + 1
            x = (index % 5) * 220
            y = -(index // 5) * 200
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

    def combine_xyz(frame, x, y, z=0.0):
        node = place(nodes.new("ShaderNodeCombineXYZ"), frame)
        for index, operand in enumerate((x, y, z)):
            if isinstance(operand, (int, float)):
                node.inputs[index].default_value = float(operand)
            else:
                links.new(operand, node.inputs[index])
        return node.outputs[0]

    def vector_math(frame, operation, operand_a, operand_b=None):
        node = place(nodes.new("ShaderNodeVectorMath"), frame)
        node.operation = operation
        for index, operand in enumerate((operand_a, operand_b)):
            if operand is None:
                continue
            links.new(operand, node.inputs[index])
        return node

    def switch_vector(frame, condition, if_true, if_false):
        node = place(nodes.new("GeometryNodeSwitch"), frame)
        node.input_type = "VECTOR"
        links.new(condition, node.inputs["Switch"])
        links.new(if_true, node.inputs["True"])
        links.new(if_false, node.inputs["False"])
        return node.outputs[0]

    group_input = place(nodes.new("NodeGroupInput"), input_frame, 40, 260)
    group_output = place(nodes.new("NodeGroupOutput"), output_frame, 40, 40)
    normal_field = place(nodes.new("GeometryNodeInputNormal"), world_frame, 40, 620).outputs["Normal"]
    position_field = place(nodes.new("GeometryNodeInputPosition"), junction_frame, 40, 760).outputs["Position"]

    info_a = place(nodes.new("GeometryNodeObjectInfo"), world_frame, 40, 460)
    info_b = place(nodes.new("GeometryNodeObjectInfo"), world_frame, 40, 180)
    info_a.inputs["As Instance"].default_value = False
    info_b.inputs["As Instance"].default_value = False
    transform_a = place(nodes.new("GeometryNodeTransform"), world_frame, 340, 460)
    transform_b = place(nodes.new("GeometryNodeTransform"), world_frame, 340, 180)
    boolean = place(nodes.new("GeometryNodeMeshBoolean"), world_frame, 620, 320)
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    separate = place(nodes.new("GeometryNodeSeparateGeometry"), world_frame, 40, -80)
    separate.domain = "EDGE"

    links.new(group_input.outputs[SOCKET_OBJECT_A], info_a.inputs["Object"])
    links.new(group_input.outputs[SOCKET_OBJECT_B], info_b.inputs["Object"])
    links.new(info_a.outputs["Geometry"], transform_a.inputs["Geometry"])
    links.new(info_b.outputs["Geometry"], transform_b.inputs["Geometry"])
    links.new(info_a.outputs["Location"], transform_a.inputs["Translation"])
    links.new(info_b.outputs["Location"], transform_b.inputs["Translation"])
    links.new(info_a.outputs["Rotation"], transform_a.inputs["Rotation"])
    links.new(info_b.outputs["Rotation"], transform_b.inputs["Rotation"])
    links.new(info_a.outputs["Scale"], transform_a.inputs["Scale"])
    links.new(info_b.outputs["Scale"], transform_b.inputs["Scale"])
    links.new(transform_a.outputs["Geometry"], boolean.inputs[1])
    links.new(transform_b.outputs["Geometry"], boolean.inputs[1])
    links.new(boolean.outputs["Mesh"], separate.inputs["Geometry"])
    links.new(boolean.outputs["Intersecting Edges"], separate.inputs["Selection"])

    def surface_normal(frame, geometry, sample_position):
        node = place(nodes.new("GeometryNodeSampleNearestSurface"), frame)
        node.data_type = "FLOAT_VECTOR"
        links.new(geometry, node.inputs["Mesh"])
        links.new(normal_field, node.inputs["Value"])
        links.new(sample_position, node.inputs["Sample Position"])
        return node.outputs["Value"]

    mesh_to_curve = place(nodes.new("GeometryNodeMeshToCurve"), junction_frame, 40, 560)
    resample = place(nodes.new("GeometryNodeResampleCurve"), junction_frame, 340, 560)
    links.new(separate.outputs["Selection"], mesh_to_curve.inputs["Mesh"])
    links.new(mesh_to_curve.outputs["Curve"], resample.inputs["Curve"])
    links.new(group_input.outputs[SOCKET_RESOLUTION], resample.inputs["Count"])
    seam = mesh_to_curve.outputs["Curve"]
    seam_resampled = resample.outputs["Curve"]

    sample_curve = place(nodes.new("GeometryNodeSampleCurve"), junction_frame, 640, 560)
    sample_curve.mode = "FACTOR"
    sample_curve.inputs["Factor"].default_value = 0.5
    links.new(seam, sample_curve.inputs["Curves"])
    seam_midpoint = sample_curve.outputs["Position"]
    seam_tangent = sample_curve.outputs["Tangent"]

    normal_a = surface_normal(junction_frame, transform_a.outputs["Geometry"], seam_midpoint)
    normal_b = surface_normal(junction_frame, transform_b.outputs["Geometry"], seam_midpoint)

    normal_dot = vector_math(junction_frame, "DOT_PRODUCT", normal_a, normal_b).outputs["Value"]
    normal_dot_clamped = math_node(
        junction_frame,
        "MINIMUM",
        math_node(junction_frame, "MAXIMUM", normal_dot, -1.0),
        1.0,
    )
    wedge_angle = math_node(junction_frame, "ARCCOSINE", normal_dot_clamped)
    half_angle = math_node(
        junction_frame,
        "MULTIPLY",
        math_node(junction_frame, "SUBTRACT", math.pi, wedge_angle),
        0.5,
    )

    tangent_cross = vector_math(junction_frame, "CROSS_PRODUCT", seam_tangent, normal_a)
    tangent_cross_normal = vector_math(junction_frame, "NORMALIZE", tangent_cross.outputs["Vector"])
    toward_b_raw = vector_math(
        junction_frame,
        "SUBTRACT",
        normal_b,
        vector_math(
            junction_frame,
            "MULTIPLY",
            normal_a,
            combine_xyz(junction_frame, normal_dot, normal_dot, normal_dot),
        ).outputs["Vector"],
    )
    toward_b = vector_math(junction_frame, "NORMALIZE", toward_b_raw.outputs["Vector"])
    profile_facing = vector_math(
        junction_frame,
        "DOT_PRODUCT",
        tangent_cross_normal.outputs["Vector"],
        toward_b.outputs["Vector"],
    ).outputs["Value"]
    facing_positive = math_node(junction_frame, "GREATER_THAN", profile_facing, 0.0)
    profile_flip = math_node(
        junction_frame,
        "ADD",
        math_node(junction_frame, "MULTIPLY", facing_positive, 2.0),
        -1.0,
    )

    radius = group_input.outputs[SOCKET_RADIUS]
    contact_angle = math_node(profile_frame, "MULTIPLY", group_input.outputs[SOCKET_CONTACT_ANGLE], DEGREES)
    angle_limit = math_node(profile_frame, "SUBTRACT", 89.0 * DEGREES, half_angle)
    contact_angle = math_node(
        profile_frame,
        "MAXIMUM",
        math_node(profile_frame, "MINIMUM", contact_angle, angle_limit),
        1.0 * DEGREES,
    )
    wedge_sine = math_node(profile_frame, "SINE", half_angle)
    near_apex_sine = math_node(profile_frame, "MAXIMUM", wedge_sine, MIN_WEDGE_SINE)
    arc_center_distance = math_node(
        profile_frame,
        "DIVIDE",
        math_node(profile_frame, "MULTIPLY", radius, math_node(profile_frame, "COSINE", contact_angle)),
        near_apex_sine,
    )
    wall_reach = math_node(
        profile_frame,
        "DIVIDE",
        math_node(
            profile_frame,
            "MULTIPLY",
            radius,
            math_node(profile_frame, "COSINE", math_node(profile_frame, "ADD", contact_angle, half_angle)),
        ),
        near_apex_sine,
    )
    arc_center_u = math_node(profile_frame, "MULTIPLY", arc_center_distance, wedge_sine)
    arc_center_v = math_node(profile_frame, "MULTIPLY", arc_center_distance, math_node(profile_frame, "COSINE", half_angle))
    arc_start = math_node(profile_frame, "ADD", math.pi, contact_angle)
    arc_end = math_node(
        profile_frame,
        "SUBTRACT",
        math_node(profile_frame, "SUBTRACT", TWO_PI, math_node(profile_frame, "MULTIPLY", 2.0, half_angle)),
        contact_angle,
    )
    double_angle = math_node(profile_frame, "MULTIPLY", 2.0, half_angle)
    double_sine = math_node(profile_frame, "SINE", double_angle)
    double_cosine = math_node(profile_frame, "COSINE", double_angle)
    bite = math_node(profile_frame, "MULTIPLY", radius, INNER_BITE)

    mesh_line = place(nodes.new("GeometryNodeMeshLine"), profile_frame, 40, 900)
    mesh_line.inputs["Count"].default_value = ARC_POINTS + 3
    mesh_line.inputs["Offset"].default_value = (1.0, 0.0, 0.0)
    point_index = place(nodes.new("GeometryNodeInputIndex"), profile_frame, 40, 1120).outputs[0]
    arc_parameter = math_node(profile_frame, "DIVIDE", math_node(profile_frame, "SUBTRACT", point_index, 2.0), float(ARC_POINTS - 1))
    arc_parameter = math_node(profile_frame, "MINIMUM", math_node(profile_frame, "MAXIMUM", arc_parameter, 0.0), 1.0)
    arc_angle = math_node(
        profile_frame,
        "ADD",
        arc_end,
        math_node(profile_frame, "MULTIPLY", math_node(profile_frame, "SUBTRACT", arc_start, arc_end), arc_parameter),
    )
    arc_u = math_node(profile_frame, "ADD", arc_center_u, math_node(profile_frame, "MULTIPLY", radius, math_node(profile_frame, "COSINE", arc_angle)))
    arc_v = math_node(profile_frame, "ADD", arc_center_v, math_node(profile_frame, "MULTIPLY", radius, math_node(profile_frame, "SINE", arc_angle)))

    arc_point = combine_xyz(profile_frame, arc_u, arc_v)
    contact_b = combine_xyz(
        profile_frame,
        math_node(profile_frame, "ADD", math_node(profile_frame, "MULTIPLY", wall_reach, double_sine), math_node(profile_frame, "MULTIPLY", bite, double_cosine)),
        math_node(profile_frame, "SUBTRACT", math_node(profile_frame, "MULTIPLY", wall_reach, double_cosine), math_node(profile_frame, "MULTIPLY", bite, double_sine)),
    )
    contact_a = combine_xyz(profile_frame, math_node(profile_frame, "MULTIPLY", bite, -1.0), wall_reach)
    apex = combine_xyz(
        profile_frame,
        math_node(profile_frame, "MULTIPLY", math_node(profile_frame, "MULTIPLY", bite, -1.0), wedge_sine),
        math_node(profile_frame, "MULTIPLY", math_node(profile_frame, "MULTIPLY", bite, -1.0), math_node(profile_frame, "COSINE", half_angle)),
    )

    profile_point = switch_vector(profile_frame, math_node(profile_frame, "LESS_THAN", point_index, float(ARC_POINTS) + 1.5), arc_point, contact_a)
    profile_point = switch_vector(profile_frame, math_node(profile_frame, "LESS_THAN", point_index, 1.5), contact_b, profile_point)
    profile_point = switch_vector(profile_frame, math_node(profile_frame, "LESS_THAN", point_index, 0.5), apex, profile_point)
    profile_mirror = vector_math(
        profile_frame,
        "MULTIPLY",
        profile_point,
        combine_xyz(profile_frame, 1.0, profile_flip, 1.0),
    ).outputs["Vector"]

    curve_normal = place(nodes.new("GeometryNodeSetCurveNormal"), ring_frame, 40, 320)
    curve_normal.inputs["Mode"].default_value = "Free"
    links.new(seam_resampled, curve_normal.inputs["Curve"])
    links.new(surface_normal(ring_frame, transform_a.outputs["Geometry"], position_field), curve_normal.inputs["Normal"])

    set_position = place(nodes.new("GeometryNodeSetPosition"), profile_frame, 40, 1360)
    links.new(mesh_line.outputs["Mesh"], set_position.inputs["Geometry"])
    links.new(profile_mirror, set_position.inputs["Position"])
    profile_to_curve = place(nodes.new("GeometryNodeMeshToCurve"), profile_frame, 340, 1360)
    links.new(set_position.outputs["Geometry"], profile_to_curve.inputs["Mesh"])
    cyclic = place(nodes.new("GeometryNodeSetSplineCyclic"), profile_frame, 620, 1360)
    cyclic.inputs["Cyclic"].default_value = True
    links.new(profile_to_curve.outputs["Curve"], cyclic.inputs["Curve"])

    curve_to_mesh = place(nodes.new("GeometryNodeCurveToMesh"), ring_frame, 40, 120)
    curve_to_mesh.inputs["Fill Caps"].default_value = True
    links.new(curve_normal.outputs["Curve"], curve_to_mesh.inputs["Curve"])
    links.new(cyclic.outputs["Curve"], curve_to_mesh.inputs["Profile Curve"])

    set_material = place(nodes.new("GeometryNodeSetMaterial"), output_frame, 40, 120)
    links.new(curve_to_mesh.outputs["Mesh"], set_material.inputs["Geometry"])
    links.new(group_input.outputs[SOCKET_MATERIAL], set_material.inputs["Material"])
    links.new(set_material.outputs["Geometry"], group_output.inputs["几何"])

    for node in nodes:
        node.parent = None
    for frame, (x, y) in frames.items():
        frame.location = (x, y)
    for node, (frame, x, y) in layout.items():
        node.parent = frame
        node.location = (x, y)
    return group
