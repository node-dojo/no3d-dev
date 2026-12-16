"""Temporary active-edit-mesh overlay. No mesh writes or saved display state."""
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

import blf
import bmesh
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

from . import attributes, occlusion


@dataclass
class Preview:
    owner: tuple
    pinned: bool = False
    mouse: tuple = None
    signature: tuple = None
    geometry: object = None
    sample: str = ''
    last_pick: tuple = None
    projection: tuple = None
    until: float = 0


# No RNA/BMesh handles are retained across edits.
sessions = {}
# Use the bundled HUD face for previews in viewports without a saved HUD.
default_font = SimpleNamespace(font_path='',font_weight='900',font_variations='{}')
DOMAINS = ('POINT','EDGE','FACE')
# NO3D V3 technical readout. Keep native selection orange independent of value.
def rgb(code):
    return tuple(v/255 for v in bytes.fromhex(code))


INK, PAPER, YELLOW, RULE = map(rgb, ('111111','f1f0eb','f5ff00','aaa9a3'))
RAMP = (INK,RULE,YELLOW)
MEMBER, DIM = YELLOW, INK


def key(c):
    return f'{c.window.as_pointer()}:{c.area.as_pointer()}'


def owner(obj):
    return (obj.as_pointer(),obj.data.as_pointer())


def prune(wm):
    if not sessions:
        return
    live = {}
    for window in wm.windows:
        obj = window.view_layer.objects.active
        if obj and obj.type=='MESH' and obj.mode=='EDIT':
            for area in window.screen.areas:
                if area.type=='VIEW_3D':
                    live[f'{window.as_pointer()}:{area.as_pointer()}'] = (owner(obj),area)
    for k,state in list(sessions.items()):
        if k not in live or live[k][0]!=state.owner:
            sessions.pop(k)
        elif state.until and monotonic()>=state.until:
            state.until = 0
            if not state.pinned:
                sessions.pop(k)
            live[k][1].tag_redraw()


def invalidate(graph):
    if not sessions:
        return
    dirty = None
    if graph and hasattr(graph,'updates'):
        dirty = {u.id.original.as_pointer() for u in graph.updates
                 if u.is_updated_geometry or isinstance(u.id,bpy.types.Mesh)}
    for state in sessions.values():
        if dirty is None or dirty.intersection(state.owner):
            state.signature = None


def target(c, name=''):
    if not attributes.editable(c):
        return None
    mesh = c.object.data
    a = mesh.attributes.get(name) if name else mesh.attributes.active
    if (not a or a.data_type not in {'BOOLEAN','FLOAT'} or a.name.startswith('.')
            or a.is_required or a.is_internal or a.domain not in DOMAINS):
        return None
    modes = c.tool_settings.mesh_select_mode
    if sum(modes)!=1 or not modes[DOMAINS.index(a.domain)]:
        return None
    return a.name,a.domain,a.data_type


class VIEW3D_OT_nu3ds_attribute_preview(bpy.types.Operator):
    bl_idname = 'view3d.nu3ds_attribute_preview'
    bl_label = 'Toggle Value Overlay'
    bl_description = 'Show values for the active attribute until toggled off or leaving mesh Edit Mode'
    bl_options = {'INTERNAL'}
    action: bpy.props.EnumProperty(items=[(s,s.title(),'') for s in
        ('TOGGLE','FLASH','INSPECT','CLEAR')],options={'SKIP_SAVE'})

    @classmethod
    def description(cls,c,props):
        if props.action=='INSPECT':
            return 'Move over the mesh to read exact values. Click or press Esc to finish'
        return 'Pin or unpin the active attribute overlay in this view until leaving Edit Mode'

    @classmethod
    def poll(cls,c):
        return c.area and c.area.type=='VIEW_3D'

    def invoke(self,c,event):
        result = self.execute(c)
        if 'FINISHED' not in result or self.action!='INSPECT':
            return result
        self.area = c.area
        self.region = next(r for r in c.area.regions if r.type=='WINDOW')
        self.key = key(c)
        self.state = sessions[self.key]
        self.state.mouse = event.mouse_x-self.region.x,event.mouse_y-self.region.y
        c.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self,c):
        if sessions.get(self.key) is self.state:
            self.state.mouse = None
            self.state.projection = None
            self.state.last_pick = None
            if not self.state.pinned:
                sessions.pop(self.key)
        try:self.area.tag_redraw()
        except ReferenceError:pass

    def modal(self,c,event):
        if (sessions.get(self.key) is not self.state or c.area!=self.area or not target(c)
                or event.type in {'ESC','RIGHTMOUSE','RET','WINDOW_DEACTIVATE','TAB'}
                or (event.type=='LEFTMOUSE' and event.value=='PRESS')):
            self.cancel(c)
            return {'FINISHED'}
        if event.type=='MOUSEMOVE':
            self.state.mouse = event.mouse_x-self.region.x,event.mouse_y-self.region.y
            self.area.tag_redraw()
        return {'PASS_THROUGH'} if event.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE'} else {'RUNNING_MODAL'}

    def execute(self,c):
        k = key(c)
        state = sessions.get(k)
        if state and (not attributes.editable(c) or state.owner!=owner(c.object)):
            sessions.pop(k)
            state = None
        if self.action=='CLEAR' or (self.action=='TOGGLE' and state and state.pinned):
            sessions.pop(k,None)
        else:
            if not target(c):
                return {'CANCELLED'}
            if not state:
                state = sessions[k] = Preview(owner(c.object))
            if self.action=='TOGGLE':
                state.pinned = True
            state.until = 0 if state.pinned else monotonic()+2.5
            if self.action=='INSPECT' and self.options.is_invoke:
                state.until = 0
        c.area.tag_redraw()
        return {'FINISHED'}


class VIEW3D_OT_nu3ds_unpin_attribute(bpy.types.Operator):
    bl_idname = 'view3d.nu3ds_unpin_attribute'
    bl_label = 'Unpin Value Overlay'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls,c):
        state = sessions.get(key(c)) if c.area and c.window else None
        return bool(state and state.pinned and attributes.editable(c) and state.owner==owner(c.object))

    def execute(self,c):
        sessions.pop(key(c),None)
        c.area.tag_redraw()
        return {'FINISHED'}


CLASSES = (VIEW3D_OT_nu3ds_attribute_preview,VIEW3D_OT_nu3ds_unpin_attribute)


def current(c, suppressed):
    if not sessions or not c.area or not c.region or c.region.type!='WINDOW':
        return None
    k = key(c)
    state = sessions.get(k)
    if not state or k in suppressed or c.area.type!='VIEW_3D' or not c.space_data.overlay.show_overlays:
        return None
    if not attributes.editable(c) or state.owner!=owner(c.object):
        sessions.pop(k)
        return None
    if not c.object.visible_get(view_layer=c.view_layer,viewport=c.space_data):
        return None
    info = target(c)
    if not info:
        sessions.pop(k)
        return None
    return state,info


def extract(mesh,info):
    """One flat array per primitive, including unselected, visible elements."""
    import numpy as np
    name,d,t = info
    bm = bmesh.from_edit_mesh(mesh)
    seq = attributes.sequence(bm,d)
    layer = (seq.layers.bool if t=='BOOLEAN' else seq.layers.float).get(name)
    if layer is None:
        return None
    if d=='FACE':
        rows = [(*a.vert.co,*b.vert.co,*z.vert.co,a.face[layer]) for a,b,z in bm.calc_loop_triangles()
                if not a.face.hide]
    elif d=='EDGE':
        rows = [(*e.verts[0].co,*e.verts[1].co,e[layer]) for e in seq if not e.hide]
    else:
        rows = [(*e.co,e[layer]) for e in seq if not e.hide]
    n = DOMAINS.index(d)+1
    data = np.asarray(rows,dtype='f').reshape((-1,3*n+1))
    pos = np.ascontiguousarray(data[:,:-1].reshape((-1,3)))
    values = data[:,-1].copy()
    colors = np.empty((len(values),4),dtype='f')
    colors[:,3] = .43 if d=='FACE' else .96
    lo,hi = 0.,1.
    if t=='BOOLEAN':
        colors[:,:3] = np.where(values[:,None]>0,MEMBER,DIM)
        if d=='FACE':
            colors[values==0,3] = 0
    elif len(values):
        finite = np.isfinite(values)
        if finite.any():
            v = values[finite]
            if v.min()<0 or v.max()>1:
                lo,hi = float(v.min()),float(v.max())
        fraction = (values-lo)/(hi-lo) if hi>lo else np.full_like(values,.5)
        for i,channel in enumerate(zip(*RAMP)):
            colors[:,i] = np.interp(fraction,[0,.5,1],channel)
        colors[~finite,:3] = DIM
    return pos,values,np.repeat(colors,n,axis=0),(lo,hi)


def prepare(c,state,info):
    if state.signature==info:
        return
    state.geometry = None
    state.last_pick = None
    state.projection = None
    data = extract(c.object.data,info)
    if data is None:
        return
    pos,values,colors,limits = data
    d = info[1]
    shader = gpu.shader.from_builtin({'POINT':'POINT_FLAT_COLOR', 'EDGE':'POLYLINE_FLAT_COLOR',
                                      'FACE':'SMOOTH_COLOR'}[d])
    primitive = {'POINT':'POINTS','EDGE':'LINES','FACE':'TRIS'}[d]
    batch = batch_for_shader(shader,primitive,{'pos':pos,'color':colors}) if len(pos) else None
    state.geometry = shader,batch,pos,values,limits
    state.signature = info


def pick(c,state,info,depth):
    """Only during Inspect on pointer or view change. Read at most one depth pixel."""
    import numpy as np
    x,y = state.mouse
    _,_,pos,values,_ = state.geometry
    w,h = c.region.width,c.region.height
    matrix = (c.region_data or c.space_data.region_3d).perspective_matrix @ c.object.matrix_world
    signature = (x,y,w,h,depth,matrix.freeze())
    if state.last_pick==signature:
        return
    state.last_pick = signature
    state.sample = ''
    if not len(values) or not (0<=x<w and 0<=y<h):
        return
    n = len(pos)//len(values)
    view = (w,h,matrix)
    if state.projection is None or state.projection[0]!=view:
        m = np.asarray(matrix,dtype='f')
        clip = pos @ m[:,:3].T + m[:,3]
        visible = (clip[:,3]>1e-7).reshape((-1,n)).all(axis=1)
        coords = clip[:,:3]/np.maximum(clip[:,3:],1e-7)
        coords[:,:2] = (coords[:,:2]+1)*(w*.5,h*.5)
        p = coords.reshape((-1,n,3))
        state.projection = (view,p,visible,p[:,:,0].min(axis=1),p[:,:,0].max(axis=1),
                            p[:,:,1].min(axis=1),p[:,:,1].max(axis=1))
    _,p,visible,left,right,bottom,top = state.projection
    limit = 8*c.preferences.system.ui_scale if n<3 else 0
    # Reuse screen bounds on mouse motion. Interpolate only near the pointer.
    keep = visible & (left<=x+limit) & (right>=x-limit) & (bottom<=y+limit) & (top>=y-limit)
    hits = []
    offset = np.array((x,y,0),dtype='f')
    for index in np.flatnonzero(keep):
        a = p[index,0]-offset
        if n==1:
            q = a
        elif n==2:
            b = p[index,1]-p[index,0]
            q = a+b*max(0,min(1,-a[:2].dot(b[:2])/max(b[:2].dot(b[:2]),1e-8)))
        else:
            b,z = p[index,1]-p[index,0],p[index,2]-p[index,0]
            det = b[0]*z[1]-b[1]*z[0]
            if abs(det)<1e-8:
                continue
            u = (a[1]*z[0]-a[0]*z[1])/det
            v = (a[0]*b[1]-a[1]*b[0])/det
            if u<0 or v<0 or u+v>1:
                continue
            q = a+b*u+z*v
        dist = float(q[:2].dot(q[:2]))
        if dist<=max(1,limit**2) and -1<=q[2]<=1:
            hits.append((dist,float(q[2]),index))
    if not hits:
        return
    max_z = 1.
    if depth:
        vx,vy,_,_ = gpu.state.viewport_get()
        pixel = gpu.state.active_framebuffer_get().read_depth(vx+x,vy+y,1,1)
        max_z = float(pixel[0][0])*2-1+2e-5
    for _,z,i in sorted(hits):
        if z<=max_z:
            state.sample = ('Member' if values[i] else 'Non-member') if info[2]=='BOOLEAN' else f'{values[i]:.7g}'
            break


def world(c,state,info):
    prepare(c,state,info)
    if not state.geometry:
        return
    shader,batch,*_ = state.geometry
    if not batch:
        return
    depth = occlusion.enabled('AUTO',c.space_data.shading,c.object.show_in_front)
    if state.mouse:
        pick(c,state,info,depth)
    old_test,old_mask = gpu.state.depth_test_get(),gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('LESS_EQUAL' if depth else 'NONE')
        with gpu.matrix.push_pop(),gpu.matrix.push_pop_projection():
            gpu.matrix.multiply_matrix(c.object.matrix_world)
            projection = gpu.matrix.get_projection_matrix()
            projection[2] -= projection[3]*(1e-5 if info[1]=='FACE' else 1.6e-4)
            gpu.matrix.load_projection_matrix(projection)
            shader.bind()
            scale = c.preferences.system.ui_scale
            if info[1]=='EDGE':
                shader.uniform_float('viewportSize',gpu.state.viewport_get()[2:])
                shader.uniform_float('lineWidth',1.65*scale)
            elif info[1]=='POINT':
                gpu.state.program_point_size_set(True)
                shader.uniform_float('size',3.6*scale)
            batch.draw(shader)
    finally:
        if info[1]=='POINT':
            gpu.state.program_point_size_set(False)
        gpu.state.depth_test_set(old_test)
        gpu.state.depth_mask_set(old_mask)


def screen(c,state,info):
    from . import runtime, config
    if not state.geometry or info!=state.signature:
        return
    name,d,kind = info
    session = config.session(c,False)
    fid = runtime.font(session.settings if session else default_font)
    if not fid:
        path = str(Path(__file__).parent/'fonts/DotoRounded-400.ttf')
        if path not in runtime.fonts:
            runtime.fonts[path] = blf.load(path)
        fid = runtime.fonts[path]
    if fid<=0:
        return
    s = c.preferences.system.ui_scale
    blf.size(fid,round(18*s))
    lo,hi = state.geometry[-1]
    ramp = (MEMBER,) if kind=='BOOLEAN' else RAMP
    text = f'{name}   /   {d.title()}   '
    if state.pinned:
        text += 'PIN   /   '
    def line(label,x,y):
        blf.position(fid,round(x),round(y),0)
        blf.color(fid,*INK,1.)
        blf.draw(fid,label)
    def width(label):
        return blf.dimensions(fid,label)[0]
    left = text+('' if kind=='BOOLEAN' else f'{lo:.5g}  ')
    right = '  Member' if kind=='BOOLEAN' else f'  {hi:.5g}'
    if state.mouse:
        right += '    /    '+(state.sample or 'Inspect')+'    /    Esc'

    y = 33*s
    span = (11 if kind=='BOOLEAN' else 54)*s
    gpu.state.blend_set('ALPHA')
    room = c.region.width-116*s-span-width(right)
    if width(left)>room:
        suffix = left[len(name):]
        while name and width(name+'…'+suffix)>room:
            name = name[:-1]
        left = name+'…'+suffix
    length = width(left)+span+width(right)
    x = max(58*s,(c.region.width-length)/2)
    runtime.rect(x-9*s,y-8*s,length+18*s,29*s,(*PAPER,1.))
    line(left,x,y)
    x += width(left)
    runtime.rect(x-1,y-1,span+2,10*s+2,(*INK,1))
    for i,color in enumerate(ramp):
        runtime.rect(x+span*i/len(ramp),y,span/len(ramp),10*s,(*color,1))
    line(right,x+span,y)
