"""Attribute display only; authoring belongs to No3d Modeling."""
import bpy,bmesh
from mathutils import Vector
PREFIX={"POINT":"pt","EDGE":"edg","FACE":"face"}
def sequence(bm,d):return {'POINT':bm.verts,'EDGE':bm.edges,'FACE':bm.faces}[d]

def editable(c):return c.mode=='EDIT_MESH' and c.active_object is not None and c.active_object.type=='MESH'

def current(c):
    a=c.object.data.attributes.active
    if not a or a.data_type not in {'BOOLEAN','FLOAT'} or a.domain not in PREFIX:raise ValueError('Choose a Boolean or Float point, edge, or face attribute')
    return a

class NU3DS_OT_attribute_labels(bpy.types.Operator):
    bl_idname='view3d.nu3ds_attribute_labels';bl_label='Attribute Labels'
    enable: bpy.props.BoolProperty(default=False,options={'SKIP_SAVE'})
    def execute(self,c):
        from . import config
        s=config.session(c)
        if s is None:return {'CANCELLED'}
        s.settings.attribute_labels=True if self.enable else not s.settings.attribute_labels
        if self.enable:s.visible=True
        if s.settings.attribute_labels:
            from . import attention
            attention.mark(c.window)
        return {'FINISHED'}

class NU3DS_OT_attribute_focus(bpy.types.Operator):
    bl_idname='view3d.nu3ds_attribute_focus';bl_label='Inspect Active Attribute'
    bl_options={'INTERNAL'}
    def execute(self,c):
        from . import attention,config
        attention.mark(c.window);config.redraw(context=c)
        return {'FINISHED'}

def draw(c,s,cfg,data,peek):
    if not editable(c):return
    from . import runtime
    try:a=current(c);name=a.name;d=a.domain;t=a.data_type
    except ValueError:return
    bm=bmesh.from_edit_mesh(c.object.data);seq=sequence(bm,d);seq.index_update();layer=(seq.layers.bool if t=='BOOLEAN' else seq.layers.float).get(name)
    if layer is None:return
    if cfg.attribute_limit==0:return
    runtime.text(c,cfg,name,Vector((20,c.region.height-45)),cfg.text_color)
    count=0
    for e in seq:
        if e.hide or not e.select:continue
        if t=='BOOLEAN' and not e[layer] and not cfg.attribute_false:continue
        co=e.co if d=='POINT' else ((e.verts[0].co+e.verts[1].co)/2 if d=='EDGE' else e.calc_center_median())
        p=runtime.project(c,c.object.matrix_world@co)
        if p is None:continue
        if t=='BOOLEAN' and e[layer]:
            # Membership is visible geometry; indices/value text is secondary.
            segments=[]
            if d=='POINT':
                for delta in (Vector((4,0)),Vector((0,4))):segments.extend((p-delta,p+delta))
            else:
                borders=[e] if d=='EDGE' else list(e.edges)
                for edge in borders:
                    pa,pb=[runtime.project(c,c.object.matrix_world@v.co) for v in edge.verts]
                    if pa is not None and pb is not None:segments.extend((pa,pb))
            runtime.line(segments,cfg.text_color,max(1,cfg.line_width))
        if t=='FLOAT' or cfg.attribute_indices or not e[layer]:
            label=(f'{e.index} · ' if cfg.attribute_indices else '')+(format(float(e[layer]),'.7g') if t=='FLOAT' else str(bool(e[layer])))
            runtime.text(c,cfg,label,p+Vector((8,8)),cfg.text_color)
        count+=1
        if count>=cfg.attribute_limit:break

CLASSES=(NU3DS_OT_attribute_labels,NU3DS_OT_attribute_focus,)
