"""Versioned settings and bookmark persistence. No scene or object pointers."""
import json
import os
from pathlib import Path
import tempfile
import uuid
import bpy
from bpy.props import BoolProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty, EnumProperty, PointerProperty, CollectionProperty

SCHEMA = 1
ELEMENTS = ('print_bed', 'object_dimensions', 'dimension_tooltip')

def redraw(self=None, context=None):
    wm = getattr(context, 'window_manager', None)
    if wm:
        for window in wm.windows:
            for area in window.screen.areas:
                if area.type == 'VIEW_3D': area.tag_redraw()

def font_path_update(self, context):
    self.font_variations='{}'
    redraw(context=context)

def axis_update(self, context):
    from . import typography
    typography.update_axis(self,context)

class NU3DS_FontAxis(bpy.types.PropertyGroup):
    owner: StringProperty()
    tag: StringProperty()
    label: StringProperty()
    minimum: FloatProperty()
    maximum: FloatProperty()
    default: FloatProperty()
    value: FloatProperty(name='Value',precision=3,update=axis_update)

class NU3DS_Settings(bpy.types.PropertyGroup):
    print_bed: BoolProperty(name='Print Bed Preview', default=False, update=redraw)
    object_dimensions: BoolProperty(name='Object Dimensions', default=True, update=redraw)
    dimension_tooltip: BoolProperty(name='Dimension Tooltip', default=True, update=redraw)
    command_feedback: BoolProperty(name='Command Feedback',description='Show observed command activity and optional shortcut lookup feedback',default=False,update=redraw)
    command_shortcuts: BoolProperty(name='Check shortcut bindings',description='Report candidates from standard viewport, mode and global maps; this does not prove execution or cover every tool/gizmo map',default=True,update=redraw)
    command_show_id: BoolProperty(name='Show operator identifier',default=False,update=redraw)
    command_hold: FloatProperty(name='Command hold (seconds)',default=1.5,min=.2,max=10,update=redraw)
    command_corner: EnumProperty(name='Command position',items=[('BOTTOM_LEFT','Bottom left',''),('BOTTOM_RIGHT','Bottom right',''),('TOP_LEFT','Top left',''),('TOP_RIGHT','Top right','')],default='BOTTOM_LEFT',update=redraw)
    command_text_size: IntProperty(name='Command text size (0 = shared)',default=0,min=0,max=32,update=redraw)
    measurement_source: EnumProperty(name='Measure',items=[('FINAL','Final Output','Mesh, curve control hulls, points and transformed instances'),('MESH','Mesh Only','Direct evaluated mesh component; excludes instances'),('ORIGINAL','Original Geometry','Before modifiers')],default='FINAL',update=redraw)
    dimension_visibility: EnumProperty(name='Dimension visibility',items=[('AUTO','Auto','Follow solid and wireframe X-Ray; In Front bypasses automatic occlusion'),('VISIBLE','Visible Only','Hide edge dimensions behind viewport depth'),('THROUGH','Through Geometry','Show eligible edge dimensions regardless of depth')],default='AUTO',update=redraw)
    smart_context: BoolProperty(name='Operation-aware information',default=True,update=redraw)
    attribute_pin: BoolProperty(name='Pin attribute information',default=False,update=redraw)
    dimension_pin: BoolProperty(name='Pin dimension information',default=False,update=redraw)
    attribute_indices: BoolProperty(name='Show element indices',default=False,update=redraw)
    attribute_false: BoolProperty(name='Show False values',default=False,update=redraw)
    attribute_limit: IntProperty(name='Attribute label limit',default=24,min=0,max=200,update=redraw)
    attribute_labels: BoolProperty(name="Attribute labels",default=False,update=redraw)
    dimensions_during_edits: BoolProperty(name='Dimensions During Edits',description='Reveal dimension context during editing operations, including unchanged values',default=False,update=redraw)
    edit_tooltip_axes: EnumProperty(name='Edit tooltip',items=[('CHANGED','Changed axes','Only dimensions changed by the operation'),('ALL','All XYZ','Full reference dimensions during the operation')],default='CHANGED',update=redraw)
    edit_edge_space: EnumProperty(name='Edge lengths',items=[('WORLD','World space','Include object scale, matching physical scene dimensions'),('LOCAL','Mesh space','Unscaled editable mesh lengths')],default='WORLD',update=redraw)
    edit_result_hold: FloatProperty(name='Result hold (seconds)',description='Briefly retain changed dimensions after confirmation; cancel hides immediately',default=.4,min=0,max=2,update=redraw)
    target: EnumProperty(name='Measure', items=[('ACTIVE','Active object','Object-axis bounds'),('SELECTION','Selection / World','Combined world-axis bounds')], default='ACTIVE', update=redraw)
    units: EnumProperty(name='Display units', items=[('SCENE','Scene','Follow scene units'),('MM','Millimeters',''),('CM','Centimeters',''),('M','Meters',''),('IN','Inches',''),('FT','Feet','')], default='SCENE', update=redraw)
    precision: IntProperty(name='Decimal places', default=2, min=0, max=6, update=redraw)
    show_scale: BoolProperty(name='Show scale in readout', default=False, update=redraw)
    show_name: BoolProperty(name='Show target heading', default=False, update=redraw)
    wire_color: FloatVectorProperty(name='Dimension wires', subtype='COLOR', size=4, default=(.2,.85,.3,.7), min=0,max=1,update=redraw)
    text_color: FloatVectorProperty(name='Text', subtype='COLOR', size=4, default=(.2,.85,.3,.9), min=0,max=1,update=redraw)
    x_color: FloatVectorProperty(name='X accent', subtype='COLOR', size=4, default=(.85,.38,.35,.9), min=0,max=1,update=redraw)
    y_color: FloatVectorProperty(name='Y accent', subtype='COLOR', size=4, default=(.4,.8,.48,.9), min=0,max=1,update=redraw)
    z_color: FloatVectorProperty(name='Z accent', subtype='COLOR', size=4, default=(.4,.6,.95,.9), min=0,max=1,update=redraw)
    axis_colors: BoolProperty(name='Axis label accents', default=True, update=redraw)
    bed_ok: FloatVectorProperty(name='Bed fits', subtype='COLOR', size=4, default=(.2,.85,.3,.7),min=0,max=1,update=redraw)
    bed_fail: FloatVectorProperty(name='Bed exceeded', subtype='COLOR', size=4, default=(.85,.2,.2,.7),min=0,max=1,update=redraw)
    line_width: FloatProperty(name='Line width (px)', default=4.03,min=.5,max=6,update=redraw)
    bracket_gap: FloatProperty(name='Bracket clearance (px)',default=10,min=0,max=80,update=redraw)
    match_bed_style: BoolProperty(name='Match build plate wires',default=True,update=redraw)
    theme_axis_colors: BoolProperty(name='Use theme axis colors',default=True,update=redraw)
    axis_letters: BoolProperty(name='Axis letters on dimensions',default=True,update=redraw)
    font_weight: EnumProperty(name='Doto weight',items=[(str(n),str(n),'Fully rounded Doto') for n in range(100,901,100)],default='900',update=redraw)
    tracking: FloatProperty(name='Character spacing',description='Glyph advance multiplier; 1.2 means 120 percent of normal spacing',default=1.14,min=.8,max=2,update=redraw)
    tick_size: FloatProperty(name='Corner ticks (px)',default=22.19,min=2,max=40,update=redraw)
    full_edges: BoolProperty(name='Dimension spans',default=True,update=redraw)
    text_size: IntProperty(name='Text size (px)',default=18,min=8,max=32,update=redraw)
    bed_line_width: FloatProperty(name='Bed line width (0 = shared)',default=0,min=0,max=6,update=redraw)
    bed_text_size: IntProperty(name='Bed text size (0 = shared)',default=0,min=0,max=32,update=redraw)
    dimensions_text_size: IntProperty(name='Dimensions text size (0 = shared)',default=0,min=0,max=32,update=redraw)
    tooltip_text_size: IntProperty(name='Tooltip text size (0 = shared)',default=0,min=0,max=32,update=redraw)
    clip_margin: IntProperty(name='Viewport margin (px)',default=8,min=0,max=100,update=redraw)
    edge_stability: FloatProperty(name='Edge stability (px)',default=30,min=0,max=200,update=redraw)
    label_limit: IntProperty(name='Maximum axis labels',default=3,min=0,max=3,update=redraw)
    font_variations: StringProperty(name='Font axis values',default='{}',update=redraw)
    font_path: StringProperty(name='Font file',subtype='FILE_PATH',update=font_path_update)
    label_padding: FloatProperty(name='Label spacing (px)',default=12,min=2,max=50,update=redraw)
    label_backing: FloatProperty(name='Text backing opacity',default=0,min=0,max=.9,update=redraw)
    edge_text: BoolProperty(name='Align labels to edges',default=True,update=redraw)
    cursor_offset: IntProperty(name='Cursor offset (px)',default=22,min=8,max=100,update=redraw)
    tooltip_spacing: IntProperty(name='Tooltip row spacing (px)',default=6,min=0,max=30,update=redraw)
    column_gap: IntProperty(name='Tooltip column gap (px)',default=25,min=8,max=100,update=redraw)
    bed_dimensions: FloatVectorProperty(name='Print envelope (mm)',size=3,default=(256,256,256),min=.1,max=10000,update=redraw)
    bed_name: StringProperty(name='Fallback printer label',description='Used when no printer is specified in NO3D Tools Print Output',default='Print envelope',update=redraw)
    bed_at_origin: BoolProperty(name='Plate at Scene Origin',description='Keep the plate centered on world X/Y zero with its surface at Z zero, independent of selection',default=False,update=redraw)
    overlay_order: EnumProperty(name='Draw order',items=[('BED_FIRST','Bed → Dimensions',''),('DIMENSIONS_FIRST','Dimensions → Bed','')],default='BED_FIRST',update=redraw)

class NU3DS_Session(bpy.types.PropertyGroup):
    key: StringProperty()
    settings: PointerProperty(type=NU3DS_Settings)
    visible: BoolProperty(default=False,update=redraw)
    state_id: StringProperty()
    extras: StringProperty(default='{}')
    font_controls: CollectionProperty(type=NU3DS_FontAxis)
    font_controls_key: StringProperty()
    font_syncing: BoolProperty(default=False)
    font_error: StringProperty()

class NU3DS_Bookmark(bpy.types.PropertyGroup):
    state_id: StringProperty()
    label: StringProperty()
    config_json: StringProperty()
    pinned: BoolProperty(default=True)


_viewport_items=[]
_viewport_ids={}
def viewport_choices(self,context):
    global _viewport_items
    rows=[('NONE','Choose a 3D View','No viewport selected',0)]
    if context:
        for wi,w in enumerate(context.window_manager.windows,1):
            for ai,a in enumerate(w.screen.areas,1):
                if a.type=='VIEW_3D':
                    key=f'{w.as_pointer()}:{a.as_pointer()}'
                    if key not in _viewport_ids:_viewport_ids[key]=len(_viewport_ids)+1
                    rows.append((key,f'{w.workspace.name} · Window {wi} / View {ai}','Edit this viewport working state',_viewport_ids[key]))
    present={row[0] for row in rows}
    rows.extend((key,"Closed viewport — choose another","Target unavailable",number) for key,number in _viewport_ids.items() if key not in present)
    _viewport_items=rows
    return _viewport_items

def live_viewport_keys(context):
    return {f'{w.as_pointer()}:{a.as_pointer()}' for w in context.window_manager.windows for a in w.screen.areas if a.type=='VIEW_3D'}

class NU3DS_Runtime(bpy.types.PropertyGroup):
    preferences_target: EnumProperty(name="Editing viewport",items=viewport_choices,options={"SKIP_SAVE"})
    sessions: CollectionProperty(type=NU3DS_Session)
    bookmarks: CollectionProperty(type=NU3DS_Bookmark)
    index: IntProperty(default=0)
    loaded: BoolProperty(default=False)
    error: StringProperty()
    developer: BoolProperty(name='Authoring controls',default=True)
    diagnostics: BoolProperty(name='Layout diagnostics',default=False,update=redraw)
    previous_workspace: StringProperty()
    trash_json: StringProperty(default='[]')

CLASSES=(NU3DS_FontAxis,NU3DS_Settings,NU3DS_Session,NU3DS_Bookmark,NU3DS_Runtime)

def fields():
    return tuple(NU3DS_Settings.__annotations__)

def encode(settings, extras=None):
    result=dict(extras or {})
    for key in fields():
        value=getattr(settings,key)
        if key=='font_variations':
            result[key]=json.loads(value);continue
        result[key]=list(value) if hasattr(value,'to_list') or type(value).__name__=='bpy_prop_array' else value
    if settings.font_path:
        result['font_identity']={'file_name':Path(settings.font_path).name,'fallback':'Blender default'}
    else:
        result['font_identity']={'family':'Doto','axes':{'wght':int(settings.font_weight),'ROND':100,**json.loads(settings.font_variations)},'bundled':True,'fallback':'Blender default'}
    return result

def apply(settings, values):
    # Validate on a disposable RNA settings instance before a caller applies to
    # live state; unknown values remain in extras for export/round-trip use.
    # Apply variations last because choosing a new font resets its axis values.
    for key in sorted(fields(),key=lambda k:k=='font_variations'):
        if key in values:
            value=values[key]
            if key=='font_variations':
                if not isinstance(value,dict):raise ValueError('Font variations must be an axis/value map')
                import math
                if any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in value.values()):raise ValueError('Invalid font axis value')
                value=json.dumps(value,sort_keys=True)
            setattr(settings,key,value)

def library_path():
    override=os.environ.get('NO3D_NU3DS_LIBRARY')
    if override:return Path(override)
    return Path(bpy.utils.user_resource('CONFIG'))/'no3d_nu3ds_dev'/'bookmarks.json'

def defaults():
    return [dict(id='starter-measure',label='Measure',pinned=True,config={'object_dimensions':True,'print_bed':False}),
            dict(id='starter-print',label='Print',pinned=True,config={'object_dimensions':False,'print_bed':True}),
            dict(id='starter-both',label='Print + Measure',pinned=True,config={'object_dimensions':True,'print_bed':True})]

def validate_document(document):
    if not isinstance(document,dict) or document.get('schema')!=SCHEMA:raise ValueError('Unsupported Nu3ds configuration version')
    rows=document.get('states')
    if not isinstance(rows,list):raise ValueError('States must be a list')
    ids=set()
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id'] or row['id'] in ids:raise ValueError('Each state needs a unique stable ID')
        if not isinstance(row.get('label'),str) or not isinstance(row.get('config'),dict):raise ValueError('Invalid state label or configuration')
        ids.add(row['id'])
    return rows

def populate(runtime,rows):
    runtime.bookmarks.clear()
    for row in rows:
        b=runtime.bookmarks.add();b.state_id=row['id'];b.label=row['label'];b.pinned=bool(row.get('pinned',True));b.config_json=json.dumps(row['config'])

def ensure(context):
    r=context.window_manager.nu3ds
    if not r.loaded:
        r.loaded=True
        try:
            p=library_path();doc=json.loads(p.read_text()) if p.exists() else {'schema':SCHEMA,'states':defaults()}
            populate(r,validate_document(doc));r.trash_json=json.dumps(doc.get('trash',[]))
        except Exception as e:
            r.error='Bookmark library could not be loaded: '+str(e)
            populate(r,defaults())
    return r

def session(context,create=True):
    if not context.area or not context.window:return None
    r=ensure(context) if create else context.window_manager.nu3ds
    if context.area.type=='VIEW_3D':key=f'{context.window.as_pointer()}:{context.area.as_pointer()}'
    elif context.area.type=='PREFERENCES':
        key=r.preferences_target
        if key not in live_viewport_keys(context):return None
    else:return None
    result=next((s for s in r.sessions if s.key==key),None)
    if result is None and create:result=r.sessions.add();result.key=key
    return result

def document(r):
    return {'schema':SCHEMA,'states':[{'id':b.state_id,'label':b.label,'pinned':b.pinned,'config':json.loads(b.config_json)} for b in r.bookmarks],'trash':json.loads(r.trash_json)}

def save(r):
    if r.error:raise ValueError(r.error+'; fix or recover the library before saving')
    p=library_path();p.parent.mkdir(parents=True,exist_ok=True)
    payload=json.dumps(document(r),indent=2)
    if p.exists(): (p.parent/(p.name+'.previous')).write_bytes(p.read_bytes())
    fd,name=tempfile.mkstemp(prefix='.nu3ds-',dir=p.parent)
    try:
        with os.fdopen(fd,'w') as f:f.write(payload);f.flush();os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name):os.unlink(name)

def new_id():return str(uuid.uuid4())
