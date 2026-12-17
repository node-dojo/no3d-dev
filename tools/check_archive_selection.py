"""Disposable headless selection tests, including the native worker and ZIP readback."""
import sys
import tempfile
from types import SimpleNamespace as Item
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'extensions'))
from no3d_asset_developer import asset_archive as archive, library_roles, revision_store as store
from no3d_asset_developer._archive_listings import inventory


def fixture(owner, *, folder=None):
    package = root/(folder or owner)
    package.mkdir()
    group = bpy.data.node_groups.new(owner, 'GeometryNodeTree')
    group.asset_mark()
    group.asset_data.description = 'Retain me'
    groups = [group]
    for suffix in ('A', 'B', 'C'):
        nested = bpy.data.node_groups.new(owner + suffix, 'GeometryNodeTree')
        nested.asset_mark()
        node = group.nodes.new('GeometryNodeGroup')
        node.node_tree = nested
        groups.append(nested)
    path = store.current(package)
    bpy.data.libraries.write(str(path), {group}, fake_user=True)
    return [Item(local_id=None, name=g.name, id_type='NODETREE',
                 full_library_path=str(path)) for g in groups]


def plan(*items):
    return archive.plan_selection(Item(area=Item(ui_type='ASSETS'), asset=items[0],
                                       selected_assets=list(items)))


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()/'WIP'
    root.mkdir()
    store.write(root/library_roles.MARKER_FILENAME, dict(
        role='wip', library_id=library_roles.WIP_ID,
        schema_version=library_roles.SCHEMA, verified_at=store.now()))
    first, second, third, fourth = [fixture(n) for n in ('First','Second','Third','Fourth')]
    uncertain = fixture('Unknown', folder='Unclear')
    original = store.digest(store.current(root/'First'))
    before = inventory(store.current(root/'First'))
    # Multi-select across files, duplicate tile, active embedded tile and mixed owner.
    plans, warnings = plan(first[1], first[1], first[2], second[3], third[2], third[0],
                           fourth[0], uncertain[2])
    assert len(warnings) == 1 and 'Unclear' in warnings[0]
    assert [p['action'] for p in plans] == ['CLEAR','MOVE','CLEAR','MOVE']
    moved, cleared, errors = archive.run_plans(plans,[root])
    assert (len(moved), cleared, errors)==(2,3,[]), (moved,cleared,errors)
    assert (root/'Unclear').exists() and len(inventory(store.current(root/'Unclear'), True)) == 4
    assert inventory(store.current(root/'First')) == before
    assert inventory(store.current(root/'First'), True)==[('node_groups','First'),('node_groups','FirstC')]
    assert len(inventory(store.current(root/'Second'), True))==3
    assert len(inventory(store.current(moved[root/'Third']),True)) == 4
    assert all(not n.label and n.name.startswith('Group') for n in bpy.data.node_groups['First'].nodes)
    assert bpy.data.node_groups['FirstA'].asset_data
    backups = list(archive.archive_root(root).glob('Embedded-*/Versions/*.zip'))
    assert len(backups)==2
    store.verify_archive(next(f for f in backups if original[:12] in f.name), 'First.blend', original)
    # Stale selections must not turn into folder moves.
    assert not plan(first[1])[0]
    plans, _ = plan(first[3])
    store.current(root/'First').touch()
    assert archive.run_plans(plans,[root])[2]
    assert len(inventory(store.current(root/'First'),True))==2
    # A manifest title can differ from the package stem.
    folder = root/'Unclear'
    store.write(folder/store.MANIFEST, dict(id='example',current=dict(asset_name='Unknown',
                sha256=store.digest(store.current(folder)),revision=1),history=[]))
    plans, issues = plan(uncertain[2])
    assert not issues and plans[0]['action']=='CLEAR'
    assert archive.run_plans(plans,[root]) == ({},1,[])
    assert store.history(folder)['current']['sha256'] == store.digest(store.current(folder))
    assert not (folder/'.no3d-revision-pending.json').exists()
    print('ARCHIVE_SELECTION_OK')
