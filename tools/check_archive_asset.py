"""Exercise Archive Asset with real Blender files and a disposable WIP library."""
import shutil
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extensions'))
from no3d_asset_developer import asset_archive as archive, library_roles, node_versions as versions
from no3d_asset_developer import revision_store as store, wip_sync


def files(folder):
    return {p.relative_to(folder): store.digest(p) for p in folder.rglob('*') if p.is_file()}


def expect_error(action, error):
    try:
        action()
    except (ValueError, OSError) as exc:
        assert error in str(exc), exc
    else:
        raise AssertionError('Expected ' + error)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve() / 'WIP Assets'
    root.mkdir()
    store.write(root/library_roles.MARKER_FILENAME, dict(
        role='wip', library_id=library_roles.WIP_ID,
        schema_version=library_roles.SCHEMA, verified_at=store.now()))
    versions.default_root = lambda: Path(tmp) / 'local' / 'Asset Autosave'
    wip_sync.configured_wip_folder = lambda: str(root)

    g = bpy.data.node_groups.new('Bracket [no3d].001', 'GeometryNodeTree')
    g.asset_mark()
    assert versions.checkpoint(g).endswith('r1')
    g.asset_data.description = 'second revision'
    assert versions.checkpoint(g).endswith('r2')
    folder = versions.package(g)
    primary = store.current(folder)
    context = SimpleNamespace(area=SimpleNamespace(ui_type='ASSETS'), asset=SimpleNamespace(
        local_id=None, full_library_path=str(primary), name='Different display name'))
    assert archive.selected_package(context) == folder
    context.asset.local_id = g
    assert archive.selected_package(context) == folder
    (folder/'Documents').mkdir()
    (folder/'Documents'/'.hidden').write_bytes(b'extra contents')
    before = files(folder)
    expect_error(lambda: archive.archive_package(folder, [root.parent]), 'registered Asset Library')
    assert not archive.archive_root(root).exists()
    linked = root/'Linked package'
    linked.symlink_to(folder, target_is_directory=True)
    expect_error(lambda: archive.package_from_file(linked/primary.name), 'dedicated WIP')
    linked.unlink()
    with patch.object(Path, 'rename', side_effect=OSError('move failed')):
        expect_error(lambda: archive.archive_package(folder, [root]), 'move failed')
    assert files(folder) == before and not archive.receipt_path(folder).exists()

    archived = archive.archive_package(folder, [root])
    assert archived == root.parent/'WIP Assets Archive'/g.name
    assert files(archived) == before and not folder.exists()
    assert archive.archived_to(folder) == archived
    with bpy.data.libraries.load(str(store.current(archived)), assets_only=True) as (data, _):
        assert list(data.node_groups) == [g.name]
    assert versions.checkpoint(g) == archive.ARCHIVED
    g.asset_data.description = 'edited while archived'
    assert 'local draft' in versions.checkpoint(g)
    queue_path, = versions.recovery_root().glob('*/pending.json')
    queue = store.read(queue_path)
    # Even an offline checkpoint already queued for ordinary replay stays out of WIP.
    queue['reason'] = ''
    store.write(queue_path, queue)
    versions.replay(queue_path)
    assert not folder.exists() and files(archived) == before
    assert wip_sync.sync_all()[1] == 0
    assert not folder.exists() and files(archived) == before

    # Retain both packages on a same-name collision, with identical inner file paths.
    shutil.copytree(archived, folder)
    second = archive.archive_package(folder, [root])
    assert second != archived and second.name == archived.name and second.parent.parent == archived.parent
    assert files(second) == files(archived) == before
    assert archive.archived_to(folder) == second
    second.rename(folder)
    assert archive.archived_to(folder) is None

    mat = bpy.data.materials.new('Legacy material')
    mat.asset_mark()
    assert wip_sync.sync_one(mat, str(root))[0]
    legacy = root/mat.name
    legacy_contents = files(legacy)
    archived_legacy = archive.archive_package(legacy, [root])
    assert files(archived_legacy) == legacy_contents
    assert wip_sync.sync_one(mat, str(root)) == (False, archive.ARCHIVED)
    assert not legacy.exists()
    print('ARCHIVE_ASSET_OK: selected package, whole-folder integrity, unindexed destination, '
          'collision, failure recovery, draft retention, replay, legacy sync and manual return')
