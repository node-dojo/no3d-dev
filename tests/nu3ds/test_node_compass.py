"""Run with Blender --background --factory-startup."""
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'extensions'))
import no3d_cad_wip as addon

addon.register()
c = bpy.context
obj = c.object
mesh = obj.data
for domain in ('POINT', 'EDGE', 'FACE'):
    for key, kind, values in [('A', 'BOOLEAN', [True, True]), ('B', 'BOOLEAN', [False, True, True]),
                              ('X', 'FLOAT', [0, -2, 0, 1]), ('Y', 'FLOAT', [0, 2, 1])]:
        attr = mesh.attributes.new(domain+key, kind, domain)
        for item, value in zip(attr.data, values):
            item.value = value
mesh.attributes.active = mesh.attributes['FACEA']
mod = obj.modifiers.new('Compass test', 'NODES')
tree = mod.node_group = bpy.data.node_groups.new('Test', 'GeometryNodeTree')
for direction in ('INPUT','OUTPUT'):
    tree.interface.new_socket(name='Mesh', in_out=direction, socket_type='NodeSocketGeometry')
source = tree.nodes.new('NodeGroupInput')
output = tree.nodes.new('NodeGroupOutput')
tree.links.new(source.outputs[0], output.inputs[0])
area = next(a for a in c.screen.areas if a.type == 'VIEW_3D')
area.ui_type = 'GeometryNodeTree'
region = next(r for r in area.regions if r.type == 'WINDOW')
space = area.spaces.active
space.pin = True
space.node_tree = tree


def evaluated():
    c.view_layer.update()
    return obj.evaluated_get(c.evaluated_depsgraph_get()).data


def insert(name, action):
    original = {n.as_pointer(): (n.name,n.label) for n in tree.nodes}
    links = [(l.from_socket,l.to_socket) for l in tree.links]
    assert bpy.ops.node.no3d_attribute_insert(attribute=name, action=action) == {'FINISHED'}
    for n in tree.nodes:
        if n.as_pointer() in original:
            assert original[n.as_pointer()] == (n.name,n.label)
        else:
            assert n.name and not n.label
    assert all(any(l.from_socket==a and l.to_socket==b for l in tree.links) for a,b in links)
    result = tree.nodes.active
    if action in {'SINGLE','MULTI'}:
        assert all(n.name and not n.label for n in result.node_tree.nodes)
    return result


with c.temp_override(area=area,region=region):
    assert space.edit_tree == tree
    for domain, collection in [('POINT','vertices'),('EDGE','edges'),('FACE','polygons')]:
        for key, kind in [('A','BOOLEAN'),('X','FLOAT')]:
            name = domain+key
            read = insert(name,'READ')
            assert read.data_type == kind and read.inputs['Name'].default_value == name
            for action in ('PAIR','SINGLE','MULTI'):
                result = insert(name,action)
                if action == 'PAIR':
                    assert result.domain == domain
                if action == 'SINGLE':
                    assert result.inputs['Name'].default_value == name
                tree.links.new(source.outputs[0],result.inputs[0])
                for socket, count in [('Selection',2), ('Inverted',len(getattr(mesh,collection))-2)]:
                    tree.links.new(result.outputs[socket],output.inputs[0])
                    actual = len(getattr(evaluated(),collection))
                    assert actual == count, (name,action,socket,actual,count)
                if action == 'MULTI':
                    assert [s.name for s in list(result.inputs)[1:] if s.default_value] == [name]
                    second = domain+('B' if key=='A' else 'Y')
                    result.inputs[second].default_value = True
                    tree.links.new(result.outputs['Selection'],output.inputs[0])
                    assert len(getattr(evaluated(),collection)) == 3
                    result.inputs[name].default_value = False
                    result.inputs[second].default_value = False
                    assert len(getattr(evaluated(),collection)) == 0
                tree.links.new(source.outputs[0],output.inputs[0])
    result.inputs['FACEX'].default_value = result.inputs['FACEY'].default_value = True
    store = tree.nodes.new('GeometryNodeStoreNamedAttribute')
    store.data_type = 'FLOAT'
    store.domain = 'FACE'
    store.inputs['Name'].default_value = 'total'
    tree.links.new(source.outputs[0],store.inputs['Geometry'])
    tree.links.new(result.outputs['Float'],store.inputs['Value'])
    tree.links.new(store.outputs[0],output.inputs[0])
    assert [v.value for v in evaluated().attributes['total'].data] == [0,0,1,1,0,0]
    assert mesh.attributes.active.name == 'FACEA'
    print('NODE_COMPASS_OK')
addon.unregister()
