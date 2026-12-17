"""Run with Blender --background --factory-startup --python-exit-code 1 --python <this file>."""
from pathlib import Path
import sys
import tempfile
import time

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extensions'))
from no3d_asset_developer import library_roles, node_versions as v, revision_store as store


def libraries(path):
    with bpy.data.libraries.load(str(path)) as (src, _):
        return list(src.node_groups)


with tempfile.TemporaryDirectory() as tmp:
    temp = Path(tmp)
    root = temp / 'WIP'
    root.mkdir()
    store.write(root / library_roles.MARKER_FILENAME,
                dict(role='wip', library_id=library_roles.WIP_ID, schema_version=library_roles.SCHEMA,
                     verified_at=store.now()))
    v.requested_root = lambda: root
    v.default_root = lambda: temp / 'local' / 'Asset Autosave'
    dep = bpy.data.node_groups.new('Test dependency', 'GeometryNodeTree')
    value = dep.nodes.new('ShaderNodeValue')
    g = bpy.data.node_groups.new('Test Bracket', 'GeometryNodeTree')
    g.nodes.new('GeometryNodeGroup').node_tree = dep
    g.asset_mark()
    assert v.checkpoint(g).endswith('r1')
    folder = root / g.name
    head = store.history(folder)['current']
    assert v.checkpoint(g).endswith('r1')
    assert set(libraries(store.current(folder))) == {g.name, dep.name}
    value.outputs[0].default_value = 7
    assert v.checkpoint(g).endswith('r2')
    assert store.history(folder)['history'][0]['sha256'] == head['sha256']
    record = store.history(folder)['history'][0]
    store.verify_archive(folder/'Versions'/record['archive'], store.current(folder).name, head['sha256'])
    copy = g.copy()
    copy.name = 'Test Bracket Large'
    if not copy.asset_data:
        copy.asset_mark()
    assert 'Draft' in v.checkpoint(copy)
    assert not (root / copy.name).exists()
    assert v.checkpoint(copy, target=copy.name, variant=True, explicit=True).endswith('r1')
    assert v.get(g,'id') != v.get(copy,'id')
    g.name = 'Renamed bracket'
    value.outputs[0].default_value = 8
    assert v.checkpoint(g).endswith('r3')
    assert not (root/g.name).exists()
    root.rename(temp/'offline')
    value.outputs[0].default_value = 10
    assert 'pending' in v.checkpoint(g)
    value.outputs[0].default_value = 11
    assert 'pending' in v.checkpoint(g)
    assert not root.exists()
    (temp/'offline').rename(root)
    for q in v.recovery_root().glob('*/pending.json'):
        v.replay(q)
    assert store.history(folder)['current']['revision'] == 5, store.history(folder)
    assert v.checkpoint(g).endswith('r5')
    assert 'Restored' in v.restore(g,1)
    assert store.history(folder)['current']['revision'] == 6
    value.outputs[0].default_value = 99
    assert 'Draft' in v.checkpoint(g)
    assert store.history(folder)['current']['revision'] == 6
    # Exercise the installed handler path from an untitled workstation scene.
    from no3d_asset_developer import wip_sync
    v.requested_root = lambda: root
    wip_sync.configured_wip_folder = lambda: str(root)
    idle = bpy.data.node_groups.new('Idle checkpoint', 'GeometryNodeTree')
    idle.asset_mark()
    control = idle.nodes.new('ShaderNodeValue')
    assert v.checkpoint(idle).endswith('r1')
    control.outputs[0].default_value = 12
    class Update:
        id = idle
    class Depsgraph:
        updates = [Update()]
    wip_sync._on_depsgraph_update(None, Depsgraph())
    assert idle.session_uid in v._dirty
    v._dirty[idle.session_uid] = (time.monotonic()-3, time.monotonic()-3)
    v.tick()
    assert store.history(root/idle.name)['current']['revision'] == 1
    paused = time.monotonic() - v.IDLE_SECONDS - 1
    v._dirty[idle.session_uid] = (paused, paused)
    v.tick()
    assert store.history(root/idle.name)['current']['revision'] == 2
    control.outputs[0].default_value = 13
    wip_sync._on_save_post(None)
    assert store.history(root/idle.name)['current']['revision'] == 2
    # Continuous activity still flushes the latest graph at the maximum dirty age.
    control.outputs[0].default_value = 14
    now = time.monotonic()
    v._dirty[idle.session_uid] = (now - v.MAX_DIRTY_SECONDS - 1, now)
    v.tick()
    assert store.history(root/idle.name)['current']['fingerprint'] == v.node_fingerprint.snapshot(idle)['fingerprint']
    wip_sync.sync_all()
    assert store.history(root/idle.name)['current']['revision'] == 2
    assert not bpy.data.filepath
    assert v.ensure_local().is_dir() and v.usable(v.default_root())
    print('HANDLERS_OK: untitled idle, save-post, Sync All, generated default')
    print('ASSET_VERSIONS_OK: unchanged, nested edit, archive integrity, copy, fork, rename, offline replay, restore, stale writer')
