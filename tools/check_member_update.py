"""Factory Blender integration. Arguments: SOLVET repo, product folder, author .blend, texture folder."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
import subprocess
from unittest.mock import patch

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'extensions'))
from no3d_asset_developer import library_roles as roles, node_versions as versions, public_library as ui, revision_store as store

repo, original, author, textures = map(Path, sys.argv[sys.argv.index('--') + 1:])
with tempfile.TemporaryDirectory(prefix='no3d-member-test-') as tmp:
    root = Path(tmp).resolve()
    staged, wip = root / 'library', root / 'WIP'
    for path, role, identity in [(staged, 'staged', roles.STAGED_ID), (wip, 'wip', roles.WIP_ID)]:
        path.mkdir()
        store.write(path / roles.MARKER_FILENAME, dict(schema_version=roles.SCHEMA,
                    role=role, library_id=identity, verified_at=store.now()))
    folder = staged / original.name
    shutil.copytree(original, folder)
    with bpy.data.libraries.load(str(author), link=False, assets_only=True) as (src, dst):
        dst.node_groups = [src.node_groups[0]]
    group = dst.node_groups[0]
    for key in list(group.keys()):
        if key.startswith('_no3d_version_') or key == 'no3d_product_id':
            del group[key]
    mod = bpy.context.active_object.modifiers.new('Generator', 'NODES')
    mod.node_group = group
    versions.requested_root = lambda: wip
    ui._paths = lambda: (str(repo), str(staged), str(repo / 'scripts/product-workflow.js'))
    ui.register()
    try:
        if sys.platform == 'darwin':
            run = subprocess.run
            def check_launcher(argv, **_):
                assert argv[:3] == ['/usr/bin/open', '-a', 'Terminal']
                command = Path(argv[-1])
                try:
                    assert command.stat().st_mode & 0o777 == 0o700
                    assert 'solvet-global --config prd' in command.read_text()
                    run(['/bin/sh', '-n', str(command)], check=True)
                finally:
                    command.unlink()
            with patch.object(ui.subprocess, 'run', side_effect=check_launcher):
                assert bpy.ops.no3d.connect_publishing() == {'FINISHED'}
        assert ui._active_asset(bpy.context) == group
        op = bpy.ops.no3d.update_existing_member_product
        args = dict(product='dojo-support-bracket', dependencies=str(textures))
        assert op(**args) == {'FINISHED'}
        first = ui._linked_product(group)
        record = first['dashboard']['member_update']
        assert record['kind'] == 'objects' and record['asset'] == 'Dojo Bracket'
        assert len(list(folder.glob('*.blend'))) == 1 and len(record['preview_sha256']) == 64
        def count_backups():
            return len(list((root / '.no3d-member-backups').glob('*/*/receipt.json')))
        assert count_backups() == 1
        assert op(**args) == {'FINISHED'} and count_backups() == 1
        with patch.object(ui, '_run', return_value=(True, 'NO3D_PUBLISH_PLAN=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa')) as remote:
            assert bpy.ops.no3d.preview_public_update() == {'FINISHED'}
            assert remote.call_args.args[0] == ['preview', '--product', args['product']]
            # Change only the preview; an already reviewed plan cannot be deployed.
            preview = group.preview
            pixels = list(preview.image_pixels)
            pixels[len(pixels)//2] ^= 0x7700
            preview.is_image_custom = True
            preview.image_pixels = pixels
            try:
                bpy.ops.no3d.publish_public_update()
            except RuntimeError as error:
                assert 'Review Update again' in str(error)
            else:
                raise AssertionError('Stale thumbnail plan was accepted')
            assert remote.call_count == 1
        assert op(**args) == {'FINISHED'} and count_backups() == 2
        assert ui._linked_product(group)['dashboard']['member_update']['thumbnail_sha256'] != record['thumbnail_sha256']
        with patch.object(ui, '_run', return_value=(True, 'NO3D_PUBLISH_PLAN=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa')) as remote:
            assert bpy.ops.no3d.preview_public_update() == {'FINISHED'}
            assert bpy.ops.no3d.publish_public_update() == {'FINISHED'}
            assert [a.args[0][0] for a in remote.call_args_list] == ['preview','publish']
    finally:
        ui.unregister()
print('MEMBER_PRODUCT_STAGE_REVIEW_PUBLISH_MOCK_OK')
