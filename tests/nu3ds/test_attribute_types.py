"""Run in factory Blender. Exercise the actual type operators and their UI wiring."""
import sys
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'extensions'))
import no3d_cad_wip as addon

addon.register()
a = addon.attributes
context = bpy.context


class Layout:
    """Record the active state and resolve operator identifiers through native RNA."""
    def __init__(self):
        self.types = {}

    def row(self, **kwargs):
        return self

    split = column = row

    def operator(self, identifier, text='', **kwargs):
        if 'depress' in kwargs:
            namespace, name = identifier.split('.')
            op = getattr(getattr(bpy.ops, namespace), name)
            assert namespace == ('object' if context.mode == 'OBJECT' else 'mesh')
            assert op.get_rna_type() and op.poll()
            self.types[text] = (kwargs['depress'], op)
        return SimpleNamespace()

    def label(self, *args, **kwargs):
        pass

    prop = template_list = label


def choose(target):
    layout = Layout()
    a.draw_controls(layout, context)
    active = context.object.data.attributes.active
    assert set(layout.types) == {'Boolean', 'Float'}
    assert [k for k, (on, _) in layout.types.items() if on] == [active.data_type.title()]
    assert layout.types[target][1]() == {'FINISHED'}


def values(mesh, name, domain, kind):
    active = mesh.attributes.active
    assert (active.name, active.domain, active.data_type) == (name, domain, kind), [(attr.name, attr.domain, attr.data_type) for attr in mesh.attributes]
    if not mesh.is_editmode:
        return [v.value for v in active.data]
    seq = a.sequence(bmesh.from_edit_mesh(mesh), domain)
    layer = a.layers(seq, kind)[name]
    return [e[layer] for e in seq]


def state(mesh, domain):
    seq = (a.sequence(bmesh.from_edit_mesh(mesh), domain) if mesh.is_editmode
           else a.mesh_elements(mesh, domain))
    return [(e.select, e.hide) for e in seq]


def names(group):
    return {n.as_pointer(): (n.name, n.label) for n in group.nodes}


def check_collection(mesh, name, sid, kind):
    group = mesh.nu3ds_attribute_group
    reader, = [n for n in group.nodes if n.get('_nu3ds_attribute') == name]
    assert reader.data_type == kind and reader.inputs['Name'].default_value == name
    assert reader['_nu3ds_socket'] == sid
    socket, = [s for s in group.interface.items_tree if s.identifier == sid]
    assert socket.socket_type == a.TYPES[kind]
    assert any(link.is_valid and link.from_node == reader and link.to_socket.identifier == sid
               for link in group.links)


mesh = context.object.data
# Reserved temporary name is already in use. Never remove or rename this field.
other = mesh.attributes.new('_no3d_conversion', 'FLOAT', 'POINT')
other.data[0].value = 37.5
for mode in ('EDIT_MESH', 'OBJECT'):
    for domain, selection in [('POINT', (1, 0, 0)), ('EDGE', (0, 1, 0)), ('FACE', (0, 0, 1))]:
        bpy.ops.object.mode_set(mode='EDIT')
        context.tool_settings.mesh_select_mode = tuple(map(bool, selection))
        bpy.ops.mesh.select_all(action='SELECT')
        previous = names(mesh.nu3ds_attribute_group) if mesh.nu3ds_attribute_group else {}
        assert bpy.ops.mesh.nu3ds_attribute_new(data_type='FLOAT') == {'FINISHED'}
        name = mesh.attributes.active.name
        group = mesh.nu3ds_attribute_group
        initial = names(group)
        assert previous.items() <= initial.items()
        assert all(n.name and not n.label for n in group.nodes)
        sid = next(s.identifier for s in group.interface.items_tree if s.name == name)
        seq = a.sequence(bmesh.from_edit_mesh(mesh), domain)
        layer = seq.layers.float[name]
        numbers = [-2.0, 0.0, 0.125, -0.25, 0.5, 1.0] + [2.5] * (len(seq) - 6)
        for e, v in zip(seq, numbers):
            e[layer] = v
        seq.ensure_lookup_table()
        seq[2].hide_set(True)
        seq[4].select_set(False)
        bmesh.update_edit_mesh(mesh)
        if mode == 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        before = state(mesh, domain)
        assert any(hidden for _, hidden in before)
        assert any(not selected and not hidden for selected, hidden in before)
        mask = [v > 0.0 for v in numbers]
        choose('Boolean')
        assert values(mesh, name, domain, 'BOOLEAN') == mask
        check_collection(mesh, name, sid, 'BOOLEAN')
        assert context.mode == mode and before == state(mesh, domain)
        assert names(group) == initial
        choose('Boolean')
        choose('Float')
        assert values(mesh, name, domain, 'FLOAT') == list(map(float, mask))
        check_collection(mesh, name, sid, 'FLOAT')
        assert names(group) == initial and state(mesh, domain) == before
        bpy.ops.object.mode_set(mode='OBJECT')
        assert mesh.attributes['_no3d_conversion'].data[0].value == 37.5
        assert not any(k.startswith('_no3d_conversion.') for k in mesh.attributes.keys())
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.reveal()
        bpy.ops.object.mode_set(mode='OBJECT')

# Edit-mode undo restores the original fractions as well as the published socket.
bpy.ops.object.mode_set(mode='EDIT')
context.tool_settings.mesh_select_mode = (True, False, False)
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.nu3ds_attribute_new(data_type='FLOAT', float_value=-0.25)
name = mesh.attributes.active.name
group = mesh.nu3ds_attribute_group
sid = next(s.identifier for s in group.interface.items_tree if s.name == name)
tree = bpy.data.node_groups.new('Boolean conversion consumer', 'GeometryNodeTree')
reader = tree.nodes.new('GeometryNodeGroup')
reader.node_tree = group
math = tree.nodes.new('ShaderNodeMath')
tree.links.new(reader.outputs[sid], math.inputs[0])
snapshot = names(tree)
bpy.ops.ed.undo_push(message='Original floats')
choose('Boolean')
assert names(tree) == snapshot
bpy.ops.ed.undo_push(message='Converted to Boolean')
for action, kind, value in [('undo', 'FLOAT', -0.25), ('redo', 'BOOLEAN', False)]:
    assert getattr(bpy.ops.ed, action)() == {'FINISHED'}
    mesh = context.object.data
    attr = mesh.attributes[name]
    assert attr.data_type == kind
    check_collection(mesh, name, sid, kind)
    seq = bmesh.from_edit_mesh(mesh).verts
    layer = a.layers(seq, kind)[name]
    assert all(e[layer] == value for e in seq)
    tree = bpy.data.node_groups['Boolean conversion consumer']
    assert len(tree.links) == 1 and tree.links[0].is_valid
    assert tree.links[0].from_socket.identifier == sid
    assert all(n.name and not n.label for n in tree.nodes)

# A reserved name must keep its original layer and values when Blender
# declines the new type. This happens even though is_required is False.
bpy.ops.object.mode_set(mode='OBJECT')
mesh = context.object.data
for name, domain in (('sharp_face', 'FACE'), ('sharp_edge', 'EDGE')):
    original = mesh.attributes.get(name) or mesh.attributes.new(name, 'BOOLEAN', domain)
    original.data[0].value = True
    mesh.attributes.active = original
    fields = set(mesh.attributes.keys())
    data = [x.value for x in original.data]
    published = names(mesh.nu3ds_attribute_group)
    try:
        bpy.ops.object.no3d_modeling_attribute_to_float()
    except RuntimeError as exc:
        assert 'Original values retained' in str(exc), exc
    else:
        raise AssertionError('Expected Blender to reject a Float on ' + name)
    assert set(mesh.attributes.keys()) == fields
    assert values(mesh, name, domain, 'BOOLEAN') == data
    assert names(mesh.nu3ds_attribute_group) == published

addon.unregister()
addon.register()
for namespace in (bpy.ops.mesh, bpy.ops.object):
    assert namespace.no3d_modeling_attribute_to_boolean.get_rna_type()
    assert namespace.no3d_modeling_attribute_to_float.get_rna_type()
addon.unregister()
print('ATTRIBUTE_TYPES_OK')
