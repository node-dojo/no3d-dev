"""Remove secondary asset listings from exported copies, never the workbench.

Run in factory-startup background Blender with --jobs <json>. Dependencies,
geometry, node graphs and primary metadata/preview are retained.
"""
import argparse
import array
import hashlib
import json
import os
from pathlib import Path
import sys
import uuid

import bpy

KINDS = ('objects', 'materials', 'node_groups', 'collections', 'worlds',
         'brushes', 'actions', 'scenes', 'meshes', 'curves', 'images',
         'cameras', 'lights', 'textures', 'grease_pencils', 'hair_curves',
         'pointclouds', 'volumes')


def advertised(path):
    with bpy.data.libraries.load(str(path), assets_only=True) as (source, _dest):
        return sorted((kind, name) for kind in KINDS
                      for name in getattr(source, kind, ()))


def signature(asset):
    data = asset.asset_data
    preview = asset.preview
    return {
        'description': data.description, 'author': data.author,
        'catalog_id': data.catalog_id, 'tags': [t.name for t in data.tags],
        'preview_size': list(preview.image_size) if preview else None,
        'preview_hash': hashlib.sha256(array.array('i', preview.image_pixels).tobytes()).hexdigest()
                        if preview and preview.image_size[0] else None,
    }


def sanitize(job):
    path = Path(job['path'])
    expected = [(job['kind'], job['name'])]
    before = advertised(path)
    if before == expected:
        return {'path': str(path), 'ok': True, 'removed': 0, 'skipped': True}
    if tuple(expected[0]) not in before:
        raise ValueError('Primary asset is absent: ' + repr(expected[0]))
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    target = getattr(bpy.data, job['kind'])[job['name']]
    primary_before = signature(target)
    removed = []
    for kind in KINDS:
        for block in getattr(bpy.data, kind, ()):
            if block != target and getattr(block, 'asset_data', None) is not None:
                removed.append((kind, block.name))
                block.asset_clear()
    assert signature(target) == primary_before, 'Primary metadata/preview changed'
    temp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.cleaning')
    try:
        bpy.data.libraries.write(str(temp), {target}, fake_user=True,
                                 compress=True, path_remap='RELATIVE')
        assert advertised(temp) == expected, 'Export still advertises secondary assets'
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()
    return {'path': str(path), 'ok': True, 'removed': len(removed),
            'primary': primary_before}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs', required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    jobs_path = Path(args.jobs)
    jobs = json.loads(jobs_path.read_text())
    results = []
    for job in jobs:
        try:
            result = sanitize(job)
        except Exception as exc:
            result = {'path': job['path'], 'ok': False, 'error': str(exc)}
        results.append(result)
        print('ASSET_EXPORT_CLEAN', json.dumps(result), flush=True)
    jobs_path.with_suffix('.results.json').write_text(json.dumps(results, indent=2))
    if not all(r['ok'] for r in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
