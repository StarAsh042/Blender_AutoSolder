import bmesh
import bpy
from mathutils.bvhtree import BVHTree

GROUP_NAME = "Blender_AutoSolder"
DEFAULT_RADIUS = 0.05
DEFAULT_RESOLUTION = 32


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
    if group is not None:
        return group

    group = bpy.data.node_groups.new(GROUP_NAME, "GeometryNodeTree")
    group.interface.new_socket(name="Object A", in_out="INPUT", socket_type="NodeSocketObject")
    group.interface.new_socket(name="Object B", in_out="INPUT", socket_type="NodeSocketObject")
    radius_socket = group.interface.new_socket(name="Radius", in_out="INPUT", socket_type="NodeSocketFloat")
    resolution_socket = group.interface.new_socket(name="Resolution", in_out="INPUT", socket_type="NodeSocketInt")
    group.interface.new_socket(name="Material", in_out="INPUT", socket_type="NodeSocketMaterial")
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    radius_socket.min_value = 0.0
    resolution_socket.min_value = 0
    radius_socket.default_value = DEFAULT_RADIUS
    resolution_socket.default_value = DEFAULT_RESOLUTION

    nodes = group.nodes
    links = group.links
    input_frame = add_frame(nodes, "Inputs", (0.20, 0.32, 0.48), -1000, 500, 240, 360)
    world_frame = add_frame(nodes, "World Space Geometry", (0.24, 0.40, 0.30), -680, 500, 900, 760)
    junction_frame = add_frame(nodes, "Junction Curve", (0.46, 0.30, 0.18), 280, 500, 660, 620)
    solder_frame = add_frame(nodes, "Solder Ring", (0.46, 0.22, 0.34), 1020, 500, 620, 500)
    output_frame = add_frame(nodes, "Output", (0.28, 0.28, 0.28), 1720, 500, 220, 200)

    group_input = nodes.new("NodeGroupInput")
    group_output = nodes.new("NodeGroupOutput")
    info_a = nodes.new("GeometryNodeObjectInfo")
    info_b = nodes.new("GeometryNodeObjectInfo")
    info_a.inputs["As Instance"].default_value = False
    info_b.inputs["As Instance"].default_value = False
    transform_a = nodes.new("GeometryNodeTransform")
    transform_b = nodes.new("GeometryNodeTransform")
    boolean = nodes.new("GeometryNodeMeshBoolean")
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    separate = nodes.new("GeometryNodeSeparateGeometry")
    separate.domain = "EDGE"
    mesh_to_curve = nodes.new("GeometryNodeMeshToCurve")
    circle = nodes.new("GeometryNodeCurvePrimitiveCircle")
    curve_to_mesh = nodes.new("GeometryNodeCurveToMesh")
    curve_to_mesh.inputs["Fill Caps"].default_value = True
    set_material = nodes.new("GeometryNodeSetMaterial")

    links.new(group_input.outputs["Object A"], info_a.inputs["Object"])
    links.new(group_input.outputs["Object B"], info_b.inputs["Object"])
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
    links.new(separate.outputs["Selection"], mesh_to_curve.inputs["Mesh"])
    links.new(mesh_to_curve.outputs["Curve"], curve_to_mesh.inputs["Curve"])
    links.new(group_input.outputs["Radius"], circle.inputs["Radius"])
    links.new(group_input.outputs["Resolution"], circle.inputs["Resolution"])
    links.new(circle.outputs["Curve"], curve_to_mesh.inputs["Profile Curve"])
    links.new(curve_to_mesh.outputs["Mesh"], set_material.inputs["Geometry"])
    links.new(group_input.outputs["Material"], set_material.inputs["Material"])
    links.new(set_material.outputs["Geometry"], group_output.inputs["Geometry"])

    frames = {
        input_frame: (-960, 120),
        world_frame: (-560, 40),
        junction_frame: (340, 0),
        solder_frame: (1080, 0),
        output_frame: (1720, 120),
    }
    nodes_layout = {
        group_input: (40, 220),
        group_output: (40, 20),
        info_a: (40, 340),
        info_b: (40, 60),
        transform_a: (320, 340),
        transform_b: (320, 60),
        boolean: (600, 200),
        separate: (20, 260),
        mesh_to_curve: (300, 260),
        circle: (20, 20),
        curve_to_mesh: (20, 300),
        set_material: (360, 300),
    }
    parents = {
        group_input: input_frame,
        group_output: output_frame,
        info_a: world_frame,
        info_b: world_frame,
        transform_a: world_frame,
        transform_b: world_frame,
        boolean: world_frame,
        separate: junction_frame,
        mesh_to_curve: junction_frame,
        circle: junction_frame,
        curve_to_mesh: solder_frame,
        set_material: solder_frame,
    }
    for node in nodes:
        node.parent = None
    for frame, (x, y) in frames.items():
        frame.location = (x, y)
    for node, frame in parents.items():
        node.parent = frame
    for node, (x, y) in nodes_layout.items():
        node.location = (x, y)
    return group
