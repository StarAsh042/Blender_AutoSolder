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
SCHEMA_VERSION = 4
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
        # Vector Math has Vector inputs at 0/1/2 and Scale at 3.
        index = 3 if operation == "SCALE" else 1
        links.new(operand_a, node.inputs[0])
        if operand_b is not None:
            links.new(operand_b, node.inputs[index])
        return node

    def switch_vector(frame, condition, if_true, if_false):
        node = place(nodes.new("GeometryNodeSwitch"), frame)
        node.input_type = "VECTOR"
        links.new(condition, node.inputs["Switch"])
        links.new(if_true, node.inputs["True"])
        links.new(if_false, node.inputs["False"])
        return node.outputs[0]

    def store_attr(frame, geometry, name, value, data_type="FLOAT"):
        node = place(nodes.new("GeometryNodeStoreNamedAttribute"), frame)
        node.data_type = data_type
        node.domain = "POINT"
        node.inputs["Name"].default_value = name
        links.new(geometry, node.inputs["Geometry"])
        links.new(value, node.inputs["Value"])
        return node.outputs["Geometry"]

    def named_attr(frame, name, data_type="FLOAT"):
        node = place(nodes.new("GeometryNodeInputNamedAttribute"), frame)
        node.data_type = data_type
        node.inputs["Name"].default_value = name
        return node.outputs["Attribute"]

    def sample_seam(frame, geometry, name, data_type, index):
        node = place(nodes.new("GeometryNodeSampleIndex"), frame)
        node.data_type = data_type
        node.domain = "POINT"
        node.clamp = False
        links.new(geometry, node.inputs["Geometry"])
        links.new(index, node.inputs["Index"])
        links.new(named_attr(frame, name, data_type), node.inputs["Value"])
        return node.outputs["Value"]

    def switch_float(frame, condition, if_true, if_false):
        node = place(nodes.new("GeometryNodeSwitch"), frame)
        node.input_type = "FLOAT"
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
    seam = resample.outputs["Curve"]

    # Per-seam-point fields: sample normals and compute the wedge geometry at
    # each junction point instead of one factor=0.5 sample for the whole seam.
    tangent_field = place(nodes.new("GeometryNodeInputTangent"), junction_frame, 40, 920).outputs["Tangent"]
    pattern_position = position_field
    normal_a = surface_normal(junction_frame, transform_a.outputs["Geometry"], pattern_position)
    normal_b = surface_normal(junction_frame, transform_b.outputs["Geometry"], pattern_position)

    dot_raw = vector_math(junction_frame, "DOT_PRODUCT", normal_a, normal_b).outputs["Value"]
    dot_clamped = math_node(junction_frame, "MINIMUM", math_node(junction_frame, "MAXIMUM", dot_raw, -1.0), 1.0)
    wedge = math_node(junction_frame, "ARCCOSINE", dot_clamped)
    half_angle = math_node(junction_frame, "MULTIPLY", math_node(junction_frame, "SUBTRACT", math.pi, wedge), 0.5)

    tangent_cross = vector_math(junction_frame, "CROSS_PRODUCT", tangent_field, normal_a)
    tangent_cross_n = vector_math(junction_frame, "NORMALIZE", tangent_cross.outputs["Vector"])
    toward_b_raw = vector_math(
        junction_frame,
        "SUBTRACT",
        normal_b,
        vector_math(junction_frame, "SCALE", normal_a, dot_clamped).outputs["Vector"],
    )
    toward_b = vector_math(junction_frame, "NORMALIZE", toward_b_raw.outputs["Vector"])
    facing = vector_math(junction_frame, "DOT_PRODUCT", tangent_cross_n.outputs["Vector"], toward_b.outputs["Vector"]).outputs["Value"]
    facing_bool = math_node(junction_frame, "GREATER_THAN", facing, 0.0)
    profile_flip = math_node(junction_frame, "ADD", math_node(junction_frame, "MULTIPLY", facing_bool, 2.0), -1.0)

    radius = group_input.outputs[SOCKET_RADIUS]
    contact_angle = math_node(junction_frame, "MULTIPLY", group_input.outputs[SOCKET_CONTACT_ANGLE], DEGREES)
    angle_limit = math_node(junction_frame, "SUBTRACT", 89.0 * DEGREES, half_angle)
    theta = math_node(
        junction_frame,
        "MAXIMUM",
        math_node(junction_frame, "MINIMUM", contact_angle, angle_limit),
        1.0 * DEGREES,
    )
    sine_half = math_node(junction_frame, "SINE", half_angle)
    sine_safe = math_node(junction_frame, "MAXIMUM", sine_half, MIN_WEDGE_SINE)
    center_distance = math_node(
        junction_frame,
        "DIVIDE",
        math_node(junction_frame, "MULTIPLY", radius, math_node(junction_frame, "COSINE", theta)),
        sine_safe,
    )
    wall_reach = math_node(
        junction_frame,
        "DIVIDE",
        math_node(junction_frame, "MULTIPLY", radius, math_node(junction_frame, "COSINE", math_node(junction_frame, "ADD", theta, half_angle))),
        sine_safe,
    )
    bite = math_node(junction_frame, "MULTIPLY", radius, INNER_BITE)

    # Store the per-point wedge frame on the seam curve.
    seam_attrs = seam
    for name, value, dtype in (
        ("sp", pattern_position, "FLOAT_VECTOR"),
        ("snA", normal_a, "FLOAT_VECTOR"),
        ("sU", tangent_cross_n.outputs["Vector"], "FLOAT_VECTOR"),
        ("sflip", profile_flip, "FLOAT"),
        ("salpha", half_angle, "FLOAT"),
        ("sdist", center_distance, "FLOAT"),
        ("sreach", wall_reach, "FLOAT"),
    ):
        seam_attrs = store_attr(junction_frame, seam_attrs, name, value, dtype)

    # Profile ring with 15 points; store j so the mesh-domain math can select
    # the apex, the two contact points, or an arc point.
    mesh_line = place(nodes.new("GeometryNodeMeshLine"), profile_frame, 40, 900)
    mesh_line.inputs["Count"].default_value = ARC_POINTS + 3
    mesh_line.inputs["Offset"].default_value = (1.0, 0.0, 0.0)
    point_index = place(nodes.new("GeometryNodeInputIndex"), profile_frame, 40, 1120).outputs[0]
    j_profile = store_attr(profile_frame, mesh_line.outputs["Mesh"], "j", point_index)
    profile_to_curve = place(nodes.new("GeometryNodeMeshToCurve"), profile_frame, 340, 900)
    links.new(j_profile, profile_to_curve.inputs["Mesh"])
    cyclic = place(nodes.new("GeometryNodeSetSplineCyclic"), profile_frame, 620, 900)
    cyclic.inputs["Cyclic"].default_value = True
    links.new(profile_to_curve.outputs["Curve"], cyclic.inputs["Curve"])

    curve_to_mesh = place(nodes.new("GeometryNodeCurveToMesh"), ring_frame, 40, 120)
    curve_to_mesh.inputs["Fill Caps"].default_value = True
    links.new(seam_attrs, curve_to_mesh.inputs["Curve"])
    links.new(cyclic.outputs["Curve"], curve_to_mesh.inputs["Profile Curve"])

    # Mesh-domain: recover loop and j, then sample the seam frame by loop.
    mesh_index = place(nodes.new("GeometryNodeInputIndex"), profile_frame, 40, 1400).outputs["Index"]
    loop_index = math_node(profile_frame, "FLOOR", math_node(profile_frame, "DIVIDE", mesh_index, float(ARC_POINTS + 3)))
    j = math_node(profile_frame, "SUBTRACT", mesh_index, math_node(profile_frame, "MULTIPLY", loop_index, float(ARC_POINTS + 3)))

    sp = sample_seam(profile_frame, seam_attrs, "sp", "FLOAT_VECTOR", loop_index)
    snA = sample_seam(profile_frame, seam_attrs, "snA", "FLOAT_VECTOR", loop_index)
    sU = sample_seam(profile_frame, seam_attrs, "sU", "FLOAT_VECTOR", loop_index)
    sflip = sample_seam(profile_frame, seam_attrs, "sflip", "FLOAT", loop_index)
    salpha = sample_seam(profile_frame, seam_attrs, "salpha", "FLOAT", loop_index)
    sdist = sample_seam(profile_frame, seam_attrs, "sdist", "FLOAT", loop_index)
    sreach = sample_seam(profile_frame, seam_attrs, "sreach", "FLOAT", loop_index)

    theta_m = math_node(
        profile_frame,
        "MAXIMUM",
        math_node(profile_frame, "MINIMUM", contact_angle, math_node(profile_frame, "SUBTRACT", 89.0 * DEGREES, salpha)),
        1.0 * DEGREES,
    )
    arc_start = math_node(profile_frame, "ADD", math.pi, theta_m)
    arc_end = math_node(
        profile_frame,
        "SUBTRACT",
        math_node(profile_frame, "SUBTRACT", TWO_PI, math_node(profile_frame, "MULTIPLY", 2.0, salpha)),
        theta_m,
    )
    aparam = math_node(
        profile_frame,
        "MINIMUM",
        math_node(profile_frame, "MAXIMUM", math_node(profile_frame, "DIVIDE", math_node(profile_frame, "SUBTRACT", j, 3.0), float(ARC_POINTS - 1)), 0.0),
        1.0,
    )
    aangle = math_node(profile_frame, "ADD", arc_end, math_node(profile_frame, "MULTIPLY", math_node(profile_frame, "SUBTRACT", arc_start, arc_end), aparam))
    arc_u = math_node(profile_frame, "ADD", math_node(profile_frame, "MULTIPLY", sdist, math_node(profile_frame, "SINE", salpha)), math_node(profile_frame, "MULTIPLY", radius, math_node(profile_frame, "COSINE", aangle)))
    arc_v = math_node(profile_frame, "ADD", math_node(profile_frame, "MULTIPLY", sdist, math_node(profile_frame, "COSINE", salpha)), math_node(profile_frame, "MULTIPLY", radius, math_node(profile_frame, "SINE", aangle)))

    double_alpha = math_node(profile_frame, "MULTIPLY", 2.0, salpha)
    double_sine = math_node(profile_frame, "SINE", double_alpha)
    double_cosine = math_node(profile_frame, "COSINE", double_alpha)
    contact_b_u = math_node(profile_frame, "ADD", math_node(profile_frame, "MULTIPLY", sreach, double_sine), math_node(profile_frame, "MULTIPLY", bite, double_cosine))
    contact_b_v = math_node(profile_frame, "SUBTRACT", math_node(profile_frame, "MULTIPLY", sreach, double_cosine), math_node(profile_frame, "MULTIPLY", bite, double_sine))
    contact_a_u = math_node(profile_frame, "MULTIPLY", bite, -1.0)
    contact_a_v = sreach
    apex_u = math_node(profile_frame, "MULTIPLY", math_node(profile_frame, "MULTIPLY", bite, -1.0), math_node(profile_frame, "SINE", salpha))
    apex_v = math_node(profile_frame, "MULTIPLY", math_node(profile_frame, "MULTIPLY", bite, -1.0), math_node(profile_frame, "COSINE", salpha))

    u = switch_float(profile_frame, math_node(profile_frame, "LESS_THAN", j, 1.5), contact_b_u, switch_float(profile_frame, math_node(profile_frame, "LESS_THAN", j, 2.5), contact_a_u, arc_u))
    v = switch_float(profile_frame, math_node(profile_frame, "LESS_THAN", j, 1.5), contact_b_v, switch_float(profile_frame, math_node(profile_frame, "LESS_THAN", j, 2.5), contact_a_v, arc_v))
    u = switch_float(profile_frame, math_node(profile_frame, "LESS_THAN", j, 0.5), apex_u, u)
    v = switch_float(profile_frame, math_node(profile_frame, "LESS_THAN", j, 0.5), apex_v, v)

    final_position = vector_math(
        profile_frame,
        "ADD",
        sp,
        vector_math(
            profile_frame,
            "ADD",
            vector_math(profile_frame, "SCALE", sU, math_node(profile_frame, "MULTIPLY", u, sflip)).outputs["Vector"],
            vector_math(profile_frame, "SCALE", snA, v).outputs["Vector"],
        ).outputs["Vector"],
    ).outputs["Vector"]

    set_position = place(nodes.new("GeometryNodeSetPosition"), profile_frame, 40, 1700)
    links.new(curve_to_mesh.outputs["Mesh"], set_position.inputs["Geometry"])
    links.new(final_position, set_position.inputs["Position"])

    set_material = place(nodes.new("GeometryNodeSetMaterial"), output_frame, 40, 120)
    links.new(set_position.outputs["Geometry"], set_material.inputs["Geometry"])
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
