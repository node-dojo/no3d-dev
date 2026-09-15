"""Factory Blender: Preferences targets, single-store settings and promotion."""
import bpy,sys,os,tempfile,addon_utils
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
os.environ['NO3D_NU3DS_LIBRARY']=tempfile.mktemp(suffix='.json')
addon=addon_utils.enable('no3d_nu3ds',default_set=True)
assert addon is not None
from no3d_nu3ds import config,preferences,ui,operators,typography
prefs=preferences.get(bpy.context);assert prefs is not None
assert set(config.fields())==set().union(*map(set,ui.FIELDS.values()),{'font_variations'})
areas=bpy.context.screen.areas
views=[a for a in areas if a.type=='VIEW_3D'];v1=views[0];v2=next(a for a in areas if a!=v1);v2.type='VIEW_3D'
pa=next(a for a in areas if a not in [v1,v2]);pa.type='PREFERENCES'
with bpy.context.temp_override(area=v1):s1=config.session(bpy.context);s1.settings.precision=1
with bpy.context.temp_override(area=v2):s2=config.session(bpy.context);s2.settings.precision=4
r=bpy.context.window_manager.nu3ds;r.preferences_target=s1.key
with bpy.context.temp_override(area=pa):
 assert config.session(bpy.context).key==s1.key
 config.session(bpy.context).settings.precision=3
 assert s1.settings.precision==3 and s2.settings.precision==4
 assert preferences.promoted(bpy.context,'measurement') and not preferences.promoted(bpy.context,'appearance')
 prefs.sidebar_appearance=True
 before=config.encode(s1.settings)
 bpy.ops.wm.nu3ds_bookmark(action='SAVE')
 saved=r.bookmarks[r.index].state_id
 prefs.sidebar_measurement=False
 bpy.ops.wm.nu3ds_recall(state_id=saved)
 assert prefs.sidebar_appearance and not prefs.sidebar_measurement
 assert config.encode(s1.settings)==before
 # Stable explicit target does not change with focus.
with bpy.context.temp_override(area=v2):assert config.session(bpy.context).key==s2.key
with bpy.context.temp_override(area=pa):assert config.session(bpy.context).key==s1.key
v1.type='TEXT_EDITOR'
with bpy.context.temp_override(area=pa):assert config.session(bpy.context) is None
assert s2.settings.precision==4
addon_utils.disable('no3d_nu3ds',default_set=True)
print('HUD_PREFERENCES_OK')
