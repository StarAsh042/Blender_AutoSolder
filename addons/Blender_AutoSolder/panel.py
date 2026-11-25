import bpy

from .operator import OBJECT_OT_solder_on_intersection


class VIEW3D_PT_solder_on_intersection(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Solder"
    bl_label = "Solder on Intersection"

    def draw(self, context):
        self.layout.operator(OBJECT_OT_solder_on_intersection.bl_idname)
