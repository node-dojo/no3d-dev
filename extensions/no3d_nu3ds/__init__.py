# SPDX-License-Identifier: GPL-3.0-or-later
"""No3d Nu3ds: Blender overlays, separate from the unrelated HUD project."""
import bpy
from . import config, runtime, operators, ui, attributes, preferences
bl_info={'name':'NO3D Hud Overlays','author':'NO3D Tools','version':(0,6,0),'blender':(5,2,0),'category':'3D View'}

CLASSES=(*config.CLASSES,*preferences.CLASSES,*operators.CLASSES,*ui.CLASSES,*attributes.CLASSES)
def register():
    for cls in CLASSES:bpy.utils.register_class(cls)
    bpy.types.WindowManager.nu3ds=bpy.props.PointerProperty(type=config.NU3DS_Runtime)
    bpy.types.Mesh.nu3ds_attribute_group=bpy.props.PointerProperty(type=bpy.types.GeometryNodeTree)
    runtime.register()

def unregister():
    runtime.unregister()
    if hasattr(bpy.types.Mesh,"nu3ds_attribute_group"):del bpy.types.Mesh.nu3ds_attribute_group
    if hasattr(bpy.types.WindowManager,'nu3ds'):del bpy.types.WindowManager.nu3ds
    for cls in reversed(CLASSES):bpy.utils.unregister_class(cls)
