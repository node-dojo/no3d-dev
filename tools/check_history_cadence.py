"""Run in factory-startup Blender. Exercise burst editing, manual pinning and offline replay."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extensions'))
from no3d_asset_developer import library_roles, node_versions as v, revision_store as store, revision_ui


def begin_at(seconds):
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    return patch.object(store, 'now', return_value=stamp.isoformat())


def stored_value(path):
    with bpy.data.libraries.load(str(path), assets_only=True) as (assets, selected):
        selected.node_groups = assets.node_groups
    loaded, = selected.node_groups
    value = loaded.nodes['Value'].outputs[0].default_value
    bpy.data.node_groups.remove(loaded)
    return value


with tempfile.TemporaryDirectory() as tmp:
    temp = Path(tmp).resolve()
    root = temp / 'WIP'
    root.mkdir()
    store.write(root / library_roles.MARKER_FILENAME, dict(
        schema_version=library_roles.SCHEMA, role='wip', library_id=library_roles.WIP_ID,
        verified_at=store.now()))
    v.requested_root = lambda: root
    v.default_root = lambda: temp / 'local' / 'Asset Autosave'
    g = bpy.data.node_groups.new('Cadence test', 'GeometryNodeTree')
    for direction in ('INPUT', 'OUTPUT'):
        g.interface.new_socket(name='Geometry', in_out=direction, socket_type='NodeSocketGeometry')
    inputs = g.nodes.new('NodeGroupInput')
    output = g.nodes.new('NodeGroupOutput')
    g.links.new(inputs.outputs['Geometry'], output.inputs['Geometry'])
    g.asset_mark()
    control = g.nodes.new('ShaderNodeValue').outputs[0]
    folder = root / g.name
    current = store.current(folder)

    def auto(seconds, value):
        control.default_value = value
        with begin_at(seconds):
            return v.checkpoint(g, automatic=True)

    # A pre-beta-3 manifest has no generation or history clock. Treat its head as protected.
    with begin_at(0):
        v.checkpoint(g)
    m = store.history(folder)
    del m['current']['generation']
    store.write(folder/store.MANIFEST, m)
    baseline_sha = store.digest(current)
    for step in range(1, 35):
        if step == 18:
            v.reset()
        assert auto(step * 14, step).endswith('r2')
    manifest = store.history(folder)
    assert len(manifest['history']) == 1 and manifest['history'][0]['sha256'] == baseline_sha
    first, = (folder/'Versions').glob('*.zip')
    store.verify_archive(first, current.name, baseline_sha)
    assert stored_value(current) == 34
    assert auto(1813, 35).endswith('r2')
    before_boundary = store.digest(current)
    assert auto(1814, 36).endswith('r3')
    latest = store.history(folder)['history'][-1]
    store.verify_archive(folder/'Versions'/latest['archive'], current.name, before_boundary)
    assert auto(4000, 36).endswith('r3')  # elapsed time alone cannot create a version

    # Use the registered button, including its already-synced case.
    obj = bpy.context.active_object
    modifier = obj.modifiers.new('Cadence test', 'NODES')
    modifier.node_group = g
    revision_ui.register()
    with begin_at(4001):
        for _ in range(2):
            assert bpy.ops.asset.no3d_node_revision(mode='SYNC', source=g.name, source_uid=str(g.session_uid)) == {'FINISHED'}
    revision_ui.unregister()
    saved = store.history(folder)['current']
    assert 'window_started_at' not in saved and saved['revision'] == 3
    assert len(list((folder/'Versions').glob('*.zip'))) == 2
    assert auto(4002, 37).endswith('r4')
    pinned = store.history(folder)['history'][-1]
    store.verify_archive(folder/'Versions'/pinned['archive'], current.name, saved['sha256'])

    # A disconnected writer can rewrite and acknowledge the same local revision multiple times.
    offline = temp / 'offline'
    for seconds, edits in [(4010, [38, 39]), (4020, [40, 41])]:
        root.rename(offline)
        for index, edit in enumerate(edits):
            assert 'pending' in auto(seconds + index, edit)
        queue_path, = v.recovery_root().glob('*/pending.json')
        queue = store.read(queue_path)
        local_folder = queue_path.parent / queue['folder']
        assert store.history(local_folder)['current']['revision'] == 1
        offline.rename(root)
        with begin_at(seconds + 3):
            v.replay(queue_path)
            v.replay(queue_path)
        assert stored_value(current) == edits[-1]
        assert store.history(folder)['current']['revision'] == 4
    # The preference changes the interval for existing working revisions.
    with patch.object(v, 'history_interval_seconds', return_value=60):
        assert auto(4062, 42).endswith('r5')
    assert stored_value(current) == 42
    print('CADENCE_OK: 34 burst edits, one prior-version ZIP, exact manual checkpoint, '
          'fixed boundary, persisted clock, offline overwrites and adjustable interval')
