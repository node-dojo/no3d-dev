"""Fixed bed-plane geometry and real glyph coverage, no camera-dependent sizing."""
import bpy,sys
from pathlib import Path
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
from no3d_nu3ds import bed_marker,measure
points=measure.corners(Vector((-128,-128,0)),Vector((128,128,256)))
pixels,w,h,advance,margin=bed_marker.raster(0,1.2)
assert max(pixels[3::4])>0 and min(pixels[3::4])==0
quad,arrow=bed_marker.geometry(points,13,advance,w,h,margin)
assert all(p.z==0 for p in quad+arrow)
assert arrow[1].y<arrow[0].y and all(p.y>-128 for p in quad+arrow)
assert all(-128<p.x<128 for p in quad+arrow)
shift=Vector((100,20,30))
q2,a2=bed_marker.geometry([p+shift for p in points],13,advance,w,h,margin)
assert all((b-a-shift).length<1e-4 for a,b in zip(quad+arrow,q2+a2))
q3,a3=bed_marker.geometry(points,26,advance,w,h,margin)
assert abs((q3[1]-q3[0]).length/(quad[1]-quad[0]).length-2)<1e-5
# Geometry is deterministic and has no viewport argument or hidden view state.
assert bed_marker.geometry(points,13,advance,w,h,margin)==(quad,arrow)
print('PLANAR_FRONT_OK: glyph alpha, coplanarity, fixed coordinates, front direction, translation, size scaling')
