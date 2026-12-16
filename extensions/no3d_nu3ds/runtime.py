"""Per-viewport renderer and interruptible transient visibility."""
import math
import time
import os
import re
import bpy
import gpu
import blf
from bpy.app.handlers import persistent
from bpy_extras.view3d_utils import location_3d_to_region_2d
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from . import preview, config, measure, layout, typography, bed_marker, activity, commands
from dataclasses import dataclass
from pathlib import Path
from functools import lru_cache

handlers=[]
cache={}
peeks={}
interactions={}
suppressed={}
edge_choices={}
fonts={}
errors=set()
epoch=0
revision=0
last_ms=0.0
legacy_active=False
print_output_printer=''
printer_lookup_key=None

@dataclass(frozen=True)
class Element:
    identifier: str
    contexts: tuple
    dependencies: tuple
    world: object = None
    screen: object = None
    temporary: bool = False

# Stable IDs form the extension boundary for later providers/elements.
elements={}

def register_element(element):
    if element.identifier in elements:raise ValueError('Duplicate Nu3ds element: '+element.identifier)
    elements[element.identifier]=element

class Styled:
    def __init__(self,settings,element):self.settings=settings;self.element=element
    def __getattr__(self,key):
        overrides={'print_bed':{'line_width':'bed_line_width','text_size':'bed_text_size'},'object_dimensions':{'text_size':'dimensions_text_size'},'dimension_tooltip':{'text_size':'tooltip_text_size'},'command_feedback':{'text_size':'command_text_size'}}
        name=overrides.get(self.element,{}).get(key)
        value=getattr(self.settings,name) if name else None
        return value or getattr(self.settings,key)

class ScaledText:
    def __init__(self,settings,factor):self.settings=settings;self.text_size=settings.text_size*factor
    def __getattr__(self,key):return getattr(self.settings,key)


def printer_display_name(prefs):
    """Read the owner's display contract without importing its implementation."""
    identifier=getattr(prefs,'print_printer','')
    if not identifier or identifier=='NONE':return ''
    try:
        name=bpy.types.UILayout.enum_item_name(prefs,'print_printer',identifier)
    except (TypeError,ValueError,RuntimeError):return ''
    # Print Output enum names append volume; the HUD already has its own volume.
    return re.sub(r'\s+\(\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?\)\s*$','',name).strip()

def draw_elements(item,stage):
    c,s,settings,data,peek=item
    from . import attention
    mode=attention.context(c.window) if settings.smart_context else None
    order=['print_bed','object_dimensions'] if settings.overlay_order=='BED_FIRST' else ['object_dimensions','print_bed']
    order += [key for key in elements if key not in order]
    for key in order:
        element=elements.get(key)
        if key=='attribute_labels' and s.key in preview.sessions:continue
        if not element or (element.contexts and c.mode not in element.contexts) or not getattr(settings,key,False):continue
        if mode and not attention.visible(key,mode,settings.attribute_pin,settings.dimension_pin,bool(peek and not peek.get('automatic'))):continue
        needs_bounds='bounds' in element.dependencies and not (key=='print_bed' and settings.bed_at_origin)
        if data is None and needs_bounds:continue
        if key in {'object_dimensions','dimension_tooltip'} and data is not None and data.get('during_edit_active') is False:continue
        if key=='dimension_tooltip' and data is not None and data.get('tooltip_axes')==():continue
        if not (peek if element.temporary else s.visible):continue
        fn=getattr(element,stage)
        if fn:fn(c,s,Styled(settings,key),data,peek)


@persistent
def invalidate(scene=None, depsgraph=None):
    global revision
    revision+=1
    preview.invalidate(depsgraph)
    measure.invalidate_bounds(depsgraph)

@persistent
def reset(*args):
    global epoch
    measure.invalidate_bounds()
    preview.sessions.clear()
    epoch+=1;peeks.clear();interactions.clear();suppressed.clear();cache.clear();edge_choices.clear();activity.clear();commands.clear()
    for wm in bpy.data.window_managers:
        if hasattr(wm,'nu3ds'):wm.nu3ds.sessions.clear()


def hide_all(context):
    global epoch
    preview.sessions.clear()
    epoch+=1;peeks.clear();interactions.clear();suppressed.clear();activity.clear();commands.clear()
    for s in context.window_manager.nu3ds.sessions:s.visible=False
    config.redraw(context=context)


def frame():
    c=bpy.context
    if not c.area or c.area.type!='VIEW_3D' or not c.region or c.region.type!='WINDOW':return None
    if not c.space_data.overlay.show_overlays:return None
    s=config.session(c,False)
    if s is None or s.key in suppressed:return None
    peek=peeks.get(s.key)
    if not s.visible and not peek:return None
    settings=s.settings
    automatic=activity.read(s.key) if settings.dimensions_during_edits and s.visible else None
    if automatic and automatic.get('tracker') and automatic['tracker'].signature!=activity.signature(c,settings):automatic=None
    if automatic and not peek:
        point=activity.cursor(c)
        if point is not None:peek={'mouse':point,'automatic':True}
    if automatic:
        data={**automatic['data'],'edit_edges':automatic.get('edges',[]) if automatic.get('draw_edges',True) else []}
        data.update(during_edit_active=True,tooltip_axes=automatic['axes'] if settings.edit_tooltip_axes=='CHANGED' else (0,1,2))
        return c,s,settings,data,peek
    if c.mode=='EDIT_MESH' and not peek:
        from . import attention
        quiet=settings.smart_context and not settings.dimension_pin and attention.context(c.window)=='ATTRIBUTE'
        if quiet or not settings.object_dimensions:
            return c,s,settings,None,peek
    # Invalidate on selection changes, evaluation changes, or measurement mode.
    allow_edit=settings.dimensions_during_edits or bool(peek)
    k=(s.key,c.view_layer.as_pointer(),(tuple(o.as_pointer() for o in c.selected_objects) if settings.target=='SELECTION' else ()),c.active_object.as_pointer() if c.active_object else 0,c.mode,settings.target,settings.measurement_source,allow_edit,revision)
    entry=cache.get(s.key)
    if not entry or entry[0]!=k:
        data=measure.snapshot(c,settings,edit_mesh=allow_edit);cache[s.key]=(k,data)
    else:data=entry[1]
    if data is not None and settings.dimensions_during_edits and not (peek and not peek.get('automatic')):
        data={**data,'during_edit_active':bool(automatic),'tooltip_axes':automatic['axes'] if automatic and settings.edit_tooltip_axes=='CHANGED' else (0,1,2)}
    if data is None and not (settings.print_bed and settings.bed_at_origin) and not settings.command_feedback:return None
    return c,s,settings,data,peek


def line(coords,color,width=1.0):
    if not coords:return
    shader=gpu.shader.from_builtin('UNIFORM_COLOR');batch=batch_for_shader(shader,'LINES',{'pos':coords});shader.bind();shader.uniform_float('color',color);gpu.state.line_width_set(width);batch.draw(shader)


def rect(x,y,w,h,color):
    shader=gpu.shader.from_builtin('UNIFORM_COLOR');coords=[(x,y),(x+w,y),(x+w,y+h),(x,y+h)]
    batch=batch_for_shader(shader,'TRIS',{'pos':coords},indices=[(0,1,2),(0,2,3)]);shader.bind();shader.uniform_float('color',color);batch.draw(shader)


def project(c,p):
    # Quad views own their own region data, not the area's primary region_3d.
    rv=c.region_data or c.space_data.region_3d
    clip=rv.perspective_matrix@p.to_4d()
    if clip.w<=0:return None
    return location_3d_to_region_2d(c.region,rv,p)


def font(settings):
    path=typography.resolved_path(settings)
    if not path:return 0
    if path in fonts:return fonts[path]
    try:
        if not os.path.isfile(path):return 0
        ident=blf.load(path)
        if ident<0:return 0
        if len(fonts)>=32:
            oldest=next(iter(fonts));blf.unload(oldest);fonts.pop(oldest);glyph_layout.cache_clear();bed_marker.clear()
        fonts[path]=ident;return ident
    except Exception:return 0


@lru_cache(maxsize=2048)
def glyph_layout(fid, size, tracking, label):
    blf.size(fid, size)
    pen = 0.0
    positions = []
    height = 0.0
    for character in label:
        width, h = blf.dimensions(fid, character)
        positions.append((character, pen))
        pen += width*tracking
        height = max(height, h)
    if label:
        pen -= width*(tracking-1)
    return positions, pen, height


def text_metrics(c, settings, label):
    _, width, height = glyph_layout(font(settings), settings.text_size*c.preferences.system.ui_scale, settings.tracking, label)
    return width, height


def text(c, settings, label, p, color, angle=0):
    fid = font(settings)
    size = settings.text_size*c.preferences.system.ui_scale
    positions, width, height = glyph_layout(fid, size, settings.tracking, label)
    blf.size(fid, size)
    blf.color(fid, *color)
    tangent = Vector((math.cos(angle), math.sin(angle)))
    try:
        if angle:
            blf.enable(fid, blf.ROTATION)
            blf.rotation(fid, angle)
        for character, advance in positions:
            position = p+tangent*advance
            blf.position(fid, position.x, position.y, 0)
            blf.draw(fid, character)
    finally:
        blf.disable(fid, blf.ROTATION)
    return width, height


def axis_color(c, cfg, axis):
    if not cfg.axis_colors:
        return cfg.text_color
    if cfg.theme_axis_colors:
        rgb = getattr(c.preferences.themes[0].user_interface, 'axis_'+'xyz'[axis])
        return (*rgb, cfg.text_color[3])
    return (cfg.x_color, cfg.y_color, cfg.z_color)[axis]


def record_error(tag):
    import traceback
    if tag not in errors:errors.add(tag);traceback.print_exc()


def preview_only(c):
    # Explicit dimension pins and a held dimension peek retain priority.
    s=config.session(c,False)
    return s is None or not (s.settings.dimension_pin or s.key in peeks)


def draw_world():
    global last_ms
    started=time.perf_counter();previous_blend=gpu.state.blend_get();previous_width=gpu.state.line_width_get()
    try:
        active=preview.current(bpy.context,suppressed)
        if active:
            preview.world(bpy.context,*active)
            if preview_only(bpy.context):return
        item=frame()
        if not item:return
        from . import occlusion
        c,session,cfg,data,peek=item
        if (c.mode=='EDIT_MESH' and cfg.object_dimensions and data is not None
                and data.get('edit_edges')!=[] and (data.get('during_edit_active') is not False or peek)):
            # Sample editable coordinates in the same draw as viewport depth.
            # The activity timer's older edges can fall behind the moving surface.
            edges=measure.edit_edges(c,cfg,bool(activity.editing_operators(c.window)))
            if edges:occlusion.capture(c,cfg,edges,revision)
            else:occlusion.frames[occlusion.key(c)]={'mode':'THROUGH','edges':[]}
        gpu.state.blend_set('ALPHA');draw_elements(item,'world')
    except Exception:record_error('world')
    finally:
        gpu.state.blend_set(previous_blend);gpu.state.line_width_set(previous_width)
        last_ms=(time.perf_counter()-started)*1000


def bed_world(c,s,cfg,data,peek):
    if legacy_active:return
    bed=measure.plate(data,c.scene,cfg)
    if bed is None:return
    points=bed['points'];color=cfg.bed_fail if bed['fits'] is False else cfg.bed_ok;coords=[]
    # Retain the original plate's base rectangle and short upper corner markers.
    for a,b,axis in measure.EDGES:
        pa,pb=points[a],points[b]
        if not(a&4) and not(b&4):coords.extend([pa,pb])
        else:
            delta=pb-pa;coords.extend([pa,pa+delta*.1,pb,pb-delta*.1])
    gpu.state.blend_set('ALPHA');line(coords,color,cfg.line_width*c.preferences.system.ui_scale)
    bed_marker.draw(points,cfg,c.scene,font(cfg),line,color,cfg.line_width*c.preferences.system.ui_scale)


def dimensions(c, s, cfg, data, peek):
    if c.mode=='EDIT_MESH':
        from . import occlusion
        # POST_VIEW stores both coordinates and depth; consume that exact pair.
        # Preserve the explicit native-edge override that suppresses custom labels.
        if data.get('edit_edges') == []:return
        captured=occlusion.frames.get(occlusion.key(c),{})
        edges=captured.get('edges')
        if edges is None:edges=measure.edit_edges(c,cfg,bool(activity.editing_operators(c.window)))
        rv=c.region_data or c.space_data.region_3d
        occupied=[];ui=c.preferences.system.ui_scale
        for a,b,length in edges:
            segment=occlusion.visible_segment(c,a,b)
            if segment is None:continue
            a,b=segment
            point=layout.clipped_edge_midpoint(rv.perspective_matrix@a.to_4d(),rv.perspective_matrix@b.to_4d(),c.region.width,c.region.height)
            if point is None:continue
            label=measure.format_length(length,c.scene,cfg);tw,th=text_metrics(c,cfg,label)
            pa,pb=project(c,a),project(c,b)
            if pa is None or pb is None or (pb-pa).length<tw+12*ui:continue
            direction=(pb-pa).normalized();normal=Vector((-direction.y,direction.x))
            if normal.y<0:normal=-normal
            # Keep native visible-segment midpoint; use edge direction for upright placement.
            pos,angle,bounds=layout.label_placement(point-direction*tw,point+direction*tw,normal,tw,th,4*ui,True)
            if not layout.fits(bounds,c.region.width,c.region.height,cfg.clip_margin*ui):continue
            if any(layout.overlaps(bounds,b,3*ui) for b in occupied):continue
            occupied.append(bounds)
            # Contrast without an opaque box obscuring the modeling surface.
            fid=font(cfg)
            blf.enable(fid,blf.SHADOW)
            blf.shadow(fid,3,0.0,0.0,0.0,0.85)
            blf.shadow_offset(fid,1,-1)
            try:text(c,cfg,label,pos,cfg.text_color,angle)
            finally:blf.disable(fid,blf.SHADOW)
        return
    ui = c.preferences.system.ui_scale
    points = [project(c, p) for p in data['points']]
    # A partial near-plane projection is not a trustworthy silhouette.
    if any(p is None for p in points):
        return
    hull, outer = layout.outline(points, cfg.bracket_gap*ui)
    if not hull:
        return
    color = cfg.bed_ok if cfg.match_bed_style else cfg.wire_color
    width = (cfg.bed_line_width or cfg.line_width) if cfg.match_bed_style else cfg.line_width
    line(layout.corner_ticks(outer, cfg.tick_size*ui), color, width*ui)
    candidates = list(layout.silhouette_edges(points, measure.EDGES, hull, outer))
    values = measure.dimension_values(data, c.scene, cfg)
    occupied = []
    center = sum(hull, Vector((0, 0)))/len(hull)
    for axis in range(cfg.label_limit):
        label = ('XYZ'[axis]+' ' if cfg.axis_letters else '')+values[axis]
        tw, th = text_metrics(c, cfg, label)
        ranked = []
        key = (s.key, c.region.as_pointer(), axis)
        for a, b, ax, pa, pb, normal in candidates:
            if ax != axis or (pb-pa).length < max(30*ui, tw+cfg.tick_size*ui*2):
                continue
            position, angle, bounds = layout.label_placement(pa, pb, normal, tw, th, cfg.label_padding*ui, cfg.edge_text)
            if not layout.fits(bounds, c.region.width, c.region.height, cfg.clip_margin*ui):
                continue
            score = ((pa+pb)*.5-center).length
            if edge_choices.get(key) == (a, b):
                score += cfg.edge_stability*ui
            ranked.append((score, a, b, pa, pb, position, angle, bounds))
        for _, a, b, pa, pb, position, angle, bounds in sorted(ranked, key=lambda v:v[0], reverse=True):
            if any(layout.overlaps(bounds, q, 5*ui) for q in occupied):
                continue
            occupied.append(bounds)
            edge_choices[key] = (a, b)
            if cfg.full_edges:
                direction = (pb-pa).normalized()
                inset = min(cfg.tick_size*ui*1.8, (pb-pa).length*.2)
                line([pa+direction*inset, pb-direction*inset], color, width*ui)
            text(c, cfg, label, position, axis_color(c, cfg, axis), angle)
            break


def tooltip(c,s,cfg,data,peek):
    ui=c.preferences.system.ui_scale;rows=[]
    if cfg.show_name:rows.append((data['name'],''))
    values=measure.dimension_values(data,c.scene,cfg)
    rows.extend(('XYZ'[a],values[a]) for a in data.get('tooltip_axes',(0,1,2)))
    if cfg.show_scale and data['scale'] is not None and not peek.get('automatic'):rows.append(('Scale',' / '.join(f'{v:.3f}' for v in data['scale'])))
    if data['warning'] and data['warning']!='Editable base mesh':rows.append((data['warning'],''))
    height=(cfg.text_size+cfg.tooltip_spacing)*ui
    col=max(text_metrics(c,cfg,a)[0] for a,b in rows if b)+cfg.column_gap*ui
    width=max(text_metrics(c,cfg,a)[0] if not b else col+text_metrics(c,cfg,b)[0] for a,b in rows)
    x,y=peek['mouse'];x=max(10,min(x+cfg.cursor_offset*ui,c.region.width-width-12));y=max(height*len(rows)+12,min(y-cfg.cursor_offset*ui,c.region.height-20))
    for a,b in rows:
        text(c,cfg,a,Vector((x,y)),cfg.text_color)
        if b:text(c,cfg,b,Vector((x+col,y)),cfg.text_color)
        y-=height


def command_label(c,s,cfg,data,peek):
    row=commands.read(s.key)
    if not row:return
    ui=c.preferences.system.ui_scale
    title=(row['shortcut']+' · ' if row['shortcut'] else '')+row['label']
    rows=[title,row['status']+' · '+row['context']]
    if cfg.command_show_id and row['id']:rows.append(row['id'])
    height=(cfg.text_size+cfg.tooltip_spacing)*ui
    margin=max(cfg.clip_margin,20)*ui
    available=max(10,c.region.width-2*margin)
    # Keep long third-party labels inside the viewport; never change their IDs.
    for i,label in enumerate(rows):
        while len(label)>1 and text_metrics(c,cfg,label)[0]>available:label=label[:-2]+'…'
        rows[i]=label
    width=max(text_metrics(c,cfg,label)[0] for label in rows)
    x=margin if cfg.command_corner.endswith('LEFT') else c.region.width-margin-width
    y=margin+height*(len(rows)-1) if cfg.command_corner.startswith('BOTTOM') else c.region.height-margin-height
    for label in rows:
        text(c,cfg,label,Vector((x,y)),cfg.text_color);y-=height


def bed_label(c, s, cfg, data, peek):
    if legacy_active:
        return
    bed = measure.plate(data, c.scene, cfg)
    if not bed:
        return
    points = [project(c, bed['points'][i]) for i in (0, 1, 3, 2)]
    if any(p is None for p in points):
        return
    center = sum(points, Vector((0, 0)))/4
    label = (print_output_printer or cfg.bed_name or 'Print envelope')+'  '+' × '.join(f'{v:g}' for v in cfg.bed_dimensions)+' mm'
    tw, th = text_metrics(c, cfg, label)
    ui = c.preferences.system.ui_scale
    color=cfg.bed_fail if bed['fits'] is False else cfg.bed_ok
    key = (s.key, c.region.as_pointer(), 'bed')
    candidates = []
    for index, pa in enumerate(points):
        pb = points[(index+1) % 4]
        delta = pb-pa
        if delta.length < tw+20*ui:
            continue
        normal = Vector((delta.y, -delta.x)).normalized()
        mid = (pa+pb)*.5
        if normal.dot(mid-center) < 0:
            normal = -normal
        position, angle, bounds = layout.label_placement(pa, pb, normal, tw, th, cfg.label_padding*ui, True)
        if not layout.fits(bounds, c.region.width, c.region.height, cfg.clip_margin*ui):
            continue
        score = -mid.y+(cfg.edge_stability*ui if edge_choices.get(key) == index else 0)
        candidates.append((score, index, position, angle))
    if candidates:
        _, index, position, angle = max(candidates, key=lambda v:v[0])
        edge_choices[key] = index
        text(c, cfg, label, position, color, angle)


def draw_screen():
    previous_blend=gpu.state.blend_get();previous_width=gpu.state.line_width_get()
    try:
        active=preview.current(bpy.context,suppressed)
        if active:
            preview.screen(bpy.context,*active)
            if preview_only(bpy.context):return
        item=frame()
        if not item:return
        c,s,cfg,data,peek=item;gpu.state.blend_set('ALPHA')
        draw_elements(item,'screen')
        if data is None and c.mode=='OBJECT' and cfg.measurement_source=='MESH' and c.active_object and s.visible:
            text(c,cfg,'No mesh output',Vector((24,48)),cfg.text_color)
        if c.window_manager.nu3ds.diagnostics:text(c,cfg,f'Nu3ds draw {last_ms:.2f} ms · revision {revision}',Vector((20,24)),cfg.text_color)
    except Exception:record_error('screen')
    finally:gpu.state.blend_set(previous_blend);gpu.state.line_width_set(previous_width)


def housekeeping():
    from . import attention
    expired=[k for k,v in attention.focus.items() if time.monotonic()>=v]
    for k in expired:attention.focus.pop(k,None)
    if expired:config.redraw(context=bpy.context)
    global legacy_active,print_output_printer,printer_lookup_key
    legacy_active=False
    wm=bpy.context.window_manager
    if not wm:return .25
    preview.prune(wm)
    # Inspect preferences through RNA only, never import another extension.
    found_key=None;previous_printer=print_output_printer
    for entry in bpy.context.preferences.addons:
        if entry.module.endswith('.no3d_tools') or entry.module=='no3d_tools':
            prefs=entry.preferences;legacy_active=bool(getattr(prefs,'print_show_build_plate',False))
            found_key=(entry.module,prefs.as_pointer(),getattr(prefs,'print_printer',''),getattr(prefs,'print_slicer',''))
            if found_key!=printer_lookup_key:print_output_printer=printer_display_name(prefs)
            break
    if found_key is None:print_output_printer=''
    printer_lookup_key=found_key
    if previous_printer!=print_output_printer:config.redraw(context=bpy.context)
    live={f'{w.as_pointer()}:{a.as_pointer()}' for w in wm.windows for a in w.screen.areas if a.type=='VIEW_3D'}
    for key in list(peeks):
        if key not in live:peeks.pop(key,None)
    for key in list(cache):
        if key not in live:cache.pop(key,None)
    if hasattr(wm,'nu3ds'):
        typography.housekeeping(wm)
        for i in reversed(range(len(wm.nu3ds.sessions))):
            if wm.nu3ds.sessions[i].key not in live:wm.nu3ds.sessions.remove(i)
    return .25


def _measurement_handlers():
    h = bpy.app.handlers
    # Frame evaluation can publish geometry updates without a separate
    # depsgraph_update_post. Undo and redo can replace IDs wholesale.
    return ((h.depsgraph_update_post, invalidate), (h.frame_change_post, invalidate),
            (h.undo_post, invalidate), (h.redo_post, invalidate), (h.load_pre, reset))


def register():
    from . import attributes
    if not elements:
        register_element(Element('attribute_labels',('EDIT_MESH',),(),screen=attributes.draw))
        register_element(Element('print_bed',('OBJECT',),('bounds','units'),world=bed_world,screen=bed_label))
        register_element(Element('object_dimensions',('OBJECT','EDIT_MESH'),('bounds','units'),screen=dimensions))
        register_element(Element('dimension_tooltip',('OBJECT','EDIT_MESH'),('bounds','units','scale'),screen=tooltip,temporary=True))
        register_element(Element('command_feedback',(),(),screen=command_label))
    if not handlers:
        handlers.extend([bpy.types.SpaceView3D.draw_handler_add(draw_world,(),'WINDOW','POST_VIEW'),bpy.types.SpaceView3D.draw_handler_add(draw_screen,(),'WINDOW','POST_PIXEL')])
    for callbacks, fn in _measurement_handlers():
        if fn not in callbacks:callbacks.append(fn)
    measure.enable_bounds_cache(True)
    if not bpy.app.background and not bpy.app.timers.is_registered(housekeeping):bpy.app.timers.register(housekeeping,first_interval=.25,persistent=True)
    activity.register();commands.register()


def unregister():
    global print_output_printer,printer_lookup_key
    from . import attention
    attention.focus.clear()
    from . import occlusion
    occlusion.clear()
    activity.unregister();commands.unregister()
    reset()
    for h in handlers:bpy.types.SpaceView3D.draw_handler_remove(h,'WINDOW')
    handlers.clear()
    measure.enable_bounds_cache(False)
    for lst,fn in _measurement_handlers():
        if fn in lst:lst.remove(fn)
    if bpy.app.timers.is_registered(housekeeping):bpy.app.timers.unregister(housekeeping)
    for path in fonts:blf.unload(path)
    fonts.clear();glyph_layout.cache_clear();typography.clear();errors.clear();elements.clear()
    print_output_printer='';printer_lookup_key=None
    bed_marker.clear()
