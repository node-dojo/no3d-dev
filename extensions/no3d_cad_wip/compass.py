"""Blender-native Split Compass, shared by the pie and the repeatable popup."""
from dataclasses import dataclass

import bmesh
import bpy
from bpy.props import BoolProperty, StringProperty

from . import attributes as attr


@dataclass(frozen=True)
class Target:
    domain: str
    rows: tuple
    name: str
    kind: str
    count: int
    summary: str


def snapshot(c):
    """Take one snapshot for the native pie, with no persistent mesh references."""
    mesh = c.object.data
    try:
        d = attr.domain(c)
    except ValueError:
        return Target('', (), '', '', 0, 'Choose one selection mode')
    rows = tuple(attr.candidates(mesh, d))
    name = mesh.attributes.active.name if mesh.attributes.active else ''
    kind = dict(rows).get(name)
    if not kind:
        name = ''
    seq = attr.sequence(bmesh.from_edit_mesh(mesh), d)
    layer = attr.layers(seq, kind).get(name) if kind else None
    count = members = 0
    low = high = None
    for e in seq:
        if not e.select or e.hide:
            continue
        count += 1
        if layer is None:
            continue
        if kind == 'BOOLEAN':
            members += int(e[layer])
        else:
            v = e[layer]
            low = v if low is None else min(low, v)
            high = v if high is None else max(high, v)
    if not name:
        summary = 'Choose a row' if rows else 'Create below'
    elif kind == 'BOOLEAN':
        summary = f'{members} of {count} in mask'
    elif low is None:
        summary = 'No selection'
    else:
        summary = attr.number(low) if low == high else f'{low:.4g} to {high:.4g}'
    return Target(d, rows, name, kind, count, summary)


ICONS = {key:icon for key,_,_,icon,_ in attr.ROW_MODES}
DOMAIN_ICON = {'POINT':'VERTEXSEL', 'EDGE':'EDGESEL','FACE':'FACESEL'}


def available():
    try:
        bpy.ops.view3d.nu3ds_attribute_preview.get_rna_type()
        return True
    except (RuntimeError,AttributeError,KeyError):
        return False


def preview(action='FLASH'):
    try:
        return 'FINISHED' in bpy.ops.view3d.nu3ds_attribute_preview(action=action)
    except (RuntimeError,AttributeError,KeyError,TypeError):
        return False


def draft(c):
    return c.window_manager.no3d_attribute_inputs


class MESH_OT_no3d_compass_row(bpy.types.Operator):
    bl_idname = 'mesh.no3d_compass_row'
    bl_label = 'Attribute Row'
    name: StringProperty(options={'SKIP_SAVE'})
    combine: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def description(cls,c,props):
        if props.combine:
            return f'Use {props.name} for mesh selection. Option subtracts. Shift spans Boolean rows. The edit target stays active'
        return f'Edit {props.name} without changing mesh selection'

    @classmethod
    def poll(cls,c):
        return attr.editable(c)

    def invoke(self,c,event):
        return self.run(c,event.alt,event.shift and not event.oskey)

    def execute(self,c):
        return self.run(c,False,False)

    def run(self,c,alt,shift):
        d = draft(c)
        try:
            domain,kind,_ = attr.selection_target(c,self.name)
            mesh = c.object.data
            if not self.combine:
                mesh.attributes.active = mesh.attributes[self.name]
                d.membership = 'IN'
                preview()
            else:
                mode = 'SUBTRACT' if alt else d.combine
                if kind=='FLOAT':
                    bpy.ops.mesh.nu3ds_attribute_select('INVOKE_DEFAULT',True,mode=mode,attribute_name=self.name)
                    return {'FINISHED'}
                anchor = d.anchor if shift and d.anchor_owner==str(mesh.as_pointer()) and d.anchor_domain==domain else ''
                if anchor and (anchor,'BOOLEAN') not in attr.candidates(mesh,domain):
                    anchor = ''
                bpy.ops.mesh.nu3ds_attribute_select('EXEC_DEFAULT',True,attribute_name=self.name,
                                                   range_anchor=anchor,mode=mode,value=True)
                preview()
                if anchor:
                    return {'FINISHED'}
            if kind=='BOOLEAN':
                d.anchor,d.anchor_owner,d.anchor_domain = self.name,str(mesh.as_pointer()),domain
        except (ValueError,RuntimeError) as exc:
            self.report({'WARNING'},str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


def section(layout,width):
    col = layout.box().column(align=True)
    col.ui_units_x = width
    col.operator_context = 'INVOKE_DEFAULT'
    return col


def draw_rename(layout, name, *, compact=False):
    op = layout.operator('mesh.nu3ds_attribute_rename', text='' if compact else 'Rename…',
                         icon='GREASEPENCIL')
    op.attribute_name = name


def draw_rows(col,c,t):
    settings = draft(c)
    col.label(text=t.domain.title()+' attributes',icon=DOMAIN_ICON[t.domain])
    if not t.rows:
        col.label(text='Create a Boolean or Float below')
        return
    header = col.row(align=True)
    header.label(text='Row selection')
    header.prop(settings,'combine',expand=True,icon_only=True)
    col.separator(factor=.4)
    i = next((i for i,(name,_) in enumerate(t.rows) if name==t.name),0)
    first = max(0,min(i-2,len(t.rows)-5))
    for name,kind in t.rows[first:first+5]:
        row = col.row(align=True)
        op = row.operator('mesh.no3d_compass_row',text=name,depress=t.name==name,
                          icon='MOD_MASK' if kind=='BOOLEAN' else 'DOT')
        op.name = name
        op.combine = False
        draw_rename(row, name, compact=True)
        op = row.operator('mesh.no3d_compass_row',text='',icon=ICONS[settings.combine])
        op.name,op.combine = name,True
    label = f'All {len(t.rows)} attributes' if len(t.rows)>5 else 'Keep open'
    col.operator('view3d.no3d_compass_list',text=label,icon='LINENUMBERS_ON')


def draw_edit(col,c,t):
    col.label(text=t.name or 'Choose an attribute',icon='GREASEPENCIL')
    if t.summary:col.label(text=t.summary)
    if c.object.data.users>1:
        col.label(text=f'Shared by {c.object.data.users} objects',icon='LINKED')
    if t.name:
        draw_rename(col, t.name)
    actions = col.column(align=True)
    actions.enabled = bool(t.name and t.count)
    if t.kind=='BOOLEAN':
        for value,label,icon in ((True,'Assign to mask','ADD'),(False,'Remove from mask','REMOVE')):
            op = actions.operator('mesh.nu3ds_attribute_assign',text=label,icon=icon)
            op.value,op.scope = value,'SELECTED'
    else:
        actions.operator('mesh.nu3ds_attribute_assign',text='Set value…').scope='SELECTED'


def draw_select(col,c,t):
    settings = draft(c)
    col.label(text=f'Mesh selection   ·   {t.count} {t.domain.lower()}s',icon='RESTRICT_SELECT_OFF')
    col.enabled = bool(t.name)
    if t.kind=='BOOLEAN':
        col.row(align=True).prop(settings,'membership',expand=True)
    elif t.kind=='FLOAT':
        col.label(text='By value or range')
    row = col.row(align=True)
    for mode,label in (('REPLACE','Select only'),('ADD','Add'),('SUBTRACT','Deselect')):
        op = row.operator('mesh.nu3ds_attribute_select',text=label)
        op.mode = mode
        op.value = settings.membership=='IN'


def draw_create(col,c,t):
    col.label(text='Create from selection')
    row = col.row(align=True)
    for kind in ('BOOLEAN','FLOAT'):
        item = row.row(align=True)
        item.enabled = kind=='BOOLEAN' or t.count>0
        op = item.operator('mesh.nu3ds_attribute_new',text=kind.title(),icon='ADD')
        op.data_type,op.temporary_preview = kind,True
    if available():
        row = col.row(align=True)
        row.enabled = bool(t.name)
        row.operator('view3d.nu3ds_attribute_preview',text='Inspect',icon='HIDE_OFF').action='INSPECT'
        try:pinned=bpy.ops.view3d.nu3ds_unpin_attribute.poll()
        except (AttributeError,RuntimeError,KeyError):pinned=False
        if pinned:row.operator('view3d.nu3ds_unpin_attribute',text='Unpin',icon='UNPINNED')
        else:row.operator('view3d.nu3ds_attribute_preview',text='Pin',icon='PINNED').action='TOGGLE'


def draw_compass(layout,c):
    t = snapshot(c)
    pie = layout.menu_pie()
    if not t.domain:
        for mode,icon in zip(('VERT','EDGE','FACE'),DOMAIN_ICON.values()):
            pie.operator('mesh.select_mode',text=mode.title(),icon=icon).type=mode
        pie.label(text=t.summary)
        return
    draw_edit(section(pie,10),c,t)
    draw_rows(section(pie,13),c,t)
    draw_create(section(pie,12),c,t)
    draw_select(section(pie,13),c,t)


class NO3D_MODELING_MT_compass(bpy.types.Menu):
    bl_label = 'Attribute Authoring'

    def draw(self,c):
        draw_compass(self.layout,c)


class NO3D_MODELING_UL_compass(bpy.types.UIList):
    def filter_items(self,c,data,propname):
        names = {name for name,_ in attr.candidates(c.object.data,attr.domain(c))}
        flags = [self.bitflag_filter_item if item.name in names else 0 for item in getattr(data,propname)]
        if self.filter_name:
            match = bpy.types.UI_UL_list.filter_items_by_name(
                self.filter_name,self.bitflag_filter_item,getattr(data,propname),'name')
            flags = [a & b for a,b in zip(flags,match)]
        return flags,[]

    def draw_item(self,c,layout,data,item,icon,active_data,active_propname,index):
        row = layout.row(align=True)
        row.operator_context = 'INVOKE_DEFAULT'
        row.label(text=item.name,icon='MOD_MASK' if item.data_type=='BOOLEAN' else 'DOT')
        draw_rename(row, item.name, compact=True)
        op = row.operator('mesh.no3d_compass_row',text='',icon=ICONS[draft(c).combine])
        op.name,op.combine = item.name,True


class VIEW3D_OT_no3d_compass_list(bpy.types.Operator):
    bl_idname = 'view3d.no3d_compass_list'
    bl_label = 'Attribute Selection'
    bl_description = 'Browse the full list, change the active attribute and combine multiple selections'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls,c):
        return attr.editable(c) and sum(c.tool_settings.mesh_select_mode)==1

    def invoke(self,c,event):
        preview()
        return c.window_manager.invoke_popup(self,width=330)

    def execute(self,c):
        return {'FINISHED'}

    def draw(self,c):
        mesh = c.object.data
        col = self.layout.column(align=True)
        col.operator_context = 'INVOKE_DEFAULT'
        col.label(text=attr.domain(c).title()+' attributes',icon=DOMAIN_ICON[attr.domain(c)])
        col.row(align=True).prop(draft(c),'combine',expand=True)
        col.template_list('NO3D_MODELING_UL_compass','',mesh,'attributes',mesh.attributes,
                          'active_index',rows=7,maxrows=10)
        col.label(text='Pencil renames    ·    Shift range    ·    Option subtracts')
        try:a=attr.current(c)
        except ValueError:return
        if a.domain==attr.domain(c):
            count = {'POINT':mesh.total_vert_sel,'EDGE':mesh.total_edge_sel,'FACE':mesh.total_face_sel}[a.domain]
            draw_edit(col,c,Target(a.domain,(),a.name,a.data_type,count,f'{count} selected'))


CLASSES = (MESH_OT_no3d_compass_row,NO3D_MODELING_UL_compass,
           VIEW3D_OT_no3d_compass_list,NO3D_MODELING_MT_compass)
