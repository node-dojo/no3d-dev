"""Run in a windowed Blender with an isolated resource tree per role."""
import json
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace
import bpy

root = Path(os.environ['NO3D_KEYMAP_TEST'])
phase = os.environ['PHASE']
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extensions'))
import no3d_keymaps as keys


class WM_OT_probe(bpy.types.Operator):
    bl_idname = 'wm.no3d_keymap_probe'
    bl_label = 'Test shortcut'
    def execute(self, context):
        return {'FINISHED'}


def run():
    try:
        bpy.utils.register_class(WM_OT_probe)
        configs = bpy.context.window_manager.keyconfigs
        configs.addon.keymaps.new(name='Window').keymap_items.new(
            WM_OT_probe.bl_idname, 'F17', 'PRESS')
        configs.update()
        km = configs.user.keymaps['Window']
        prefs = SimpleNamespace(profile=str(root/'profile.json'),publisher=phase=='publish')
        if phase=='publish':
            keys.write(root/'original.json',keys.current())
            configs.user.keymaps['3D View'].keymap_items[1].active=False
            km.keymap_items[1].type='F16'
            km.keymap_items[2].active=False
            next(i for i in km.keymap_items if i.idname==WM_OT_probe.bl_idname).type='F18'
            km.keymap_items.remove(km.keymap_items[8])
            km.keymap_items.new('wm.search_menu','F19','PRESS')
            keys.operate(prefs,'PUBLISH')
        elif phase=='apply':
            keys.operate(prefs,'APPLY')
        elif phase=='verify':
            assert not keys.changes(keys.current(),json.loads((root/'profile.json').read_text()))
            keys.operate(prefs,'UNDO')
        else:
            assert not keys.changes(keys.current(),json.loads((root/'original.json').read_text()))
        (root/(phase+'.passed')).touch()
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()

bpy.app.timers.register(run,first_interval=1)
