import sys

import bpy

MODULE_NAME = __name__

for module_name in tuple(sys.modules):
    if module_name.startswith(MODULE_NAME + "."):
        del sys.modules[module_name]

from .menu import menu_draw
from .operator import OBJECT_OT_solder_on_intersection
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


def unregister():
    bpy.types.VIEW3D_MT_object_context_menu.remove(menu_draw)
    bpy.utils.unregister_class(VIEW3D_PT_solder_on_intersection)
    bpy.utils.unregister_class(OBJECT_OT_solder_on_intersection)


if __name__ == "__main__":
    register()
