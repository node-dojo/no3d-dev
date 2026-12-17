"""Blender background regression for evaluated fields and pinned object presets."""
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'extensions'))
import no3d_cad_wip as addon
from no3d_cad_wip import node_compass, feature_compass

addon.register()
c = bpy.context
source = c.object
source.data.attributes.new('base', 'BOOLEAN', 'FACE')
source.data.attributes.active = source.data.attributes['base']


def graph(obj):
    tree = bpy.data.node_groups.new('Test ' + obj.name, 'GeometryNodeTree')
    obj.modifiers.new('Source test', 'NODES').node_group = tree
    for io in ('INPUT', 'OUTPUT'):
        tree.interface.new_socket(name='Mesh', in_out=io, socket_type='NodeSocketGeometry')
    return tree, tree.nodes.new('NodeGroupInput'), tree.nodes.new('NodeGroupOutput')


src, start, end = graph(source)
geo = start.outputs[0]
fields = [('load','FLOAT','FACE'), ('surface','BOOLEAN','FACE'), ('int.edge','FLOAT','EDGE'),
          ('direction','FLOAT_VECTOR','POINT')]
for name, kind, domain in fields:
    store = src.nodes.new('GeometryNodeStoreNamedAttribute')
    store.domain, store.data_type = domain, kind
    store.inputs['Name'].default_value = name
    src.links.new(geo, store.inputs['Geometry'])
    geo = store.outputs[0]
src.links.new(geo, end.inputs[0])
owner = bpy.data.objects.new('Parent', bpy.data.meshes.new('Parent'))
c.scene.collection.objects.link(owner)
tree, entry, output = graph(owner)
tree.links.new(entry.outputs[0],output.inputs[0])
area = next(a for a in c.screen.areas if a.type == 'VIEW_3D')
area.ui_type = 'GeometryNodeTree'
space = area.spaces.active
space.pin = True
space.node_tree = tree
region = next(r for r in area.regions if r.type == 'WINDOW')
c.view_layer.update()
before = {n.as_pointer(): (n.name, n.label) for t in (src,tree) for n in t.nodes}
with c.temp_override(area=area,region=region):
    assert space.edit_tree == tree and c.active_object == source
    assert owner not in feature_compass.sources(c) and source in feature_compass.sources(c)
    extra = node_compass.evaluated_rows(c)
    assert set(fields) <= set(extra) and not any(n == 'base' for n,_,_ in extra), extra
    for name, kind, domain in fields:
        assert bpy.ops.node.no3d_attribute_insert(attribute=name, evaluated=True,
            action='READ' if kind=='FLOAT_VECTOR' else 'PAIR') == {'FINISHED'}
        read = next(n for n in tree.nodes if n.select and n.type == 'INPUT_ATTRIBUTE')
        assert read.inputs['Name'].default_value == name and read.data_type == kind
        if kind != 'FLOAT_VECTOR':
            assert tree.nodes.active.domain == domain
    for action in ('SINGLE','MULTI'):
        assert bpy.ops.node.no3d_attribute_insert(attribute='load', evaluated=True, action=action)=={'FINISHED'}
        group = tree.nodes.active
        assert next(n for n in group.node_tree.nodes if n.type=='SEPARATE_GEOMETRY').domain == 'FACE'
        assert all(n.name and not n.label for n in group.node_tree.nodes)
        if action == 'MULTI':
            assert group.inputs['load'].default_value and not group.inputs['surface'].default_value
        else:
            assert group.inputs['Name'].default_value == 'load'
    assert source.data.attributes.active.name == 'base'
    for preset in ('Relative', 'Original'):
        assert bpy.ops.node.no3d_feature_insert(source=str(source.session_uid), preset=preset)=={'FINISHED'}
        tool = tree.nodes.active
        assert tool.inputs['Object'].default_value == source and tool.inputs['Menu'].default_value == preset
        if preset == 'Relative':
            definition = tool.node_tree
        assert tool.node_tree == definition
    assert len(tree.links) == 1 + 3 + 2
    assert c.active_object == source and source.parent is None
    for t in (src,tree):
        for n in t.nodes:
            if n.as_pointer() in before:
                assert before[n.as_pointer()] == (n.name,n.label)
            else:
                assert n.name and not n.label
    tree.links.new(tool.outputs['Geometry'],output.inputs[0])
    c.view_layer.update()
    result = owner.evaluated_get(c.evaluated_depsgraph_get()).data
    assert len(result.polygons)==6 and 'surface' in result.attributes
addon.unregister()
print('NODE_SOURCES_OK')
