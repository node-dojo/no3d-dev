"""Load the installed module into an already open Blender 5.3 session."""
import bpy
import importlib.util
import sys
from pathlib import Path

path = Path(bpy.utils.user_resource('SCRIPTS')) / 'startup' / 'no3d_scene.py'
spec = importlib.util.spec_from_file_location('no3d_scene', path)
module = sys.modules.get(spec.name)
if module is None:
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
module.register()
result = [bpy.context.scene.name, bpy.data.is_dirty, module.TOPBAR_HT_upper_bar.draw_right.__module__,
          bpy.ops.scene.new_no3d.get_rna_type().name, bpy.types.TOPBAR_MT_no3d_scene.bl_label]
