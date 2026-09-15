"""Use the existing NO3D WIP asset for visual acceptance, never rebuild it."""
from pathlib import Path
import bpy


def append_spike_ball(path, collection=None):
    path=Path(path)
    if not path.is_file():raise FileNotFoundError(path)
    with bpy.data.libraries.load(str(path),link=False) as (src,dst):
        if 'Spike Ball_Simple V1' not in src.node_groups:raise ValueError('Expected Spike Ball_Simple V1 asset')
        dst.node_groups=['Spike Ball_Simple V1']
    group=dst.node_groups[0]
    before=[(n.name,n.label,n.bl_idname) for n in group.nodes]
    obj=bpy.data.objects.new('Spike Ball_Simple V1 · Nu3ds calibration',bpy.data.meshes.new('Spike Ball carrier'))
    (collection or bpy.context.scene.collection).objects.link(obj)
    modifier=obj.modifiers.new('Spike Ball_Simple V1','NODES');modifier.node_group=group
    inputs={'ball radius':48.7,'spike radius':9.85,'spike length':21.1}
    for socket in group.interface.items_tree:
        if socket.item_type=='SOCKET' and socket.in_out=='INPUT' and socket.name in inputs:
            if hasattr(modifier, 'properties'):
                getattr(modifier.properties.inputs,socket.identifier).value=inputs[socket.name]
            else:
                modifier[socket.identifier]=inputs[socket.name]
    obj.update_tag();bpy.context.view_layer.update()
    assert before==[(n.name,n.label,n.bl_idname) for n in group.nodes]
    obj['nu3ds_calibration_asset_source']=str(path)
    return obj
