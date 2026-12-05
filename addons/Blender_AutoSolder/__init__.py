import sys

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

MODULE_NAME = __name__

for module_name in tuple(sys.modules):
    if module_name.startswith(MODULE_NAME + "."):
        del sys.modules[module_name]

from .geometry import DEFAULT_CLIMB, DEFAULT_RADIUS, DEFAULT_RESOLUTION
from .menu import menu_draw
from .operator import OBJECT_OT_solder_on_intersection, material_items
from .panel import VIEW3D_PT_solder_on_intersection

bl_info = {
    "name": "Blender_AutoSolder",
    "author": "StarAsh042",
    "version": (0, 9, 0),
    "blender": (5, 3, 0),
    "location": "3D 视图 > 右键菜单或侧栏 > 焊锡 > 交界线焊锡",
    "description": "沿两个闭合网格的交界线生成焊锡环。",
    "category": "Object",
}


def register():
    bpy.utils.register_class(OBJECT_OT_solder_on_intersection)
    bpy.utils.register_class(VIEW3D_PT_solder_on_intersection)
    bpy.types.VIEW3D_MT_object_context_menu.append(menu_draw)
    bpy.types.Scene.solder_radius = FloatProperty(
        name="半径", default=DEFAULT_RADIUS, min=0.0, max=10.0,
    )
    bpy.types.Scene.solder_resolution = IntProperty(
        name="截面分段数", default=DEFAULT_RESOLUTION, min=0, max=128,
    )
    bpy.types.Scene.solder_climb = FloatProperty(
        name="爬锡强度", default=DEFAULT_CLIMB, min=0.0, max=1.0,
    )
    bpy.types.Scene.solder_material_name = EnumProperty(
        name="材质", items=material_items,
    )


def unregister():
    bpy.types.VIEW3D_MT_object_context_menu.remove(menu_draw)
    bpy.utils.unregister_class(VIEW3D_PT_solder_on_intersection)
    bpy.utils.unregister_class(OBJECT_OT_solder_on_intersection)
    for prop in ("solder_radius", "solder_resolution", "solder_climb", "solder_material_name"):
        if hasattr(bpy.types.Scene, prop):
            delattr(bpy.types.Scene, prop)


if __name__ == "__main__":
    register()
