import bpy

from .operator import OBJECT_OT_solder_on_intersection


class VIEW3D_PT_solder_on_intersection(bpy.types.Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "焊锡"
    bl_label = "交界线焊锡"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.label(text="参数直接显示")
        layout.prop(scene, "solder_radius")
        layout.prop(scene, "solder_resolution")
        layout.prop(scene, "solder_climb")
        layout.prop(scene, "solder_material_name")
        op = layout.operator(OBJECT_OT_solder_on_intersection.bl_idname, text="生成交界线焊锡")
        op.radius = scene.solder_radius
        op.resolution = scene.solder_resolution
        op.climb = scene.solder_climb
        op.material_name = scene.solder_material_name
