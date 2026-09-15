"""Mesh-owned Boolean attribute authoring and reusable field collection."""
import bpy
import bmesh
from bpy.props import StringProperty, BoolProperty, EnumProperty
from mathutils import Vector

PREFIX={'POINT':'pt','EDGE':'edg','FACE':'face'}

def domain(c):
    modes=c.tool_settings.mesh_select_mode
    if sum(modes)!=1:raise ValueError('Choose one selection mode: vertex, edge, or face')
    return ('POINT','EDGE','FACE')[list(modes).index(True)]

def sequence(bm,d):return {'POINT':bm.verts,'EDGE':bm.edges,'FACE':bm.faces}[d]

def editable(c):return c.mode=='EDIT_MESH' and c.active_object is not None and c.active_object.type=='MESH'

def current(c):
    a=c.object.data.attributes.active
    if not a or a.data_type!='BOOLEAN' or a.domain not in PREFIX:raise ValueError('Choose a Boolean point, edge, or face attribute')
    return a

def next_name(mesh,d):
    key='_nu3ds_counter_'+d
    n=int(mesh.get(key,0))+1
    while f'{PREFIX[d]}.{n:03d}' in mesh.attributes:n+=1
    mesh[key]=n
    return f'{PREFIX[d]}.{n:03d}'

def publish(obj,name):
    mesh=obj.data;group=mesh.nu3ds_attribute_group
    if group is None:
        group=bpy.data.node_groups.new('Object Attributes — '+obj.name,'GeometryNodeTree')
        mesh.nu3ds_attribute_group=group
    reader=next((n for n in group.nodes if n.bl_idname=='GeometryNodeInputNamedAttribute' and n.get('_nu3ds_attribute')==name),None)
    if reader:return group
    output=next((n for n in group.nodes if n.bl_idname=='NodeGroupOutput' and n.is_active_output),None)
    if output is None:output=group.nodes.new('NodeGroupOutput');output.location=(360,0)
    socket=group.interface.new_socket(name=name,in_out='OUTPUT',socket_type='NodeSocketBool')
    reader=group.nodes.new('GeometryNodeInputNamedAttribute');reader.data_type='BOOLEAN'
    reader.inputs['Name'].default_value=name
    reader['_nu3ds_attribute']=name;reader['_nu3ds_socket']=socket.identifier
    reader.location=(0,-190*(sum(n.bl_idname=='GeometryNodeInputNamedAttribute' for n in group.nodes)-1))
    group.links.new(reader.outputs['Attribute'],output.inputs[socket.identifier])
    return group

def finish(c):
    bmesh.update_edit_mesh(c.object.data,loop_triangles=False,destructive=False)
    for area in c.screen.areas:area.tag_redraw()

class MeshAction:
    bl_options={'REGISTER','UNDO'}
    @classmethod
    def poll(cls,c):return editable(c)
    def execute(self,c):
        try:self.run(c)
        except (ValueError,RuntimeError) as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        return {'FINISHED'}

class NU3DS_OT_attribute_new(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_new';bl_label='New Attribute from Selection'
    bl_description='Create and publish a Boolean mask from the active mesh selection'
    def run(self,c):
        d=domain(c);mesh=c.object.data;bm=bmesh.from_edit_mesh(mesh);seq=sequence(bm,d)
        chosen=[e for e in seq if e.select and not e.hide]
        if not chosen:raise ValueError('Select at least one element')
        if mesh.library:raise ValueError('Linked mesh data is read-only')
        name=next_name(mesh,d);layer=seq.layers.bool.new(name)
        for e in seq:e[layer]=e.select and not e.hide
        finish(c);mesh.attributes.active=mesh.attributes[name];publish(c.object,name)
        from . import config
        s=config.session(c)
        if s:s.visible=True;s.settings.attribute_labels=True
        self.report({'INFO'},name+' assigned and published')

class NU3DS_OT_attribute_assign(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_assign';bl_label='Assign Active Attribute'
    value:BoolProperty(name='Value',default=True)
    def run(self,c):
        a=current(c);name=a.name;d=a.domain
        if domain(c)!=d:raise ValueError('Selection mode must match the attribute domain')
        seq=sequence(bmesh.from_edit_mesh(c.object.data),d);layer=seq.layers.bool.get(name)
        if layer is None:raise ValueError('Attribute is unavailable in the editable mesh')
        chosen=[e for e in seq if e.select and not e.hide]
        if not chosen:raise ValueError('Select at least one element')
        for e in chosen:e[layer]=self.value
        publish(c.object,name);finish(c)

class NU3DS_OT_attribute_select(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_select';bl_label='Select by Active Attribute'
    value:BoolProperty(name='Match',default=True)
    mode:EnumProperty(items=[('REPLACE','Replace',''),('ADD','Add',''),('SUBTRACT','Subtract','')])
    def run(self,c):
        a=current(c);name=a.name;d=a.domain
        if domain(c)!=d:raise ValueError('Selection mode must match the attribute domain')
        bm=bmesh.from_edit_mesh(c.object.data);seq=sequence(bm,d);layer=seq.layers.bool.get(name)
        if layer is None:raise ValueError('Attribute unavailable')
        if self.mode=='REPLACE':
            for collection in (bm.faces,bm.edges,bm.verts):
                for e in collection:e.select_set(False)
            bm.select_history.clear()
        for e in seq:
            if not e.hide and bool(e[layer])==self.value:e.select_set(self.mode!='SUBTRACT')
        bm.select_flush_mode();finish(c)

class NU3DS_OT_attribute_rename(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_rename';bl_label='Rename Active Attribute'
    name:StringProperty(name='Name')
    def invoke(self,c,event):
        try:self.name=current(c).name
        except ValueError as exc:self.report({'ERROR'},str(exc));return {'CANCELLED'}
        return c.window_manager.invoke_props_dialog(self)
    def run(self,c):
        a=current(c);old=a.name;new=self.name.strip();mesh=c.object.data
        if not new or new.startswith('.'):raise ValueError('Use a non-empty public attribute name')
        if new!=old and new in mesh.attributes:raise ValueError('That attribute name already exists')
        a.name=new;group=mesh.nu3ds_attribute_group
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
    _items=[(a.name,a.name+' · '+a.domain+' · Boolean','') for a in c.object.data.attributes if a.data_type=='BOOLEAN' and a.domain in PREFIX] if editable(c) else []
    return _items
_items=[]
class NU3DS_OT_attribute_find(MeshAction,bpy.types.Operator):
    bl_idname='mesh.nu3ds_attribute_find';bl_label='Find Attribute';bl_property='attribute'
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
    def poll(cls,c):return editable(c)
    def invoke(self,c,event):return c.window_manager.invoke_popup(self,width=320)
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
        for n in tree.nodes:n.select=n==node
        tree.nodes.active=node;area.tag_redraw()

class NU3DS_OT_attribute_labels(bpy.types.Operator):
    bl_idname='view3d.nu3ds_attribute_labels';bl_label='Attribute Labels'
    def execute(self,c):
        from . import config
        s=config.session(c);s.settings.attribute_labels=not s.settings.attribute_labels
        return {'FINISHED'}

def draw_controls(layout,c):
    layout.operator('mesh.nu3ds_attribute_new',icon='ADD')
    layout.operator('mesh.nu3ds_attribute_find',icon='VIEWZOOM')
    try:a=current(c)
    except ValueError:layout.label(text='Choose a Boolean attribute');return
    layout.label(text=a.name+' · '+a.domain)
    if c.object.data.users>1:layout.label(text=f'Shared mesh: {c.object.data.users} users',icon='LINKED')
    row=layout.row(align=True)
    row.operator('mesh.nu3ds_attribute_assign',text='Set True').value=True
    row.operator('mesh.nu3ds_attribute_assign',text='Set False').value=False
    row=layout.row(align=True)
    for mode,label in [('REPLACE','Select True'),('ADD','Add'),('SUBTRACT','Subtract')]:row.operator('mesh.nu3ds_attribute_select',text=label).mode=mode
    layout.operator('mesh.nu3ds_attribute_select',text='Select False').value=False
    layout.operator('mesh.nu3ds_attribute_rename')
    layout.operator('mesh.nu3ds_attribute_collection')
    layout.operator('view3d.nu3ds_attribute_labels')

class NU3DS_PT_attributes(bpy.types.Panel):
    bl_label='Attribute Authoring · v0';bl_idname='NU3DS_PT_attributes';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='HUD';bl_parent_id='NU3DS_PT_main'
    @classmethod
    def poll(cls,c):return c.active_object is not None and c.active_object.type=='MESH'
    def draw(self,c):
        if not editable(c):
            self.layout.label(text='Enter Edit Mode to author attributes',icon='INFO')
            self.layout.label(text='Select vertices, edges, or faces, then create a mask')
            return
        draw_controls(self.layout,c)

def draw(c,s,cfg,data,peek):
    if not editable(c):return
    from . import runtime
    try:a=current(c);name=a.name;d=a.domain
    except ValueError:return
    bm=bmesh.from_edit_mesh(c.object.data);seq=sequence(bm,d);seq.index_update();layer=seq.layers.bool.get(name)
    if layer is None:return
    count=0
    for e in seq:
        if e.hide or not e.select:continue
        co=e.co if d=='POINT' else ((e.verts[0].co+e.verts[1].co)/2 if d=='EDGE' else e.calc_center_median())
        p=runtime.project(c,c.object.matrix_world@co)
        if p is None:continue
        runtime.text(c,cfg,f'{e.index} · {name}: {bool(e[layer])}',p+Vector((8,8)),cfg.text_color)
        count+=1
        if count>=min(100,cfg.label_limit):break

CLASSES=(NU3DS_OT_attribute_new,NU3DS_OT_attribute_assign,NU3DS_OT_attribute_select,NU3DS_OT_attribute_rename,NU3DS_OT_attribute_find,NU3DS_OT_attribute_palette,NU3DS_OT_attribute_collection,NU3DS_OT_attribute_labels)
