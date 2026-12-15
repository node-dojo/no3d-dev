"""Mesh undo/redo and published field types stay aligned across conversion."""
import sys,bpy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'extensions'))
import no3d_cad_wip as addon
addon.register()
bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.nu3ds_attribute_new()
name=bpy.context.object.data.attributes.active.name
g=bpy.context.object.data.nu3ds_attribute_group
sid=next(s.identifier for s in g.interface.items_tree if s.item_type=='SOCKET')
tree=bpy.data.node_groups.new('Existing Float consumer','GeometryNodeTree');reader=tree.nodes.new('GeometryNodeGroup');reader.node_tree=g
math=tree.nodes.new('ShaderNodeMath');tree.links.new(reader.outputs[sid],math.inputs[0])
bpy.ops.ed.undo_push(message='Before conversion')
bpy.ops.mesh.no3d_modeling_attribute_to_float()
bpy.ops.ed.undo_push(message='After conversion')
for action,t in [('undo','BOOLEAN'),('redo','FLOAT'),('undo','BOOLEAN')]:
    assert getattr(bpy.ops.ed,action)()=={'FINISHED'}
    mesh=bpy.context.object.data;g=mesh.nu3ds_attribute_group
    assert mesh.attributes[name].data_type==t
    assert next(n for n in g.nodes if n.type=='INPUT_ATTRIBUTE').data_type==t
    socket=next(s for s in g.interface.items_tree if s.item_type=='SOCKET')
    assert socket.identifier==sid and socket.socket_type==addon.attributes.TYPES[t]
    tree=bpy.data.node_groups['Existing Float consumer']
    assert len(tree.links)==1 and tree.links[0].is_valid
addon.unregister()
assert addon.attributes.sync_collection_types not in bpy.app.handlers.undo_post
print('ATTRIBUTE_FLOAT_UNDO_OK')
