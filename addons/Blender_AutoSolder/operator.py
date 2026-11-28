import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty
from bpy.types import Operator

from .geometry import DEFAULT_CONTACT_ANGLE, DEFAULT_RADIUS, DEFAULT_RESOLUTION, MAX_CONTACT_ANGLE, MIN_CONTACT_ANGLE, get_node_group, has_intersection, is_closed_manifold, socket_identifier


def material_items(self, context):
    return [('DEFAULT', 'Default (Solder)', 'Use the default Solder material')] + [(m.name, m.name, '') for m in bpy.data.materials]


def create_solder_material():
    material = bpy.data.materials.new("Solder")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    output.location = (220, 0)
    principled = nodes.new("ShaderNodeBsdfPrincipled")
    principled.location = (0, 0)
    principled.inputs["Base Color"].default_value = (0.8, 0.8, 0.8, 1.0)
    principled.inputs["Metallic"].default_value = 1.0
    principled.inputs["Roughness"].default_value = 0.25
    links.new(principled.outputs["BSDF"], output.inputs["Surface"])
    return material


def find_existing_ring(object_a, object_b):
    source_names = {object_a.name, object_b.name}
    for obj in bpy.data.objects:
        name_a = obj.get("solder_object_a")
        name_b = obj.get("solder_object_b")
        if name_a is not None and name_b is not None and {name_a, name_b} == source_names:
            return obj
    return None


class OBJECT_OT_solder_on_intersection(Operator):
    bl_idname = "object.solder_on_intersection"
    bl_label = "Solder on Intersection"
    bl_description = "Create a solder ring along the intersection of two selected closed meshes"
    bl_options = {"REGISTER", "UNDO"}

    radius: FloatProperty(
        name="Radius",
        default=DEFAULT_RADIUS,
        min=0.0,
        max=10.0,
    )
    resolution: IntProperty(name="Resolution", default=DEFAULT_RESOLUTION, min=0, max=128)
    contact_angle: FloatProperty(
        name="Contact Angle",
        description="Angle between the solder surface and the wall at the contact line, in degrees",
        default=DEFAULT_CONTACT_ANGLE,
        min=MIN_CONTACT_ANGLE,
        max=MAX_CONTACT_ANGLE,
    )
    material_name: EnumProperty(name="Material", items=material_items)

    @classmethod
    def poll(cls, context):
        selected = context.selected_objects
        return len(selected) == 2 and all(obj.type == "MESH" for obj in selected)

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        selected = list(context.selected_objects)
        if len(selected) != 2 or any(obj.type != "MESH" for obj in selected):
            self.report({"ERROR"}, "Select exactly two mesh objects.")
            return {"CANCELLED"}

        for obj in selected:
            if not is_closed_manifold(obj):
                self.report({"ERROR"}, f"{obj.name} is not a closed manifold mesh.")
                return {"CANCELLED"}

        object_a, object_b = selected
        if not has_intersection(object_a, object_b):
            self.report({"ERROR"}, "The selected meshes do not intersect.")
            return {"CANCELLED"}

        material = bpy.data.materials.get(self.material_name) if self.material_name != 'DEFAULT' else None
        material = material or bpy.data.materials.get("Solder") or create_solder_material()

        result = find_existing_ring(object_a, object_b)
        if result is None:
            mesh = bpy.data.meshes.new("Solder Intersection")
            result = bpy.data.objects.new("Solder Intersection", mesh)
            context.collection.objects.link(result)
            result["solder_object_a"] = object_a.name
            result["solder_object_b"] = object_b.name

        modifier = result.modifiers.get("Solder Ring")
        if modifier is None:
            modifier = result.modifiers.new("Solder Ring", "NODES")
        group = get_node_group()
        modifier.node_group = group
        inputs = modifier.properties.inputs
        getattr(inputs, socket_identifier(group, "Object A")).value = object_a
        getattr(inputs, socket_identifier(group, "Object B")).value = object_b
        getattr(inputs, socket_identifier(group, "Radius")).value = self.radius
        getattr(inputs, socket_identifier(group, "Resolution")).value = self.resolution
        getattr(inputs, socket_identifier(group, "Contact Angle")).value = self.contact_angle
        getattr(inputs, socket_identifier(group, "Material")).value = material
        result.update_tag()
        context.view_layer.update()

        for obj in context.selected_objects:
            obj.select_set(False)
        result.select_set(True)
        context.view_layer.objects.active = result
        return {"FINISHED"}
