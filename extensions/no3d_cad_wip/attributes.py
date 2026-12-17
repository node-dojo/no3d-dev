"""Mesh-owned Boolean and Float attribute authoring and reusable field collection."""
import bpy
import bmesh
from bpy.app.handlers import persistent
from bpy.props import StringProperty, BoolProperty, EnumProperty, FloatProperty, PointerProperty
from mathutils import Vector
from . import contexts

PREFIX={'POINT':'pt','EDGE':'edg','FACE':'face'}
TYPES={'BOOLEAN':'NodeSocketBool','FLOAT':'NodeSocketFloat'}
# Native Named Attribute types, plus storage formats with native field readers.
NAMED_ATTRIBUTE_TYPES = {t: t for t in (
    'BOOLEAN', 'FLOAT', 'INT', 'FLOAT_VECTOR', 'FLOAT_COLOR', 'QUATERNION', 'FLOAT4X4',
)}
NAMED_ATTRIBUTE_TYPES.update(INT8='INT', FLOAT2='FLOAT_VECTOR', BYTE_COLOR='FLOAT_COLOR')
ROW_MODES=[('ADD','Add','Add members','ADD',0),
        ('SUBTRACT','Deselect','Deselect members','REMOVE',1),('INTERSECT','Intersect','Keep selected members','SELECT_INTERSECT',2),
        ('REPLACE','Only','Select only members','SELECT_SET',3)]
SCOPES=[('SELECTED','Selected elements','Visible elements retained from the last Edit Mode selection'),('ALL','All elements','Every element on this attribute domain, including hidden elements')]

def layers(seq,t):return seq.layers.bool if t=='BOOLEAN' else seq.layers.float

def number(value):return format(float(value),'.7g')

class NO3D_MODELING_AttributeInputs(bpy.types.PropertyGroup):
    combine:EnumProperty(name='Row selection',items=ROW_MODES,options={'SKIP_SAVE'})
    anchor:StringProperty(options={'SKIP_SAVE'})
    anchor_owner:StringProperty(options={'SKIP_SAVE'})
    anchor_domain:StringProperty(options={'SKIP_SAVE'})
    membership:EnumProperty(name='Match',items=[('IN','Members','Elements in this mask'),('OUT','Non-members','Elements outside this mask')])
    scope:EnumProperty(name='Apply to',items=SCOPES,default='SELECTED')
    value:FloatProperty(name='Value',default=1.0,precision=4)
    match:EnumProperty(name='Match',items=[('VALUE','Value','Match within tolerance'),('RANGE','Range','Match inclusive minimum and maximum')])
    tolerance:FloatProperty(name='Tolerance',default=0.00001,min=0.0,precision=6)
    minimum:FloatProperty(name='Minimum',default=0.0,precision=4)
    maximum:FloatProperty(name='Maximum',default=1.0,precision=4)

@persistent
def sync_collection_types(_unused):
    """Edit-mesh undo does not restore node trees. Reconcile managed types only."""
    seen=set()
    for mesh in bpy.data.meshes:
        group=getattr(mesh,'nu3ds_attribute_group',None)
        if not group or group.library or group.as_pointer() in seen:continue
        owner=group.get('_no3d_attrs_owner')
        if isinstance(owner,bpy.types.Object) and owner.type=='MESH' and owner.data!=mesh:continue
        seen.add(group.as_pointer())
        for reader in group.nodes:
            if reader.bl_idname!='GeometryNodeInputNamedAttribute':continue
            name=reader.get('_nu3ds_attribute');attribute=mesh.attributes.get(name) if name else None
            if attribute is None or attribute.data_type not in TYPES:continue
            socket=next((x for x in group.interface.items_tree if x.item_type=='SOCKET' and x.identifier==reader.get('_nu3ds_socket')),None)
            if socket and socket.socket_type!=TYPES[attribute.data_type]:socket.socket_type=TYPES[attribute.data_type]
            if reader.data_type!=attribute.data_type:reader.data_type=attribute.data_type

def register_properties():
    bpy.types.WindowManager.no3d_attribute_inputs=PointerProperty(type=NO3D_MODELING_AttributeInputs)
    for handlers in (bpy.app.handlers.undo_post,bpy.app.handlers.redo_post):
        if sync_collection_types not in handlers:handlers.append(sync_collection_types)

def unregister_properties():
    for handlers in (bpy.app.handlers.undo_post,bpy.app.handlers.redo_post):
        if sync_collection_types in handlers:handlers.remove(sync_collection_types)
    if hasattr(bpy.types.WindowManager,'no3d_attribute_inputs'):del bpy.types.WindowManager.no3d_attribute_inputs


def domain(c):
    modes=c.tool_settings.mesh_select_mode
    if sum(modes)!=1:raise ValueError('Choose one selection mode: vertex, edge, or face')
    return ('POINT','EDGE','FACE')[list(modes).index(True)]

def sequence(bm,d):return {'POINT':bm.verts,'EDGE':bm.edges,'FACE':bm.faces}[d]

def has_mesh(c):return c.active_object is not None and c.active_object.type=='MESH'

def editable(c):return has_mesh(c) and c.mode=='EDIT_MESH'

def writable(c):return has_mesh(c) and c.mode in {'OBJECT','EDIT_MESH'} and c.active_object.data.is_editable

def mesh_elements(mesh,d):return {'POINT':mesh.vertices,'EDGE':mesh.edges,'FACE':mesh.polygons}[d]

def object_targets(mesh,d,scope='SELECTED'):
    return [e.index for e in mesh_elements(mesh,d) if scope=='ALL' or (e.select and not e.hide)]


def current(c):
    a=c.object.data.attributes.active
    if not a or a.data_type not in TYPES or a.domain not in PREFIX:raise ValueError('Choose a Boolean or Float point, edge, or face attribute')
    if a.name.startswith('.') or getattr(a,'is_required',False):raise ValueError('Protected attribute is read-only')
    return a

def next_name(mesh,d):
    key='_nu3ds_counter_'+d
    n=int(mesh.get(key,0))+1
    while f'{PREFIX[d]}.{n:03d}' in mesh.attributes:n+=1
    mesh[key]=n
    return f'{PREFIX[d]}.{n:03d}'

# User-approved exception: generated collection nodes have semantic labels;
# native readers inside keep Blender-generated names and blank labels.
ATTRIBUTE_COLLECTION_COLOR=(154/255,101/255,155/255)  # #9A659B

def collection_identity(obj,group):
    owner=group.get('_no3d_attrs_owner')
    if not isinstance(owner,bpy.types.Object):
        # Recover a legacy owner's identity before considering the invoking mesh user.
        owner=next((o for o in bpy.data.objects if o.type=='MESH' and o.data==obj.data and group.name in {'Object Attributes — '+o.name,'Attbs.'+o.name,'Attrs.'+o.name}),obj)
        group['_no3d_attrs_owner']=owner
    previous=group.get('_no3d_attrs_generated_name','')
    if group.name in {'Attbs. {Object Name}','Attbs.{Object Name}','Attrs. {Object Name}'} or group.name==previous or group.name in {'Object Attributes — '+owner.name,'Attbs.'+owner.name,'Attrs.'+owner.name}:
        group.name='Attrs.'+owner.name
        group['_no3d_attrs_generated_name']=group.name
    return owner.name+"’s Attributes"

def style_collection_node(node,obj):
    label=collection_identity(obj,node.node_tree)
    previous=node.get('_no3d_attrs_generated_label','')
    if not node.label or node.label==previous or node.label in {"Object Name's Attributes","Object Name’s Attributes"}:
        node.label=label;node['_no3d_attrs_generated_label']=label
    previous_color=node.get('_no3d_attrs_generated_color')
    if not node.use_custom_color or (previous_color is not None and all(abs(a-b)<1e-5 for a,b in zip(node.color,previous_color))):
        node.use_custom_color=True;node.color=ATTRIBUTE_COLLECTION_COLOR
        node['_no3d_attrs_generated_color']=list(ATTRIBUTE_COLLECTION_COLOR)

def publish(obj,name):
    mesh=obj.data;group=mesh.nu3ds_attribute_group
    if group is None:
        group=bpy.data.node_groups.new('Attrs.'+obj.name,'GeometryNodeTree')
        group['_no3d_attrs_generated_name']=group.name
        mesh.nu3ds_attribute_group=group
    collection_identity(obj,group)
    reader=next((n for n in group.nodes if n.bl_idname=='GeometryNodeInputNamedAttribute' and n.get('_nu3ds_attribute')==name),None)
    attribute=mesh.attributes.get(name)
    if attribute is None or attribute.data_type not in TYPES:raise ValueError('Attribute unavailable or unsupported')
    t=attribute.data_type
    output=next((n for n in group.nodes if n.bl_idname=='NodeGroupOutput' and n.is_active_output),None)
    if output is None:output=group.nodes.new('NodeGroupOutput');output.location=(360,0)
    socket=next((x for x in group.interface.items_tree if x.item_type=='SOCKET' and reader and x.identifier==reader.get('_nu3ds_socket')),None)
    if socket is None:socket=group.interface.new_socket(name=name,in_out='OUTPUT',socket_type=TYPES[t])
    # Mutating the interface type in place keeps identifiers and external wires.
    if socket.socket_type!=TYPES[t]:socket.socket_type=TYPES[t]
    if reader is None:
        reader=group.nodes.new('GeometryNodeInputNamedAttribute')
        reader.location=(0,-190*(sum(n.bl_idname=='GeometryNodeInputNamedAttribute' for n in group.nodes)-1))
    reader.data_type=t
    reader.inputs['Name'].default_value=name
    reader['_nu3ds_attribute']=name;reader['_nu3ds_socket']=socket.identifier
    if not any(link.from_socket==reader.outputs['Attribute'] and link.to_socket==output.inputs[socket.identifier] for link in group.links):
        group.links.new(reader.outputs['Attribute'],output.inputs[socket.identifier])
    return group

def finish(c):
    if c.object.data.is_editmode:bmesh.update_edit_mesh(c.object.data,loop_triangles=False,destructive=False)
    else:c.object.data.update()
    if c.screen:
        for area in c.screen.areas:area.tag_redraw()

class MeshAction:
    bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,c):return writable(c)
    def execute(self,c):
        try:self.run(c)
        except (ValueError,RuntimeError) as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        try:bpy.ops.view3d.nu3ds_attribute_focus()
        except (AttributeError,RuntimeError,KeyError):pass
        return {'FINISHED'}

class NU3DS_OT_attribute_new(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_new';bl_label='New Attribute from Selection'
    bl_description='Create and publish a Boolean mask or Float value from the active mesh selection'
    @classmethod
    def poll(cls,c):return editable(c) and writable(c)
    data_type:EnumProperty(name='Type',items=[('BOOLEAN','Boolean','Selection mask'),('FLOAT','Float','Numeric values')],default='BOOLEAN')
    temporary_preview:BoolProperty(options={'HIDDEN','SKIP_SAVE'})
    float_value:FloatProperty(name='Initial Value',default=1.0,precision=4)
    def run(self,c):
        d=domain(c);mesh=c.object.data;bm=bmesh.from_edit_mesh(mesh);seq=sequence(bm,d)
        # A Boolean with no selected elements is a usable all-False mask.
        if self.data_type == 'FLOAT' and not any(e.select and not e.hide for e in seq):
            raise ValueError('Select at least one element')
        if mesh.library:raise ValueError('Linked mesh data is read-only')
        name=next_name(mesh,d);layer=layers(seq,self.data_type).new(name)
        for e in seq:e[layer]=(self.float_value if self.data_type=='FLOAT' else True) if e.select and not e.hide else 0
        finish(c);mesh.attributes.active=mesh.attributes[name];publish(c.object,name)
        # Request display through a public operator; HUD remains optional.
        try:
            labels = bpy.ops.view3d.nu3ds_attribute_labels
            # Earlier HUD releases only support toggling. Do not switch labels off.
            if not self.temporary_preview and 'enable' in labels.get_rna_type().properties:
                labels(enable=True)
        except (AttributeError,RuntimeError,KeyError):pass
        if self.temporary_preview:
            try:bpy.ops.view3d.nu3ds_attribute_preview(action='FLASH')
            except (AttributeError,RuntimeError,KeyError,TypeError):pass
        self.report({'INFO'},name+' assigned and published')

class NU3DS_OT_attribute_assign(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_assign';bl_label='Assign Active Attribute'
    scope:EnumProperty(name='Apply to',items=SCOPES,default='SELECTED')
    value:BoolProperty(name='Value',default=True)
    float_value:FloatProperty(name='Value',default=1.0,precision=4)
    def invoke(self,c,event):
        try:t=current(c).data_type
        except ValueError as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        if not self.properties.is_property_set('scope'):self.scope=c.window_manager.no3d_attribute_inputs.scope if c.mode=='OBJECT' else 'SELECTED'
        if t=='FLOAT' or c.mode=='OBJECT':
            if not self.properties.is_property_set('float_value'):self.float_value=c.window_manager.no3d_attribute_inputs.value
            return c.window_manager.invoke_props_dialog(self)
        return self.execute(c)
    def draw(self,c):
        if c.mode=='OBJECT':self.layout.prop(self,'scope')
        self.layout.prop(self,'float_value' if current(c).data_type=='FLOAT' else 'value')
    def run(self,c):
        a=current(c);name=a.name;d=a.domain;t=a.data_type
        if c.mode=='OBJECT':
            mesh=c.object.data;indices=object_targets(mesh,d,self.scope)
            if not indices:raise ValueError('No remembered mesh elements selected; select elements in Edit Mode or choose All elements')
            value=self.float_value if t=='FLOAT' else self.value
            for index in indices:mesh.attributes[name].data[index].value=value
            publish(c.object,name);finish(c);return
        if self.scope!='SELECTED':raise ValueError('All elements scope is available in Object Mode; Edit Mode uses visible selection')
        if domain(c)!=d:raise ValueError('Selection mode must match the attribute domain')
        seq=sequence(bmesh.from_edit_mesh(c.object.data),d);layer=layers(seq,t).get(name)
        if layer is None:raise ValueError('Attribute is unavailable in the editable mesh')
        chosen=[e for e in seq if e.select and not e.hide]
        if not chosen:raise ValueError('Select at least one element')
        for e in chosen:e[layer]=self.float_value if t=='FLOAT' else self.value
        publish(c.object,name);finish(c)

def candidates(mesh, d):
    """Plain descriptors remain usable when Blender refreshes Attribute RNA."""
    return [(a.name, a.data_type) for a in mesh.attributes
            if a.domain == d and a.data_type in TYPES and not a.name.startswith('.')
            and not a.is_required and not getattr(a, 'is_internal', False)]


def selection_target(c, name, anchor=''):
    d = domain(c)
    mesh = c.object.data
    if not name:
        name = current(c).name
    rows = candidates(mesh, d)
    kind = dict(rows).get(name)
    if not kind:
        raise ValueError('Choose an attribute in the active selection mode')
    if not anchor:
        return d, kind, [name]
    masks = [n for n, t in rows if t == 'BOOLEAN']
    if anchor not in masks or name not in masks:
        raise ValueError('Select two Boolean masks in this domain')
    lo, hi = sorted((masks.index(anchor), masks.index(name)))
    return d, kind, masks[lo:hi+1]


class NU3DS_OT_attribute_select(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_select';bl_label='Select by Attribute'
    attribute_name:StringProperty(options={'HIDDEN','SKIP_SAVE'})
    range_anchor:StringProperty(options={'HIDDEN','SKIP_SAVE'})
    @classmethod
    def poll(cls,c):return editable(c)
    value:BoolProperty(name='Match',default=True)
    float_value:FloatProperty(name='Value',default=1.0,precision=4)
    match:EnumProperty(name='Match',items=[('VALUE','Value','Match within tolerance'),('RANGE','Range','Inclusive limits')])
    tolerance:FloatProperty(name='Tolerance',default=0.00001,min=0.0,precision=6)
    minimum:FloatProperty(name='Minimum',default=0.0,precision=4)
    maximum:FloatProperty(name='Maximum',default=1.0,precision=4)
    def invoke(self,c,event):
        try:_,t,_=selection_target(c,self.attribute_name,self.range_anchor)
        except ValueError as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        if t=='FLOAT':
            draft=c.window_manager.no3d_attribute_inputs
            for key in ('match','tolerance','minimum','maximum'):
                if not self.properties.is_property_set(key):setattr(self,key,getattr(draft,key))
            if not self.properties.is_property_set('float_value'):self.float_value=draft.value
            return c.window_manager.invoke_props_dialog(self)
        return self.execute(c)
    def draw(self,c):
        self.layout.prop(self,'mode');self.layout.prop(self,'match')
        for key in (('float_value','tolerance') if self.match=='VALUE' else ('minimum','maximum')):self.layout.prop(self,key)
    mode:EnumProperty(name='Selection',items=[('REPLACE','Select only',''),('ADD','Add',''),
                                             ('SUBTRACT','Deselect',''),('INTERSECT','Intersect','')])
    def run(self,c):
        d, kind, names = selection_target(c, self.attribute_name, self.range_anchor)
        bm = bmesh.from_edit_mesh(c.object.data)
        seq = sequence(bm, d)
        sources = [layers(seq, kind).get(name) for name in names]
        if None in sources:
            raise ValueError('Attribute unavailable')
        if kind == 'FLOAT' and self.match == 'RANGE' and self.minimum > self.maximum:
            raise ValueError('Minimum must not exceed maximum')
        mode = self.mode
        if mode == 'REPLACE':
            bm.select_history.clear()
        for e in seq:
            if e.hide:
                continue
            if kind == 'BOOLEAN':
                hit = any(e[layer] for layer in sources) == self.value
            else:
                v = e[sources[0]]
                hit = (abs(v - self.float_value) <= self.tolerance if self.match == 'VALUE'
                       else self.minimum <= v <= self.maximum)
            if mode == 'REPLACE' or (mode == 'ADD' and hit):
                e.select = hit
            elif (mode == 'SUBTRACT' and hit) or (mode == 'INTERSECT' and not hit):
                e.select = False
        # Reconcile lower domains once. Deselecting each face recursively also
        # clears vertices shared by adjacent faces that should stay selected.
        bm.select_flush_mode()
        bm.select_history.validate()
        finish(c)

class NU3DS_OT_attribute_rename(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_rename';bl_label='Rename Attribute'
    @classmethod
    def description(cls,c,props):
        return f'Rename “{props.attribute_name}”' if props.attribute_name else 'Rename the active attribute'
    def draw(self,c):
        self.layout.activate_init=True
        self.layout.prop(self,'name',text='')
    name:StringProperty(name='Name')
    attribute_name:StringProperty(options={'HIDDEN'})
    def target(self,c):
        a=c.object.data.attributes.get(self.attribute_name) if self.attribute_name else current(c)
        if a is None:raise ValueError('This attribute no longer exists')
        if a.name.startswith('.') or getattr(a,'is_required',False):raise ValueError('Protected attribute is read-only')
        if a.data_type not in TYPES or a.domain not in PREFIX:raise ValueError('Choose a Boolean or Float point, edge, or face attribute')
        return a
    def invoke(self,c,event):
        try:
            a=self.target(c);self.name=a.name;self.attribute_name=a.name
        except ValueError as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        return c.window_manager.invoke_props_dialog(self)
    def run(self,c):
        a=self.target(c);old=a.name;new=self.name.strip();mesh=c.object.data
        if not new or new.startswith('.'):raise ValueError('Use a non-empty public attribute name')
        if new!=old and new in mesh.attributes:raise ValueError('That attribute name already exists')
        a.name=new;group=mesh.nu3ds_attribute_group
        new=a.name
        draft=c.window_manager.no3d_attribute_inputs
        if draft.anchor_owner==str(mesh.as_pointer()) and draft.anchor==old:
            draft.anchor=new
        if group:
            for n in group.nodes:
                if n.get('_nu3ds_attribute')==old:
                    n.inputs['Name'].default_value=new;n['_nu3ds_attribute']=new
                    for socket in group.interface.items_tree:
                        if socket.identifier==n.get('_nu3ds_socket'):socket.name=new
        finish(c)

def choices(self,c):
    # Keep strings alive for Blender's dynamic enum search.
    global _items
    _items=[(a.name,a.name+' · '+a.domain+' · '+a.data_type.title(),'') for a in c.object.data.attributes if a.data_type in TYPES and a.domain in PREFIX and not a.name.startswith('.') and not getattr(a,'is_required',False)] if has_mesh(c) else []
    return _items
_items=[]
class NU3DS_OT_attribute_find(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_find';bl_label='Find Attribute';bl_property='attribute'
    @classmethod
    def poll(cls,c):return has_mesh(c)
    attribute:EnumProperty(items=choices)
    def invoke(self,c,event):c.window_manager.invoke_search_popup(self);return {'FINISHED'}
    def run(self,c):
        a=c.object.data.attributes.get(self.attribute)
        if not a:raise ValueError('Attribute no longer exists')
        c.object.data.attributes.active=a
        bpy.ops.mesh.nu3ds_attribute_palette('INVOKE_DEFAULT')

class NU3DS_OT_attribute_palette(bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_palette';bl_label='Attribute Palette'
    @classmethod
    def poll(cls,c):return has_mesh(c)
    def invoke(self,c,event):
        try:bpy.ops.view3d.nu3ds_attribute_focus()
        except (AttributeError,RuntimeError,KeyError):pass
        return c.window_manager.invoke_popup(self,width=320)
    def execute(self,c):return {'FINISHED'}
    def draw(self,c):draw_controls(self.layout,c)

class NU3DS_OT_attribute_collection(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_collection';bl_label='Add Attribute Collection to Nodes'
    def run(self,c):
        group=c.object.data.nu3ds_attribute_group
        if not group:raise ValueError('Create or assign an attribute first')
        roots={m.node_group for m in c.object.modifiers if m.type=='NODES' and m.node_group}
        editors=[a for a in c.screen.areas if a.type=='NODE_EDITOR' and a.spaces.active.tree_type=='GeometryNodeTree' and a.spaces.active.node_tree in roots and a.spaces.active.edit_tree]
        if len(editors)!=1:raise ValueError('Show one Geometry Nodes editor for this object')
        area=editors[0];tree=area.spaces.active.edit_tree
        if tree==group:raise ValueError('Cannot insert the collection into itself')
        # Reuse an existing portal in this tree; do not scatter duplicates.
        node=next((n for n in tree.nodes if n.type=='GROUP' and n.node_tree==group),None)
        if node is None:
            node=tree.nodes.new('GeometryNodeGroup');node.node_tree=group
            region=next(r for r in area.regions if r.type=='WINDOW')
            node.location=region.view2d.region_to_view(region.width/2,region.height/2)
        style_collection_node(node,c.object)
        for n in tree.nodes:n.select=n==node
        tree.nodes.active=node;area.tag_redraw()


def named_attribute_target(context):
    if not has_mesh(context):
        raise ValueError('Select a mesh and an attribute in the Attribute Authoring list')
    if context.mode not in {'OBJECT', 'EDIT_MESH'}:
        raise ValueError('Use Object or Mesh Edit Mode to add a node')
    # The UIList is bound directly to this collection's active_index.
    attribute = context.active_object.data.attributes.active
    if attribute is None:
        raise ValueError('Select an attribute in the Attribute Authoring list')
    data_type = NAMED_ATTRIBUTE_TYPES.get(attribute.data_type)
    if data_type is None:
        raise ValueError('Named Attribute does not support this attribute storage type')
    area, region, tree = contexts.visible_geometry_node_editor(context)
    return attribute.name, data_type, area, region, tree


def tag_node_edit_for_mesh_undo(context):
    """Include the node-tree change in Blender 5.2's Edit Mode undo step.

    Edit-mesh undo alone does not store nodes. A transient ID requests Blender's
    internal pre-memfile snapshot, paired with the ordinary operator undo step.
    It leaves no datablock or source-mesh metadata and does not change modes.
    See the Object/Edit Mode undo regression before removing this workaround.
    """
    if context.mode == 'EDIT_MESH' and context.preferences.edit.use_global_undo:
        marker = bpy.data.node_groups.new('Attribute insertion undo checkpoint', 'GeometryNodeTree')
        bpy.data.node_groups.remove(marker)


class NO3D_MODELING_OT_add_named_attribute(bpy.types.Operator):
    bl_idname = 'mesh.no3d_modeling_add_named_attribute'
    bl_label = 'Add Named Attribute'
    bl_description = 'Add a Named Attribute node for the selected attribute to the open Geometry Nodes group'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        try:
            named_attribute_target(context)
        except ValueError as exc:
            cls.poll_message_set(str(exc))
            return False
        return True

    def execute(self, context):
        try:
            name, data_type, area, region, tree = named_attribute_target(context)
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        # Use the same current-edit-tree contract as Feature Tools. Viewport
        # buttons place the reader at the visible editor center, like Add Collection.
        if context.area == area:
            location = contexts.node_cursor_location(context)
        else:
            location = region.view2d.region_to_view(region.width / 2, region.height / 2)
        node = None
        try:
            node = tree.nodes.new('GeometryNodeInputNamedAttribute')
            node.data_type = data_type
            node.inputs['Name'].default_value = name
            node.location = location
            tag_node_edit_for_mesh_undo(context)
        except (ValueError, RuntimeError, TypeError) as exc:
            if node is not None:
                tree.nodes.remove(node)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        for other in tree.nodes:
            other.select = other == node
        tree.nodes.active = node
        tree.update_tag()
        area.tag_redraw()
        return {'FINISHED'}

def summarize(values,t):
    values=set(values)
    if not values:return '—'
    if len(values)>1:return 'Mixed'
    value=next(iter(values))
    return str(bool(value)) if t=='BOOLEAN' else number(value)

def selection_summary(c,name,d,type_name):
    if not has_mesh(c) or d not in PREFIX or type_name not in TYPES:return '—'
    if not c.object.data.is_editmode:
        mesh=c.object.data;a=mesh.attributes.get(name)
        return summarize((a.data[i].value for i in object_targets(mesh,d)),type_name) if a else '—'
    seq=sequence(bmesh.from_edit_mesh(c.object.data),d)
    layer=layers(seq,type_name).get(name)
    return summarize((e[layer] for e in seq if e.select and not e.hide),type_name) if layer is not None else '—'

_table_summaries={}

def table_snapshot(c, membership=None):
    # Acquiring Edit BMesh can invalidate Attribute RNA references. Do it once
    # before template_list, never inside draw_item while Blender holds a row.
    mesh=c.object.data
    descriptors=[(a.name,a.domain,a.data_type) for a in mesh.attributes]
    summaries={}
    if mesh.is_editmode:
        bm=bmesh.from_edit_mesh(mesh)
        selected={d:[e for e in sequence(bm,d) if e.select and not e.hide] for d in PREFIX}
        for name,d,t in descriptors:
            if d not in PREFIX or t not in TYPES:continue
            layer=layers(sequence(bm,d),t).get(name)
            if layer is not None:
                if t=='BOOLEAN' and selected[d]:
                    members=sum(bool(e[layer]) for e in selected[d])
                    summaries[name]=f'{members}/{len(selected[d])}'
                    if membership is not None:membership[name]=members
                else:summaries[name]=summarize((e[layer] for e in selected[d]),t)
    else:
        scope=c.window_manager.no3d_attribute_inputs.scope if c.mode=='OBJECT' else 'SELECTED'
        selected={d:object_targets(mesh,d,scope) for d in PREFIX}
        for name,d,t in descriptors:
            if d in PREFIX and t in TYPES:summaries[name]=summarize((mesh.attributes[name].data[i].value for i in selected[d]),t)
    _table_summaries.clear()
    _table_summaries[mesh.as_pointer()]=summaries
    return summaries,{d:len(elements) for d,elements in selected.items()}

class NO3D_MODELING_UL_attributes(bpy.types.UIList):
    def draw_item(self,c,layout,data,item,icon,active_data,active_propname,index):
        name,d,t=item.name,item.domain,item.data_type
        split=layout.split(factor=.43)
        entry=split.row(align=True)
        entry.label(text=name,icon='CHECKBOX_HLT' if t=='BOOLEAN' else 'DOT')
        if t in TYPES and d in PREFIX and not getattr(item,'is_required',False):
            edit=entry.row(align=True);edit.enabled=writable(c)
            edit.operator_context='INVOKE_DEFAULT'
            op=edit.operator(action_id(c,'mesh.nu3ds_attribute_rename'),text='',icon='GREASEPENCIL',emboss=False)
            op.attribute_name=name
        row=split.row(align=True)
        row.label(text={'POINT':'Point','EDGE':'Edge','FACE':'Face','CORNER':'Corner'}.get(d,d))
        row.label(text='Bool' if t == 'BOOLEAN' else t.title())
        row.label(text=_table_summaries.get(data.as_pointer(),{}).get(name,'—'))
    def filter_items(self,c,data,propname):
        items=getattr(data,propname)
        flags=[self.bitflag_filter_item if not a.name.startswith('.') else 0 for a in items]
        if self.filter_name:
            matches=bpy.types.UI_UL_list.filter_items_by_name(self.filter_name,self.bitflag_filter_item,items,'name')
            flags=[a & b for a,b in zip(flags,matches)]
        return flags,[]

class NO3D_MODELING_OT_publish(MeshAction,bpy.types.Operator):
    bl_idname='mesh.no3d_modeling_publish_attribute';bl_label='Publish Attribute'
    def run(self,c):publish(c.object,current(c).name)

class NO3D_MODELING_OT_delete(MeshAction,bpy.types.Operator):
    bl_idname='mesh.no3d_modeling_delete_attribute';bl_label='Delete Attribute'
    bl_description='Delete the whole attribute; existing collection outputs are retained'
    def invoke(self,c,event):return c.window_manager.invoke_confirm(self,event)
    def run(self,c):
        a=current(c);name,d,t=a.name,a.domain,a.data_type
        if getattr(a,'is_required',False) or name.startswith('.'):raise ValueError('Protected attribute')
        if c.mode=='OBJECT':
            c.object.data.attributes.remove(a);finish(c)
            self.report({'INFO'},'Attribute deleted; published outputs retained for existing connections');return
        seq=sequence(bmesh.from_edit_mesh(c.object.data),d);layer=layers(seq,t).get(name)
        if layer is None:raise ValueError('Attribute unavailable')
        layers(seq,t).remove(layer);finish(c)
        self.report({'INFO'},'Attribute deleted; published outputs retained for existing connections')

def unused_layer_name(mesh, base):
    # BMesh only uniquifies within a domain. Avoid collisions across the mesh.
    name = base
    suffix = 0
    while name in mesh.attributes:
        suffix += 1
        name = f'{base}.{suffix:03d}'
    return name


def name_replacement(mesh, name, temporary, target):
    # Blender can refuse a new type for a built-in name (e.g. sharp_edge)
    # without raising a Python exception. Keep the original until it accepts.
    original = mesh.attributes[name]
    replacement = mesh.attributes[temporary]
    backup = unused_layer_name(mesh, '_no3d_original')
    try:
        original.name = backup
        if original.name != backup:
            raise ValueError(f'Blender cannot rename {name} for conversion')
        replacement.name = name
        if replacement.name != name:
            raise ValueError(f'Blender does not support {target.title()} for {name}. Original values retained')
    except Exception:
        if original.name != name:
            original.name = name
        raise
    return backup


class ConvertAttribute(MeshAction):
    """Convert every value, independently of the assignment scope or selection."""

    @classmethod
    def poll(cls, c):
        if not writable(c):
            return False
        try:
            current(c)
        except ValueError:
            return False
        return True

    def run(self, c):
        attribute = current(c)
        name, d, source = attribute.name, attribute.domain, attribute.data_type
        target = self.target_type
        if target == source:
            return
        mesh = c.object.data
        group = mesh.nu3ds_attribute_group
        if mesh.library or (group and group.library):
            raise ValueError('Linked data is read-only')

        # Match Blender's native Float -> Boolean conversion, including negatives.
        def convert(value):
            return value > 0.0 if target == 'BOOLEAN' else float(value)

        # Populate the replacement before removing the original. Layer changes
        # can invalidate RNA references, so resolve the new attribute by name.
        temp_name = unused_layer_name(mesh, '_no3d_conversion')
        if c.mode == 'OBJECT':
            values = [convert(v.value) for v in attribute.data]
            temporary = mesh.attributes.new(temp_name, target, d)
            temp_name = temporary.name
            try:
                if values:
                    temporary.data.foreach_set('value', values)
                backup = name_replacement(mesh, name, temp_name, target)
            except Exception:
                mesh.attributes.remove(temporary)
                mesh.attributes.active = mesh.attributes[name]
                raise
            mesh.attributes.remove(mesh.attributes[backup])
        else:
            seq = sequence(bmesh.from_edit_mesh(mesh), d)
            source_layers = layers(seq, source)
            layer = source_layers.get(name)
            if layer is None:
                raise ValueError('Attribute unavailable')
            values = [convert(e[layer]) for e in seq]
            destination = layers(seq, target)
            temporary = destination.new(temp_name)
            temp_name = temporary.name
            try:
                for element, value in zip(seq, values):
                    element[temporary] = value
                name_replacement(mesh, name, temp_name, target)
            except Exception:
                destination.remove(temporary)
                finish(c)
                mesh.attributes.active = mesh.attributes[name]
                raise
            source_layers.remove(layer)
            finish(c)

        mesh.attributes.active = mesh.attributes[name]
        publish(c.object, name)
        finish(c)
        self.report({'INFO'}, f'{name} converted to {target.title()} (whole attribute)')


class NO3D_MODELING_OT_convert_float(ConvertAttribute, bpy.types.Operator):
    bl_idname = 'mesh.no3d_modeling_attribute_to_float'
    bl_label = 'Convert Attribute to Float'
    bl_description = 'Convert the whole attribute, including hidden elements. False becomes 0 and True becomes 1'
    target_type = 'FLOAT'


class NO3D_MODELING_OT_convert_boolean(ConvertAttribute, bpy.types.Operator):
    bl_idname = 'mesh.no3d_modeling_attribute_to_boolean'
    bl_label = 'Convert Attribute to Boolean'
    bl_description = 'Convert the whole attribute, including hidden elements. Positive values become True, zero and negative values become False'
    target_type = 'BOOLEAN'


def draw_attribute_type(layout, c, data_type):
    # Use the real active type on every draw, including after undo or row changes.
    row = layout.row(align=True)
    row.label(text='Type')
    for operator in (NO3D_MODELING_OT_convert_boolean, NO3D_MODELING_OT_convert_float):
        target = operator.target_type
        row.operator(action_id(c, operator.bl_idname), text=target.title(), depress=data_type == target)
    mapping = '> 0 → True, else False' if data_type == 'FLOAT' else 'False → 0, True → 1'
    layout.label(text='All values · ' + mapping)


def action_id(c,identifier):
    # Blender infers shortcut keymaps from the namespace. Keep Mesh bindings in
    # Edit Mode and expose sibling Object Mode operators for the same actions.
    return OBJECT_ACTIONS.get(identifier,identifier) if c.mode=='OBJECT' else identifier

def draw_controls(layout,c):
    mesh=c.object.data
    if c.mode=='OBJECT':
        layout.prop(c.window_manager.no3d_attribute_inputs,'scope')
        layout.label(text='Selected = last Edit Mode selection',icon='INFO')
    elif not editable(c):layout.label(text='Inspect here; use Object or Edit Mode to modify',icon='INFO')
    membership={}
    summaries,counts=table_snapshot(c,membership)
    header=layout.split(factor=.43);header.label(text='Attribute')
    row=header.row(align=True)
    for title in ('Domain','Type','Scope' if c.mode=='OBJECT' else 'Value'):row.label(text=title)
    layout.template_list('NO3D_MODELING_UL_attributes','',mesh,'attributes',mesh.attributes,'active_index',rows=6)
    layout.operator(action_id(c,'mesh.no3d_modeling_add_named_attribute'),text='Add to Node Editor',icon='NODE')
    row=layout.row(align=True)
    row.operator('mesh.nu3ds_attribute_new',text='New Boolean',icon='ADD').data_type='BOOLEAN'
    row.operator('mesh.nu3ds_attribute_new',text='New Float',icon='ADD').data_type='FLOAT'
    row.operator(action_id(c,'mesh.nu3ds_attribute_find'),text='',icon='VIEWZOOM')
    if not editable(c):layout.label(text='Create / select mesh elements in Edit Mode',icon='INFO')
    if mesh.users>1:layout.label(text=f'Shared mesh: {mesh.users} users',icon='LINKED')
    try:a=current(c)
    except ValueError:
        layout.label(text='Editing supports Boolean and Float point, edge and face attributes',icon='INFO');return
    name,d,t=a.name,a.domain,a.data_type
    draw_attribute_type(layout, c, t)
    count=counts[d]
    if t=='BOOLEAN' and editable(c):
        members=membership.get(name,0)
        layout.label(text=f'{members} of {count} selected {d.lower()}s in mask')
    else:
        layout.label(text=f'{count} '+('elements in scope' if c.mode=='OBJECT' else 'selected')+' · '+summaries.get(name,'—'))
    try:matched=c.mode=='OBJECT' or domain(c)==d
    except ValueError:matched=False
    if editable(c) and not matched:layout.label(text='Switch selection mode to '+d.title(),icon='INFO')
    box=layout.column();box.enabled=matched and writable(c)
    scope=c.window_manager.no3d_attribute_inputs.scope if c.mode=='OBJECT' else 'SELECTED'
    box.operator_context='EXEC_DEFAULT'
    if t=='BOOLEAN':
        box.label(text='Edit mask')
        row=box.row(align=True)
        for value,label in ((True,'Assign to mask'),(False,'Remove from mask')):
            op=row.operator(action_id(c,'mesh.nu3ds_attribute_assign'),text=label)
            op.value=value;op.scope=scope
        if editable(c):
            draft=c.window_manager.no3d_attribute_inputs
            box.label(text='Mesh selection')
            box.prop(draft,'membership',expand=True)
            row=box.row(align=True)
            for mode,label in [('REPLACE','Select only'),('ADD','Add'),('SUBTRACT','Deselect')]:
                op=row.operator('mesh.nu3ds_attribute_select',text=label)
                op.value=draft.membership=='IN';op.mode=mode
    else:
        draft=c.window_manager.no3d_attribute_inputs
        row=box.row(align=True);row.prop(draft,'value')
        op=row.operator(action_id(c,'mesh.nu3ds_attribute_assign'),text='Assign Value');op.float_value=draft.value;op.scope=scope
        box.prop(draft,'match',expand=True)
        if draft.match=='VALUE':box.prop(draft,'tolerance')
        else:
            row=box.row(align=True);row.prop(draft,'minimum');row.prop(draft,'maximum')
        row=box.row(align=True)
        for mode,label in [('REPLACE','Select'),('ADD','Add'),('SUBTRACT','Deselect')]:
            op=row.operator('mesh.nu3ds_attribute_select',text=label);op.mode=mode;op.float_value=draft.value
            for key in ('match','tolerance','minimum','maximum'):setattr(op,key,getattr(draft,key))
    row=layout.row(align=True)
    row.operator(action_id(c,'mesh.nu3ds_attribute_rename'),text='Rename')
    row.operator(action_id(c,'mesh.no3d_modeling_delete_attribute'),text='Delete',icon='TRASH')
    row=layout.row(align=True)
    row.operator(action_id(c,'mesh.no3d_modeling_publish_attribute'),text='Publish to Collection')
    row.operator(action_id(c,'mesh.nu3ds_attribute_collection'),text='Add Collection to Nodes')
    try:bpy.ops.view3d.nu3ds_attribute_labels.get_rna_type()
    except (AttributeError,RuntimeError,KeyError):return
    if editable(c) and matched:
        try:bpy.ops.view3d.nu3ds_attribute_preview.get_rna_type()
        except (AttributeError, RuntimeError, KeyError):pass
        else:layout.operator('view3d.nu3ds_attribute_preview',text='Toggle value overlay',icon='OVERLAY').action='TOGGLE'
    layout.operator('view3d.nu3ds_attribute_labels',text='Toggle Active Attribute Labels')


CLASSES=(NO3D_MODELING_AttributeInputs,NO3D_MODELING_OT_convert_float,NO3D_MODELING_OT_convert_boolean,NO3D_MODELING_UL_attributes,NO3D_MODELING_OT_publish,NO3D_MODELING_OT_delete,NU3DS_OT_attribute_new,NU3DS_OT_attribute_assign,NU3DS_OT_attribute_select,NU3DS_OT_attribute_rename,NU3DS_OT_attribute_find,NU3DS_OT_attribute_palette,NU3DS_OT_attribute_collection,NO3D_MODELING_OT_add_named_attribute)

# Sibling aliases, not subclasses of registered operators: preserve both RNA
# class pointers and all original properties for existing callers/keymaps.
OBJECT_ACTIONS={}
OBJECT_CLASSES=[]
for source in (NU3DS_OT_attribute_assign,NU3DS_OT_attribute_rename,NO3D_MODELING_OT_delete,NO3D_MODELING_OT_convert_float,NO3D_MODELING_OT_convert_boolean,NO3D_MODELING_OT_publish,NU3DS_OT_attribute_collection,NU3DS_OT_attribute_find,NU3DS_OT_attribute_palette,NO3D_MODELING_OT_add_named_attribute):
    operator_id='object.'+source.bl_idname.split('.',1)[1].replace('nu3ds_','no3d_modeling_',1)
    namespace={key:value for key,value in source.__dict__.items() if key not in {'__dict__','__weakref__','bl_rna'}}
    namespace['bl_idname']=operator_id
    namespace['__annotations__']=dict(source.__dict__.get('__annotations__',{}))
    alias=type('NO3D_MODELING_OT_object_'+source.bl_idname.split('.',1)[1],source.__bases__,namespace)
    OBJECT_ACTIONS[source.bl_idname]=operator_id
    OBJECT_CLASSES.append(alias)
CLASSES=(*CLASSES,*OBJECT_CLASSES)
