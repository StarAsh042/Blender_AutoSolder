from .operator import OBJECT_OT_solder_on_intersection


def menu_draw(self, context):
    self.layout.operator(OBJECT_OT_solder_on_intersection.bl_idname)
