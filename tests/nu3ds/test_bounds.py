"""Blender --factory-startup --background --python-exit-code 1 --python <this file>."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from contextlib import contextmanager

import bpy
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'extensions'))
import no3d_nu3ds as addon
from no3d_nu3ds import measure, runtime


def check_snapshot(c, settings):
    """Use the original recursive sampling as the oracle, including world axes."""
    result = measure.snapshot(c, settings)
    dg = c.evaluated_depsgraph_get()
    objects = c.selected_objects if settings.target == 'SELECTION' else [c.active_object]
    points = []
    for obj in objects:
        if not obj.visible_get(view_layer=c.view_layer, viewport=c.space_data):
            continue
        lo, hi = measure.extrema(measure.source_points(obj, dg, settings.measurement_source))
        matrix = obj.evaluated_get(dg).matrix_world
        points.extend(matrix @ p for p in measure.corners(lo, hi))
    low, high = measure.extrema(points)
    if settings.target == 'SELECTION':
        points = measure.corners(low, high)
        dims = high - low
    else:
        dims = [(hi[a] - lo[a]) * matrix.to_3x3().col[a].length for a in range(3)]
    assert [tuple(p) for p in result['points']] == [tuple(p) for p in points]
    assert tuple(result['low']) == tuple(low) and tuple(result['high']) == tuple(high)
    assert all(abs(a-b) < 1e-5 for a, b in zip(dims, result['dims']))
    return result


@contextmanager
def count_reads():
    # Count bulk reads without retaining evaluated mesh arguments across updates.
    original = measure._mesh_bounds
    reads = SimpleNamespace(count=0)

    def read(mesh):
        reads.count += 1
        return original(mesh)

    with patch.object(measure, '_mesh_bounds', read):
        yield reads


def test_direct(c, obj, settings):
    with count_reads() as reads:
        original = check_snapshot(c, settings)
        check_snapshot(c, settings)
        rev = runtime.revision
        bpy.data.objects['Light'].location.x += 1
        c.view_layer.update()
        assert runtime.revision > rev
        check_snapshot(c, settings)
        obj.location.z += 4
        obj.rotation_euler = (.2, .4, .7)
        obj.scale = (-2, 3, 4)
        c.view_layer.update()
        moved = check_snapshot(c, settings)
        assert moved['low'] != original['low'] and moved['scale'][0] == -2
        assert reads.count == 1, reads.count

        obj.data.vertices[2].co.z = 5
        obj.data.update()
        c.view_layer.update()
        assert check_snapshot(c, settings)['dims'].z > moved['dims'].z
        assert reads.count == 2

        # A different mesh can publish a geometry update while this one stays hot.
        unrelated = obj.copy()
        unrelated.data = obj.data.copy()
        c.collection.objects.link(unrelated)
        c.view_layer.update()
        check_snapshot(c, settings)
        prior = reads.count
        unrelated.data.vertices[3].co.y = 17
        unrelated.data.update()
        c.view_layer.update()
        check_snapshot(c, settings)
        assert reads.count == prior
        bpy.data.objects.remove(unrelated, do_unlink=True)

        # A NaN may not affect Blender's native box. Skip the whole object.
        obj.data.vertices[2].co.z = float('nan')
        obj.data.update()
        c.view_layer.update()
        assert measure.snapshot(c, settings) is None
        obj.data.vertices[2].co.z = 1
        obj.data.update()
        c.view_layer.update()
        check_snapshot(c, settings)
    empty = bpy.data.meshes.new('Empty')
    assert measure._mesh_bounds(empty) is None
    bpy.data.meshes.remove(empty)


def make_fixture(obj):
    """Native test geometry, direct input plus four copies of an asymmetric hull."""
    mod = obj.modifiers.new('Measurement fixture', 'NODES')
    tree = bpy.data.node_groups.new('Translated mesh bounds fixture', 'GeometryNodeTree')
    mod.node_group = tree
    assert obj.type == 'MESH' and mod.node_group == tree
    names = {n.as_pointer(): (n.name, n.label) for n in tree.nodes}
    tree.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    tree.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')

    def native(kind, x, y):
        node = tree.nodes.new(kind)
        names[node.as_pointer()] = (node.name, '')
        node.location = (x, y)
        return node

    source = native('NodeGroupInput', 230, 210)
    line = native('GeometryNodeMeshLine', -260, 0)
    line.inputs['Count'].default_value = 4
    line.inputs['Start Location'].default_value = (0, 0, 8)
    line.inputs['Offset'].default_value = (4, 0, 0)
    ico = native('GeometryNodeMeshIcoSphere', -260, -400)
    ico.inputs['Subdivisions'].default_value = 1
    instances = native('GeometryNodeInstanceOnPoints', 0, 0)
    join = native('GeometryNodeJoinGeometry', 490, 140)
    out = native('NodeGroupOutput', 720, 140)
    link = tree.links.new
    link(line.outputs['Mesh'], instances.inputs['Points'])
    link(ico.outputs['Mesh'], instances.inputs['Instance'])
    link(instances.outputs['Instances'], join.inputs['Geometry'])
    link(source.outputs['Geometry'], join.inputs['Geometry'])
    link(join.outputs['Geometry'], out.inputs['Geometry'])
    return tree, names, ico, instances


def test_instances(c, obj, settings):
    tree, names, ico, instances = make_fixture(obj)
    other = obj.copy()
    other.data = obj.data.copy()
    c.collection.objects.link(other)
    other.location.x += 25
    other.select_set(True)
    c.view_layer.update()
    g = obj.evaluated_get(c.evaluated_depsgraph_get()).evaluated_geometry()
    assert len(g.mesh.vertices) == 8 and len(g.instances_pointcloud().points) == 4
    refs = g.instance_references()
    assert len(refs) == 1 and len(refs[0].mesh.vertices) == 12
    del refs, g

    with count_reads() as reads:
        full = check_snapshot(c, settings)
        check_snapshot(c, settings)
        assert reads.count == 2, reads.count  # direct + one shared reference
        obj.location.y += 3
        c.view_layer.update()
        check_snapshot(c, settings)
        assert reads.count == 2, reads.count
        settings.measurement_source = 'MESH'
        assert check_snapshot(c, settings)['dims'].z < full['dims'].z
        settings.measurement_source = 'ORIGINAL'
        check_snapshot(c, settings)
        settings.measurement_source = 'FINAL'
        settings.target = 'SELECTION'
        initial = check_snapshot(c, settings)
        # Exercise single-ID events without Blender's redundant owner updates.
        def notify(item):
            update = SimpleNamespace(id=item, is_updated_geometry=True)
            measure.invalidate_bounds(SimpleNamespace(updates=[update]))

        prior = reads.count
        notify(obj.data)
        check_snapshot(c, settings)
        assert reads.count == prior + 2
        notify(tree)
        check_snapshot(c, settings)
        assert reads.count == prior + 6
        ico.inputs['Radius'].default_value = 3
        c.view_layer.update()
        changed = check_snapshot(c, settings)
        assert changed['dims'] != initial['dims']
        other.hide_set(True)
        assert '1 objects' in check_snapshot(c, settings)['name']
        settings.target = 'ACTIVE'

    instances.inputs['Rotation'].default_value = (0, .51, .7)
    c.view_layer.update()
    with patch.object(measure, 'geometry_points', wraps=measure.geometry_points) as recursive:
        measured = measure.snapshot(c, settings)
        assert recursive.called and measured is not None
    check_snapshot(c, settings)
    assert {n.as_pointer(): (n.name, n.label) for n in tree.nodes} == names
    print('Native names and blank labels preserved, no annotations')


def test_fallbacks(obj):
    # Even a tiny shear must take the recursive path.
    def geometry(mesh=None, ref=None, matrix=None):
        attrs = {'.reference_index': SimpleNamespace(data=[SimpleNamespace(value=0)]),
                 'instance_transform': SimpleNamespace(data=[SimpleNamespace(value=matrix)])}
        cloud = SimpleNamespace(attributes=attrs) if ref else None
        return SimpleNamespace(mesh=mesh, curves=None, pointcloud=None,
                               instances_pointcloud=lambda: cloud, instance_references=lambda: [ref])

    leaf = geometry(obj.data)
    ident = Matrix.Identity(4)
    shear = ident.copy()
    shear[0][1] = 1e-8
    nested = geometry(ref=geometry(ref=leaf, matrix=ident), matrix=ident)
    for g in (nested, geometry(ref=leaf, matrix=shear)):
        assert measure._mesh_output_bounds(g, False) is NotImplemented
        assert len(measure.geometry_points(g)) == len(obj.data.vertices)
    mixed = geometry(obj.data)
    mixed.pointcloud = SimpleNamespace(points=obj.data.vertices)
    assert measure._mesh_output_bounds(mixed, False) is NotImplemented
    assert len(measure.geometry_points(mixed)) == 2 * len(obj.data.vertices)
    assert measure._mesh_output_bounds(geometry(), False) is None


def test_lifecycle(c, obj, settings):
    obj.modifiers.clear()
    c.view_layer.update()
    mod = obj.modifiers.new('Animated array', 'ARRAY')
    for frame, count in ((1, 2), (2, 4)):
        mod.count = count
        mod.keyframe_insert('count', frame=frame)
    c.scene.frame_set(1)
    a = check_snapshot(c, settings)
    c.scene.frame_set(2)
    assert check_snapshot(c, settings)['dims'].x > a['dims'].x
    assert measure._bounds_cache
    for callbacks in (bpy.app.handlers.undo_post, bpy.app.handlers.redo_post):
        assert callbacks.count(runtime.invalidate) == 1
        runtime.invalidate(c.scene)
        assert not measure._bounds_cache
        check_snapshot(c, settings)
    runtime.invalidate()
    assert not measure._bounds_cache
    check_snapshot(c, settings)
    runtime.reset()
    assert not measure._bounds_cache


assert bpy.app.background and not bpy.data.filepath
with tempfile.TemporaryDirectory() as temp:
    os.environ['NO3D_NU3DS_LIBRARY'] = str(Path(temp) / 'bookmarks.json')
    addon.register()
    try:
        c = bpy.context
        area = next(a for a in c.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with c.temp_override(area=area, region=region):
            obj = c.active_object
            settings = SimpleNamespace(target='ACTIVE', measurement_source='FINAL')
            test_direct(c, obj, settings)
            test_instances(c, obj, settings)
            test_fallbacks(obj)
            test_lifecycle(c, obj, settings)
    finally:
        addon.unregister()
    assert measure._bounds_cache is None
    assert all(fn not in callbacks for callbacks, fn in runtime._measurement_handlers())
print('NU3DS_BOUNDS_OK')
