"""Isolated asset copies: primary mark/metadata and dependency graphs retained."""
import json
import os
from pathlib import Path
import sys
import uuid
import bpy

KINDS = ('objects','materials','collections','node_groups','worlds','brushes',
         'actions','scenes','meshes','curves','images','cameras','lights',
         'textures','grease_pencils','hair_curves','pointclouds','volumes')


def export(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with bpy.data.libraries.load(job['source'], link=False) as (src, dst):
        if job['name'] not in getattr(src, job['kind']):
            raise ValueError('Selected asset is absent from source: ' + job['name'])
        setattr(dst, job['kind'], [job['name']])
    target = getattr(dst, job['kind'])[0]
    if target is None or not target.asset_data:
        raise ValueError('Selected source ID is not marked as an asset: ' + job['name'])
    for kind in KINDS:
        for block in getattr(bpy.data, kind, ()):
            if block != target and block.asset_data and block.library is None:
                block.asset_clear()
    output = Path(job['output']);output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_name('.' + output.name + '.' + uuid.uuid4().hex + '.extracting')
    try:
        bpy.data.libraries.write(str(temp), {target}, fake_user=True, compress=True,
                                 path_remap='RELATIVE')
        with bpy.data.libraries.load(str(temp), assets_only=True) as (src, _):
            advertised = [(k,n) for k in KINDS for n in getattr(src,k,())]
        if advertised != [(job['kind'],job['name'])]:
            raise ValueError('Export contains unexpected asset listings: ' + repr(advertised))
        os.replace(temp, output)
    finally:
        if temp.exists():temp.unlink()
    return {'name':job['name'],'kind':job['kind'],'path':str(output),'ok':True,
            'catalog_id':target.asset_data.catalog_id,'bytes':output.stat().st_size}


if __name__ == '__main__':
    manifest=Path(sys.argv[sys.argv.index('--')+1]);results=[]
    for job in json.loads(manifest.read_text()):
        try:result=export(job)
        except Exception as exc:result={'name':job['name'],'ok':False,'error':str(exc)}
        results.append(result)
        manifest.with_suffix('.results.json').write_text(json.dumps(results,indent=2))
    print('SELECTED_ASSET_EXPORT',json.dumps(results),flush=True)
    if not all(x['ok'] for x in results):raise SystemExit(1)
