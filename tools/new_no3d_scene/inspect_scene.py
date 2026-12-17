import bpy
from bl_ui.space_topbar import TOPBAR_HT_upper_bar as bar
result=list((bpy.app.version_string,bpy.context.scene.name,bpy.data.is_dirty,bar.draw_right.__module__,[s.name for s in bpy.data.scenes][:10], [w.name for w in bpy.data.worlds][:6]))
