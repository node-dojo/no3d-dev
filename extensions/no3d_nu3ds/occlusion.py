"""Edit-edge label visibility from the viewport depth before screen UI draws."""
import time
from mathutils import Vector

frames={}
errors=set()

def enabled(mode,shading,in_front=False):
    if mode=='THROUGH':return False
    if mode=='VISIBLE':return True
    if in_front:return False
    if shading.type=='WIREFRAME':return not shading.show_xray_wireframe
    if shading.type=='SOLID':return not shading.show_xray
    return True

def longest_run(values):
    best=None;start=None
    for i,value in enumerate([*values,False]):
        if value and start is None:start=i
        if not value and start is not None:
            if best is None or i-start>best[1]-best[0]+1:best=(start,i-1)
            start=None
    return best

def clear():
    frames.clear();errors.clear()

def key(c):return (c.window.as_pointer(),c.area.as_pointer(),c.region.as_pointer())

def capture(c,cfg,edges,revision):
    """Read depth at POST_VIEW, before text/gizmos can contaminate POST_PIXEL depth."""
    import gpu
    k=key(c);rv=c.region_data or c.space_data.region_3d
    in_front=bool(c.active_object and c.active_object.show_in_front)
    if not enabled(cfg.dimension_visibility,c.space_data.shading,in_front):
        frames[k]={'mode':'THROUGH','edges':edges};return
    matrix=rv.perspective_matrix.copy();w,h=c.region.width,c.region.height
    sig=(tuple(v for row in matrix for v in row),w,h,revision,cfg.dimension_visibility,c.space_data.shading.type,c.space_data.shading.show_xray,c.space_data.shading.show_xray_wireframe,in_front)
    old=frames.get(k);now=time.monotonic()
    # Depth and edge coordinates must describe the same viewport draw.
    # Do not reuse a timer-throttled depth buffer during interactive deformation.
    try:
        x,y,vw,vh=gpu.state.viewport_get()
        if (vw,vh)!=(w,h):raise RuntimeError('Viewport depth size mismatch')
        depth=gpu.state.active_framebuffer_get().read_depth(x,y,w,h)
        frames[k]={'mode':'DEPTH','edges':edges,'depth':depth,'matrix':matrix,'width':w,'height':h,'time':now,'signature':sig,'toward':rv.view_matrix.inverted().to_3x3()@Vector((0,0,1)),'projection_y':abs(rv.window_matrix[1][1])}
    except (RuntimeError,ValueError,AttributeError) as exc:
        errors.add(str(exc));frames[k]={'mode':'UNAVAILABLE','edges':edges}

def visible_segment(c,a,b):
    """Return a contiguous visible segment; never clip individual glyphs."""
    row=frames.get(key(c))
    if not row or row['mode'] in {'THROUGH','UNAVAILABLE'}:return a,b
    matrix=row['matrix'];w,h=row['width'],row['height'];depth=row['depth']
    flags=[];samples=17
    for i in range(samples):
        p=a.lerp(b,i/(samples-1));clip=matrix@p.to_4d()
        if clip.w<=1e-6:flags.append(False);continue
        ndc=clip.xyz/clip.w;x=int((ndc.x*.5+.5)*w);y=int((ndc.y*.5+.5)*h)
        if not (0<=x<w and 0<=y<h and -1<=ndc.z<=1):flags.append(False);continue
        # About one screen pixel in world space avoids self-surface precision flicker.
        tolerance=max((b-a).length*1e-5,abs(clip.w)*2/max(h*row['projection_y'],1)*.75)
        near=matrix@(p+row['toward']*tolerance).to_4d()
        z=near.z/near.w*.5+.5 if near.w>1e-6 else ndc.z*.5+.5
        flags.append(z<=float(depth[y][x])+1e-7)
    run=longest_run(flags)
    if run is None or run[1]==run[0]:return None
    return a.lerp(b,run[0]/(samples-1)),a.lerp(b,run[1]/(samples-1))
