"""Physical front, readable 2x text, and live printer-label contracts."""
import bpy,sys,math,os,tempfile
from pathlib import Path
from mathutils import Vector,Matrix
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_nu3ds as addon
layout=addon.layout if hasattr(addon,'layout') else addon.runtime.layout
base=[Vector(p) for p in [(0,0),(400,0),(40,250),(320,250)]]
for degrees in range(0,360,15):
 rotation=Matrix.Rotation(math.radians(degrees),2)
 p=[rotation@v+Vector((500,500)) for v in base]
 marker=layout.front_marker(*p,140,26,8,24,8)
 assert marker is not None,degrees
 assert -math.pi/2<=marker['angle']<=math.pi/2
 tail,tip=marker['arrow'][:2]
 outward=((p[0]+p[1])-(p[2]+p[3])).normalized()
 assert (tip-tail).normalized().dot(outward)>.9999
 assert abs((tip-tail).length-24)<.001
 normal=Vector(((p[1]-p[0]).y,-(p[1]-p[0]).x)).normalized()
 if normal.dot(outward)<0:normal=-normal
 assert (tip-(p[0]+p[1])*.5).dot(normal)<0
 assert layout.fits(marker['bounds'],1500,1500,0)
 assert not layout.fits(marker['bounds'],1,1,0)
# End-on/narrow edge suppresses the marker, never moves it to the back.
assert layout.front_marker(Vector((0,0)),Vector((50,0)),Vector((0,400)),Vector((50,400)),140,26,8,24,8) is None
assert layout.front_marker(Vector((0,0)),Vector((400,0)),Vector((40,1)),Vector((320,1)),140,26,8,24,8) is None

items=[('NONE','No printer',''),('A1','A1  (256x256x256)',''),('MODEL','Custom (Enclosed)  (300.5×200×250)','')]
class NU3DS_TestPrinter(bpy.types.AddonPreferences):
 bl_idname='no3d_tools'
 print_printer:bpy.props.EnumProperty(items=lambda self,c:items)
 print_slicer:bpy.props.StringProperty(default='TEST')
 print_show_build_plate:bpy.props.BoolProperty(default=False)
with tempfile.TemporaryDirectory() as tmp:
 os.environ['NO3D_NU3DS_LIBRARY']=str(Path(tmp)/'states.json')
 addon.register();bpy.utils.register_class(NU3DS_TestPrinter)
 entry=bpy.context.preferences.addons.new();entry.module='no3d_tools'
 try:
  prefs=entry.preferences
  prefs.print_printer='A1';addon.runtime.housekeeping()
  assert addon.runtime.print_output_printer=='A1'
  prefs.print_printer='MODEL';addon.runtime.housekeeping()
  assert addon.runtime.print_output_printer=='Custom (Enclosed)'
  prefs.print_printer='NONE';addon.runtime.housekeeping()
  assert addon.runtime.print_output_printer==''
  area=next(a for a in bpy.context.screen.areas if a.type=='VIEW_3D')
  with bpy.context.temp_override(area=area,region=next(r for r in area.regions if r.type=='WINDOW')):
   settings=addon.config.session(bpy.context).settings
   settings.text_size=13;settings.bed_text_size=21
   bed=addon.runtime.Styled(settings,'print_bed');front=addon.runtime.ScaledText(bed,2)
   assert bed.text_size==21 and front.text_size==42
   assert front.font_path==settings.font_path
   settings.bed_text_size=0
   assert addon.runtime.ScaledText(bed,2).text_size==26
  bpy.context.preferences.addons.remove(entry);entry=None
  addon.runtime.housekeeping();assert addon.runtime.print_output_printer==''
  print('NU3DS_FRONT_OK: physical arrow, 360-degree upright text, clipping, narrow views, resolved 2x size, dynamic printer names and fallback')
 finally:
  if entry is not None:bpy.context.preferences.addons.remove(entry)
  bpy.utils.unregister_class(NU3DS_TestPrinter);addon.unregister()
