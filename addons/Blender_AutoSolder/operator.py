import bpy
from bpy.types import Operator

from .geometry import DEFAULT_RADIUS, get_node_group, is_closed_manifold, socket_identifier


class OBJECT_OT_solder_on_intersection(Operator):
    bl_idname = "object.solder_on_intersection"
    bl_label = "Solder on Intersection"
    bl_description = "Create a solder ring along the intersection of two selected closed meshes"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        selected = context.selected_objects
        return len(selected) == 2 and all(obj.type == "MESH" for obj in selected)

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
        material = bpy.data.materials.get("Solder")
        if material is None:
            material = bpy.data.materials.new("Solder")

        mesh = bpy.data.meshes.new("Solder Intersection")
        result = bpy.data.objects.new("Solder Intersection", mesh)
        context.collection.objects.link(result)

        modifier = result.modifiers.new("Solder Ring", "NODES")
        group = get_node_group()
        modifier.node_group = group
        inputs = modifier.properties.inputs
        getattr(inputs, socket_identifier(group, "Object A")).value = object_a
        getattr(inputs, socket_identifier(group, "Object B")).value = object_b
        getattr(inputs, socket_identifier(group, "Radius")).value = DEFAULT_RADIUS
        getattr(inputs, socket_identifier(group, "Material")).value = material

        for obj in context.selected_objects:
            obj.select_set(False)
        result.select_set(True)
        context.view_layer.objects.active = result
        return {"FINISHED"}
