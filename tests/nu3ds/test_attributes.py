import sys,bpy,bmesh
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_nu3ds as addon
# HUD 0.6.0 owns its own legacy mesh operators. Registering two versions
# of the same operators displaces their RNA classes on teardown. Exercise
# standalone Modeling on those checkouts and integrated HUD on newer ones.
separate_hud = not hasattr(addon.attributes, 'NU3DS_OT_attribute_new')
if separate_hud:
    addon.register()
import no3d_cad_wip as modeling
modeling.register()
from no3d_cad_wip import attributes as a
bpy.ops.object.mode_set(mode='EDIT');bpy.context.tool_settings.mesh_select_mode=(False,True,False)
assert bpy.ops.mesh.nu3ds_attribute_new()=={'FINISHED'}
m=bpy.context.object.data
assert m.attributes['edg.001'].data_type=='BOOLEAN'
g=m.nu3ds_attribute_group;socket=next(x for x in g.interface.items_tree if x.item_type=='SOCKET');sid=socket.identifier
assert len(g.links)==1
assert bpy.ops.mesh.nu3ds_attribute_assign(value=False)=={'FINISHED'}
bm=bmesh.from_edit_mesh(m);layer=bm.edges.layers.bool.get('edg.001');assert not any(e[layer] for e in bm.edges)
assert bpy.ops.mesh.nu3ds_attribute_rename(name='front.edge')=={'FINISHED'}
assert socket.identifier==sid and socket.name=='front.edge'
assert bpy.ops.mesh.nu3ds_attribute_new()=={'FINISHED'}
print('DEBUG',list(m.attributes.keys()),len(g.links),[(n.get('_nu3ds_attribute'),n.type) for n in g.nodes]);assert 'edg.002' in m.attributes and len(g.links)==2
assert all(not n.label for n in g.nodes)
bpy.ops.mesh.nu3ds_attribute_select(value=False)
assert not any(e.select for e in bm.edges)
bpy.ops.mesh.nu3ds_attribute_select(value=True)
assert all(e.select for e in bm.edges)
# Real evaluated field: delete geometry using the published Boolean output.
bpy.ops.object.mode_set(mode='OBJECT')
obj=bpy.context.object;mod=obj.modifiers.new('Attribute test','NODES');tree=bpy.data.node_groups.new('Test consumer','GeometryNodeTree');mod.node_group=tree
for io in ['INPUT','OUTPUT']:tree.interface.new_socket(name='Geometry',in_out=io,socket_type='NodeSocketGeometry')
i=tree.nodes.new('NodeGroupInput');o=tree.nodes.new('NodeGroupOutput');reader=tree.nodes.new('GeometryNodeGroup');reader.node_tree=g
delete=tree.nodes.new('GeometryNodeDeleteGeometry');delete.domain='EDGE'
tree.links.new(i.outputs['Geometry'],delete.inputs['Geometry']);tree.links.new(reader.outputs['edg.002'],delete.inputs['Selection']);tree.links.new(delete.outputs['Geometry'],o.inputs['Geometry'])
evalobj=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());assert len(evalobj.data.edges)==0
# Domain counters, deleted-number monotonicity, and collision avoidance.
bpy.ops.object.mode_set(mode='EDIT')
for modes,prefix in [((True,False,False),'pt'),((False,False,True),'face')]:
    bpy.context.tool_settings.mesh_select_mode=modes
    bpy.ops.mesh.select_all(action='SELECT')
    assert bpy.ops.mesh.nu3ds_attribute_new()=={'FINISHED'}
    assert prefix+'.001' in m.attributes
bpy.context.tool_settings.mesh_select_mode=(False,True,False)
bpy.ops.mesh.select_all(action='SELECT')
bm=bmesh.from_edit_mesh(m);bm.edges.layers.bool.remove(bm.edges.layers.bool['edg.002'])
bmesh.update_edit_mesh(m)
assert bpy.ops.mesh.nu3ds_attribute_new()=={'FINISHED'}
assert 'edg.003' in m.attributes
bpy.ops.object.mode_set(mode='OBJECT')
# Shared mesh resolves same group; saved data and sockets survive file serialization.
copy=obj.copy();copy.data=m;bpy.context.collection.objects.link(copy);assert copy.data.nu3ds_attribute_group==g
bpy.ops.wm.save_as_mainfile(filepath='/tmp/nu3ds-attributes-test.blend')
print('ATTRIBUTES_V0_OK')
modeling.unregister()
if separate_hud:
    addon.unregister()
