"""Native storage, selection and reusable-field integration in factory Blender."""
import sys,bpy,bmesh
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_cad_wip as addon
addon.register()
a=addon.attributes
obj=bpy.context.object;mesh=obj.data
bpy.ops.object.mode_set(mode='EDIT')
for d,modes in [('POINT',(True,False,False)),('EDGE',(False,True,False)),('FACE',(False,False,True))]:
    bpy.context.tool_settings.mesh_select_mode=modes
    bpy.ops.mesh.select_all(action='DESELECT')
    bm=bmesh.from_edit_mesh(mesh);seq=a.sequence(bm,d);seq.ensure_lookup_table();seq[0].select_set(True)
    assert bpy.ops.mesh.nu3ds_attribute_new(data_type='FLOAT',float_value=-2.5)=={'FINISHED'}
    name=mesh.attributes.active.name
    assert mesh.attributes[name].data_type=='FLOAT' and mesh.attributes[name].domain==d
    seq=a.sequence(bmesh.from_edit_mesh(mesh),d);layer=seq.layers.float[name]
    assert [e[layer] for e in seq]==[-2.5]+[0.0]*(len(seq)-1)
    assert a.selection_summary(bpy.context,name,d,'FLOAT')=='-2.5'
    bpy.ops.mesh.nu3ds_attribute_assign(float_value=.375)
    assert seq[0][layer]==.375 and all(e[layer]==0 for e in list(seq)[1:])
    bpy.ops.mesh.nu3ds_attribute_select(float_value=.3750001,tolerance=.00001)
    assert sum(e.select for e in seq)==1
    bpy.ops.mesh.nu3ds_attribute_select(match='RANGE',minimum=0,maximum=.375,mode='ADD')
    assert all(e.select for e in seq)
    assert a.selection_summary(bpy.context,name,d,'FLOAT')=='Mixed'
    bpy.ops.mesh.nu3ds_attribute_select(float_value=0,mode='SUBTRACT')
    assert sum(e.select for e in seq)==1
    # Invalid interval must not destroy selection.
    try:bpy.ops.mesh.nu3ds_attribute_select(match='RANGE',minimum=1,maximum=0)
    except RuntimeError:pass
    assert sum(e.select for e in seq)==1
    # Hide a zero: range matching must not select hidden elements.
    seq[1].hide_set(True)
    bpy.ops.mesh.nu3ds_attribute_select(match='RANGE',minimum=0,maximum=.375)
    assert not seq[1].select
    seq[1].hide_set(False)
    # Round-trip rename/delete leaves the published interface intact.
    group=mesh.nu3ds_attribute_group
    socket=next(s for s in group.interface.items_tree if s.item_type=='SOCKET' and s.name==name);sid=socket.identifier
    bpy.ops.mesh.nu3ds_attribute_rename(name='float_'+d)
    assert socket.identifier==sid and socket.name=='float_'+d
    bpy.ops.mesh.no3d_modeling_delete_attribute()
    assert 'float_'+d not in mesh.attributes and socket.identifier==sid

# Boolean mask with mixed, hidden and unselected values, then convert wholesale.
bpy.context.tool_settings.mesh_select_mode=(True,False,False)
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.nu3ds_attribute_new()
name=mesh.attributes.active.name
bm=bmesh.from_edit_mesh(mesh);seq=bm.verts;seq.ensure_lookup_table();layer=seq.layers.bool[name]
expected=[float(i%2) for i in range(len(seq))]
for e,v in zip(seq,expected):e[layer]=bool(v)
seq[0].hide_set(True)
bmesh.update_edit_mesh(mesh)
g=mesh.nu3ds_attribute_group
socket=next(s for s in g.interface.items_tree if s.item_type=='SOCKET' and s.name==name);sid=socket.identifier
# Consumer already connected before conversion; evaluated stored values are proof.
tree=bpy.data.node_groups.new('Float consumer','GeometryNodeTree')
for io in ('INPUT','OUTPUT'):tree.interface.new_socket(name='Geometry',in_out=io,socket_type='NodeSocketGeometry')
i=tree.nodes.new('NodeGroupInput');o=tree.nodes.new('NodeGroupOutput')
reader=tree.nodes.new('GeometryNodeGroup');reader.node_tree=g
store=tree.nodes.new('GeometryNodeStoreNamedAttribute');store.data_type='FLOAT';store.domain='POINT';store.inputs['Name'].default_value='float_proof'
tree.links.new(i.outputs['Geometry'],store.inputs['Geometry']);tree.links.new(reader.outputs[sid],store.inputs['Value']);tree.links.new(store.outputs['Geometry'],o.inputs['Geometry'])
mod=obj.modifiers.new('Float field test','NODES');mod.node_group=tree
assert bpy.ops.mesh.no3d_modeling_attribute_to_float()=={'FINISHED'}
assert mesh.attributes[name].data_type=='FLOAT'
assert socket.identifier==sid and socket.socket_type=='NodeSocketFloat' and len(tree.links)==3
assert all(l.is_valid for l in tree.links)
seq=bmesh.from_edit_mesh(mesh).verts;layer=seq.layers.float[name]
assert [e[layer] for e in seq]==expected
assert mesh.attributes.active.name==name
assert len([n for n in g.nodes if n.get('_nu3ds_attribute')==name])==1
assert all(not n.label for n in g.nodes)
# Re-publishing must neither duplicate outputs nor change link/socket identity.
count=len(g.interface.items_tree);a.publish(obj,name)
assert len(g.interface.items_tree)==count and socket.identifier==sid
bpy.ops.object.mode_set(mode='OBJECT')
evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
assert [e.value for e in evaluated.data.attributes['float_proof'].data]==expected
copy=obj.copy();copy.data=mesh;bpy.context.collection.objects.link(copy)
assert copy.data.nu3ds_attribute_group==g
# Actual save/reopen preserves native numeric field consumption.
bpy.ops.wm.save_as_mainfile(filepath='/tmp/no3d-float-proof.blend')
bpy.ops.wm.open_mainfile(filepath='/tmp/no3d-float-proof.blend')
obj=bpy.context.object;evaluated=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
assert [e.value for e in evaluated.data.attributes['float_proof'].data]==expected
addon.unregister();addon.register();addon.unregister()
assert not hasattr(bpy.types.WindowManager,'no3d_attribute_inputs')
print('ATTRIBUTE_FLOATS_OK')
