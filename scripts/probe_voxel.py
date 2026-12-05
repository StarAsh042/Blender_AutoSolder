"""Bakeoff probe: which profile path can realize the contact angle?

P1  analytic profile (shipped geometry.py) + voxel trim
P2  circular tube, axis pushed off the junction line by r*cos(theta)/sin(alpha)
P3  circular tube, axis on the junction line (control)

Run: blender --background --factory-startup --python scripts/probe_voxel.py
"""
import math
import os
import sys
import time
import traceback

import bmesh
import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addons"))

import Blender_AutoSolder.geometry as G  # noqa: E402

DEG = math.pi / 180.0
JUNCTION_RADIUS = math.sqrt(0.75)
RESAMPLE = 64
PROFILE_RES = 24
VOXEL_PER_RADIUS = 4.0


def log(*parts):
    print("PROBE", *parts)


def make_scene(loc=(1.5, 0.0, 0.0), rot=(0.0, 0.0, 0.0)):
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    s = 1.0
    verts = [(x, y, z) for x in (-s, s) for y in (-s, s) for z in (-s, s)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh = bpy.data.meshes.new("A")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    a = bpy.data.objects.new("A", mesh)
    bpy.context.scene.collection.objects.link(a)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh_b = bpy.data.meshes.new("B")
    bm.to_mesh(mesh_b)
    bm.free()
    b = bpy.data.objects.new("B", mesh_b)
    b.location = loc
    b.rotation_euler = rot
    bpy.context.scene.collection.objects.link(b)
    bpy.context.view_layer.update()
    return a, b


def world_geometry(nodes, links, obj):
    info = nodes.new("GeometryNodeObjectInfo")
    if obj is not None:
        info.inputs["Object"].default_value = obj
    info.inputs["As Instance"].default_value = False
    transform = nodes.new("GeometryNodeTransform")
    links.new(info.outputs["Geometry"], transform.inputs["Geometry"])
    links.new(info.outputs["Location"], transform.inputs["Translation"])
    links.new(info.outputs["Rotation"], transform.inputs["Rotation"])
    links.new(info.outputs["Scale"], transform.inputs["Scale"])
    transform["probe_object_socket"] = 0
    return info, transform


def socket_id(group, name):
    for item in group.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == name:
            return item.identifier
    raise RuntimeError(name)


def trim_tail(nodes, links, group_in, geometry, info_a, info_b):
    def grid(source):
        node = nodes.new("GeometryNodeMeshToSDFGrid")
        links.new(source, node.inputs["Mesh"])
        links.new(group_in.outputs["Voxel"], node.inputs["Voxel Size"])
        return node

    grid_self = grid(geometry)
    grid_a = grid(info_a)
    grid_b = grid(info_b)
    minus_a = nodes.new("GeometryNodeSDFGridBoolean")
    minus_a.operation = "DIFFERENCE"
    links.new(grid_self.outputs[0], minus_a.inputs[0])
    links.new(grid_a.outputs[0], minus_a.inputs[1])
    minus_b = nodes.new("GeometryNodeSDFGridBoolean")
    minus_b.operation = "DIFFERENCE"
    links.new(minus_a.outputs[0], minus_b.inputs[0])
    links.new(grid_b.outputs[0], minus_b.inputs[1])
    to_mesh = nodes.new("GeometryNodeGridToMesh")
    links.new(minus_b.outputs[0], to_mesh.inputs["Grid"])
    to_mesh.inputs["Threshold"].default_value = 0.0
    to_mesh.inputs["Adaptivity"].default_value = 0.0
    return to_mesh.outputs["Mesh"]


def build_trim_group():
    group = bpy.data.node_groups.get("probe_voxel_trim")
    if group is not None:
        bpy.data.node_groups.remove(group)
    group = bpy.data.node_groups.new("probe_voxel_trim", "GeometryNodeTree")
    group.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket(name="A", in_out="INPUT", socket_type="NodeSocketObject")
    group.interface.new_socket(name="B", in_out="INPUT", socket_type="NodeSocketObject")
    voxel = group.interface.new_socket(name="Voxel", in_out="INPUT", socket_type="NodeSocketFloat")
    voxel.min_value = 1e-4
    voxel.default_value = 0.0125
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes = group.nodes
    links = group.links
    group_in = nodes.new("NodeGroupInput")
    group_out = nodes.new("NodeGroupOutput")
    info_a, world_a = world_geometry(nodes, links, None)
    info_b, world_b = world_geometry(nodes, links, None)
    links.new(group_in.outputs["A"], info_a.inputs["Object"])
    links.new(group_in.outputs["B"], info_b.inputs["Object"])
    trimmed = trim_tail(nodes, links, group_in, group_in.outputs["Geometry"],
                        world_a.outputs["Geometry"], world_b.outputs["Geometry"])
    links.new(trimmed, group_out.inputs["Geometry"])
    return group


def build_tube_group(move_axis):
    name = "probe_tube_offset" if move_axis else "probe_tube_axis"
    group = bpy.data.node_groups.get(name)
    if group is not None:
        bpy.data.node_groups.remove(group)
    group = bpy.data.node_groups.new(name, "GeometryNodeTree")
    group.interface.new_socket(name="A", in_out="INPUT", socket_type="NodeSocketObject")
    group.interface.new_socket(name="B", in_out="INPUT", socket_type="NodeSocketObject")
    radius = group.interface.new_socket(name="Radius", in_out="INPUT", socket_type="NodeSocketFloat")
    radius.min_value = 0.0
    radius.default_value = 0.05
    theta = group.interface.new_socket(name="Theta", in_out="INPUT", socket_type="NodeSocketFloat")
    theta.default_value = 40.0
    voxel = group.interface.new_socket(name="Voxel", in_out="INPUT", socket_type="NodeSocketFloat")
    voxel.min_value = 1e-4
    voxel.default_value = 0.0125
    group.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes = group.nodes
    links = group.links
    group_in = nodes.new("NodeGroupInput")
    group_out = nodes.new("NodeGroupOutput")
    info_a, world_a = world_geometry(nodes, links, None)
    info_b, world_b = world_geometry(nodes, links, None)
    links.new(group_in.outputs["A"], info_a.inputs["Object"])
    links.new(group_in.outputs["B"], info_b.inputs["Object"])
    boolean = nodes.new("GeometryNodeMeshBoolean")
    boolean.operation = "INTERSECT"
    boolean.solver = "EXACT"
    links.new(world_a.outputs["Geometry"], boolean.inputs[1])
    links.new(world_b.outputs["Geometry"], boolean.inputs[1])
    separate = nodes.new("GeometryNodeSeparateGeometry")
    separate.domain = "EDGE"
    links.new(boolean.outputs["Mesh"], separate.inputs["Geometry"])
    links.new(boolean.outputs["Intersecting Edges"], separate.inputs["Selection"])
    to_curve = nodes.new("GeometryNodeMeshToCurve")
    links.new(separate.outputs["Selection"], to_curve.inputs["Mesh"])
    resample = nodes.new("GeometryNodeResampleCurve")
    links.new(to_curve.outputs["Curve"], resample.inputs["Curve"])
    resample.inputs["Count"].default_value = RESAMPLE
    seam = resample.outputs["Curve"]
    if move_axis:
        position = nodes.new("GeometryNodeInputPosition").outputs[0]
        normal = nodes.new("GeometryNodeInputNormal").outputs["Normal"]

        def surface_normal(geometry):
            node = nodes.new("GeometryNodeSampleNearestSurface")
            node.data_type = "FLOAT_VECTOR"
            links.new(geometry, node.inputs["Mesh"])
            links.new(normal, node.inputs["Value"])
            links.new(position, node.inputs["Sample Position"])
            return node

        normal_a = surface_normal(world_a.outputs["Geometry"])
        normal_b = surface_normal(world_b.outputs["Geometry"])
        dot = nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        links.new(normal_a.outputs["Value"], dot.inputs[0])
        links.new(normal_b.outputs["Value"], dot.inputs[1])
        clamp_hi = nodes.new("ShaderNodeMath")
        clamp_hi.operation = "MINIMUM"
        links.new(dot.outputs["Value"], clamp_hi.inputs[0])
        clamp_hi.inputs[1].default_value = 1.0
        clamp_lo = nodes.new("ShaderNodeMath")
        clamp_lo.operation = "MAXIMUM"
        links.new(clamp_hi.outputs[0], clamp_lo.inputs[0])
        clamp_lo.inputs[1].default_value = -1.0
        wedge = nodes.new("ShaderNodeMath")
        wedge.operation = "ARCCOSINE"
        links.new(clamp_lo.outputs[0], wedge.inputs[0])
        pi_minus = nodes.new("ShaderNodeMath")
        pi_minus.operation = "SUBTRACT"
        pi_minus.inputs[0].default_value = math.pi
        links.new(wedge.outputs[0], pi_minus.inputs[1])
        alpha = nodes.new("ShaderNodeMath")
        alpha.operation = "MULTIPLY"
        links.new(pi_minus.outputs[0], alpha.inputs[0])
        alpha.inputs[1].default_value = 0.5
        sine = nodes.new("ShaderNodeMath")
        sine.operation = "SINE"
        links.new(alpha.outputs[0], sine.inputs[0])
        sine_safe = nodes.new("ShaderNodeMath")
        sine_safe.operation = "MAXIMUM"
        links.new(sine.outputs[0], sine_safe.inputs[0])
        sine_safe.inputs[1].default_value = 1e-3
        theta_rad = nodes.new("ShaderNodeMath")
        theta_rad.operation = "MULTIPLY"
        links.new(group_in.outputs["Theta"], theta_rad.inputs[0])
        theta_rad.inputs[1].default_value = DEG
        cosine = nodes.new("ShaderNodeMath")
        cosine.operation = "COSINE"
        links.new(theta_rad.outputs[0], cosine.inputs[0])
        ratio = nodes.new("ShaderNodeMath")
        ratio.operation = "DIVIDE"
        links.new(cosine.outputs[0], ratio.inputs[0])
        links.new(sine_safe.outputs[0], ratio.inputs[1])
        reach = nodes.new("ShaderNodeMath")
        reach.operation = "MULTIPLY"
        links.new(group_in.outputs["Radius"], reach.inputs[0])
        links.new(ratio.outputs[0], reach.inputs[1])
        bisector = nodes.new("ShaderNodeVectorMath")
        bisector.operation = "ADD"
        links.new(normal_a.outputs["Value"], bisector.inputs[0])
        links.new(normal_b.outputs["Value"], bisector.inputs[1])
        unit = nodes.new("ShaderNodeVectorMath")
        unit.operation = "NORMALIZE"
        links.new(bisector.outputs["Vector"], unit.inputs[0])
        offset = nodes.new("ShaderNodeVectorMath")
        offset.operation = "SCALE"
        links.new(unit.outputs["Vector"], offset.inputs[0])
        links.new(reach.outputs[0], offset.inputs[3])
        moved = nodes.new("GeometryNodeSetPosition")
        links.new(seam, moved.inputs["Geometry"])
        links.new(offset.outputs["Vector"], moved.inputs["Offset"])
        seam = moved.outputs["Geometry"]
    circle = nodes.new("GeometryNodeCurvePrimitiveCircle")
    circle.inputs["Resolution"].default_value = PROFILE_RES
    links.new(group_in.outputs["Radius"], circle.inputs["Radius"])
    tube = nodes.new("GeometryNodeCurveToMesh")
    links.new(seam, tube.inputs["Curve"])
    links.new(circle.outputs[0], tube.inputs["Profile Curve"])
    trimmed = trim_tail(nodes, links, group_in, tube.outputs["Mesh"],
                        world_a.outputs["Geometry"], world_b.outputs["Geometry"])
    links.new(trimmed, group_out.inputs["Geometry"])
    return group


def spread_of(verts):
    far = 0.0
    for co in verts:
        radial = math.hypot(co.y, co.z) - JUNCTION_RADIUS
        far = max(far, math.hypot(co.x - 1.0, radial))
    return far


def evaluate(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    verts = [v.co.copy() for v in mesh.vertices]
    faces = [tuple(p.vertices) for p in mesh.polygons]
    evaluated.to_mesh_clear()
    if not verts:
        return None
    scratch = bpy.data.meshes.new("probe_scratch")
    scratch.from_pydata([tuple(v) for v in verts], [], faces)
    scratch.update()
    bm = bmesh.new()
    bm.from_mesh(scratch)
    nonman = sum(1 for edge in bm.edges if len(edge.link_faces) != 2)
    seen = set()
    islands = 0
    bm.verts.ensure_lookup_table()
    for vert in bm.verts:
        if vert.index in seen:
            continue
        islands += 1
        stack = [vert]
        while stack:
            current = stack.pop()
            if current.index in seen:
                continue
            seen.add(current.index)
            for edge in current.link_edges:
                other = edge.other_vert(current)
                if other.index not in seen:
                    stack.append(other)
    volume = bm.calc_volume(signed=False)
    bm.free()
    bpy.data.meshes.remove(scratch)
    return {"verts": len(verts), "nonman": nonman, "islands": islands,
            "volume": volume, "spread": spread_of(verts)}


def report(tag, theta, radius, voxel, stats, elapsed):
    head = tag.ljust(12) + " theta=" + str(int(theta)) + " r=" + format(radius, ".3f") + " vox=" + format(voxel, ".4f")
    if stats is None:
        log(head, "EMPTY")
        return
    log(head,
        "verts=" + str(stats["verts"]),
        "nonman=" + str(stats["nonman"]),
        "islands=" + str(stats["islands"]),
        "volume=" + format(stats["volume"], ".4e"),
        "spread=" + format(stats["spread"], ".4f"),
        "t=" + format(elapsed, ".2f") + "s")


def new_output():
    mesh = bpy.data.meshes.new("probe_out")
    out = bpy.data.objects.new("probe_out", mesh)
    bpy.context.scene.collection.objects.link(out)
    return out


def set_input(group, modifier, name, value):
    getattr(modifier.properties.inputs, socket_id(group, name)).value = value


def run_analytic(tag, theta, radius, voxel, loc, rot):
    a, b = make_scene(loc, rot)
    out = new_output()
    group = G.get_node_group()
    modifier = out.modifiers.new("profile", "NODES")
    modifier.node_group = group
    getattr(modifier.properties.inputs, G.socket_identifier(group, G.SOCKET_OBJECT_A)).value = a
    getattr(modifier.properties.inputs, G.socket_identifier(group, G.SOCKET_OBJECT_B)).value = b
    getattr(modifier.properties.inputs, G.socket_identifier(group, G.SOCKET_RADIUS)).value = radius
    getattr(modifier.properties.inputs, G.socket_identifier(group, G.SOCKET_RESOLUTION)).value = RESAMPLE
    getattr(modifier.properties.inputs, G.socket_identifier(group, G.SOCKET_CONTACT_ANGLE)).value = theta
    trim = out.modifiers.new("trim", "NODES")
    trim_group = build_trim_group()
    trim.node_group = trim_group
    set_input(trim_group, trim, "A", a)
    set_input(trim_group, trim, "B", b)
    set_input(trim_group, trim, "Voxel", voxel)
    out.update_tag()
    bpy.context.view_layer.update()
    started = time.time()
    stats = evaluate(out)
    report(tag, theta, radius, voxel, stats, time.time() - started)


def run_tube(tag, theta, radius, voxel, loc, rot, move_axis):
    a, b = make_scene(loc, rot)
    out = new_output()
    group = build_tube_group(move_axis)
    modifier = out.modifiers.new("tube", "NODES")
    modifier.node_group = group
    set_input(group, modifier, "A", a)
    set_input(group, modifier, "B", b)
    set_input(group, modifier, "Radius", radius)
    set_input(group, modifier, "Theta", theta)
    set_input(group, modifier, "Voxel", voxel)
    out.update_tag()
    bpy.context.view_layer.update()
    started = time.time()
    stats = evaluate(out)
    report(tag, theta, radius, voxel, stats, time.time() - started)


def main():
    radius = 0.05
    voxel = max(radius / VOXEL_PER_RADIUS, 1e-4)
    log("BLENDER", bpy.app.version_string, "voxel", format(voxel, ".4f"))
    for theta in (20.0, 70.0):
        run_analytic("P1_analytic", theta, radius, voxel, (1.5, 0, 0), (0, 0, 0))
        run_tube("P2_tube_off", theta, radius, voxel, (1.5, 0, 0), (0, 0, 0), True)
        run_tube("P3_tube_axis", theta, radius, voxel, (1.5, 0, 0), (0, 0, 0), False)


try:
    main()
except Exception:
    for line in traceback.format_exc().splitlines():
        log("TB", line)
